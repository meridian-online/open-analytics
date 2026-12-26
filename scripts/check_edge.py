#!/usr/bin/env python3
"""Check, straight after a publish, that the open lake's edge serves what the origin holds.

A publish rewrites objects at stable addresses: each readable copy
(`<namespace>/<name>.parquet`) and the catalogue (`catalog/open.ducklake`). Cloudflare serves
those addresses from its cache, and the origin sends `cache-control: public,
max-age=60`, so the edge should hand over to the new bytes within about a minute. When
it does not, a reader gets the old file, and DuckDB's range reads that straddle the old
and new copies fail on an ETag change. That happened three times in November 2026,
each time because the old copy had been uploaded with no `cache-control`, so the edge
kept it for its default TTL of about two hours.

For each address this script makes two ranged GETs (`Range: bytes=0-1023`; a HEAD in
this zone always answers `DYNAMIC` and says nothing about the cache):

- **origin**: the address with a one-off query string, which the edge does not hold,
  so it answers from the origin;
- **edge**: the address as a reader asks for it.

It repeats both until the edge's ETag equals the origin's, or until `--within` seconds
have passed (default 120: the 60 s max-age, plus time for the first reader after it to
revalidate). It prints each address's result with the edge's `cf-cache-status`, `age`
and ETag, and how long the handover took, which is the evidence a publish needs.

It also refuses an origin that sends no `max-age`, or one above 60 s, at a stable
address, since the next republish of that object would stay behind at the edge in the
same way. A content-addressed object, whose file name is its hash (such as
`edgar/3dc65776711ebb9a.parquet` or `catalog/open-0c3c09e199919d7b.ducklake`), is never
rewritten, so its cache-control is not held to that rule.

Every publish rewrites the catalogue, so a run with dataset addresses checks it
too. Named dataset addresses resolve directly to `<namespace>/<name>.parquet` with no
DuckDB dependency; a run with no arguments reads every dataset's readable-copy URL
from the catalogue's `meta.descriptors` (which needs the `duckdb` Python package).
A run with only URLs checks only those URLs.

Usage:
    check_edge.py                     # the catalogue and every dataset's URL
    check_edge.py fda/ndc census/naics_2022   # those two and the catalogue
    check_edge.py https://openlake.meridian.online/fda/ndc.parquet

Exit status: 0 every address handed over, 1 an address did not (or its origin's
max-age is missing or too long), 2 a request failed or an address is unknown.
"""

from __future__ import annotations

import argparse
import http.client
import json
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
import urllib.error
import urllib.parse
import urllib.request
import uuid
from dataclasses import dataclass

EXIT_OK = 0
EXIT_BEHIND = 1
EXIT_ERROR = 2

LAKE = "https://openlake.meridian.online/"
USER_AGENT = "meridian-open-analytics check_edge (+https://github.com/meridian-online/open-analytics)"
MAX_AGE_LIMIT = 60
RANGE = "bytes=0-1023"
STABLE_CATALOGUE = "catalog/open.ducklake"
STABLE_REFERENCE_INDEX = "catalog/reference-index.json.gz"
DATASET_ADDRESS = re.compile(r"^[a-z][a-z0-9_]*/[a-z][a-z0-9_]*$")
# A file name that is a hash of its content, optionally after a prefix: `3dc65776711ebb9a.parquet`, `open-0c3c….ducklake`.
CONTENT_ADDRESSED = re.compile(r"(?:^|-)[0-9a-f]{16,}$")


class ProbeError(Exception):
    pass


@dataclass
class Probe:
    etag: str | None
    cache_status: str | None
    age: str | None
    cache_control: str | None

    def describe(self) -> str:
        return (
            f"cf-cache-status {self.cache_status or '(none)'}, age {self.age or '(none)'}, "
            f"etag {self.etag or '(none)'}"
        )


def bust(url: str) -> str:
    sep = "&" if urllib.parse.urlsplit(url).query else "?"
    return f"{url}{sep}edge-check={uuid.uuid4().hex}"


def probe(url: str, timeout: float) -> Probe:
    request = urllib.request.Request(url, headers={"Range": RANGE, "User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            response.read()
            headers = response.headers
    except (urllib.error.URLError, http.client.HTTPException, OSError) as exc:
        raise ProbeError(f"{url}: {exc}") from exc
    return Probe(
        etag=headers.get("ETag"),
        cache_status=headers.get("cf-cache-status"),
        age=headers.get("Age"),
        cache_control=headers.get("Cache-Control"),
    )


def max_age(cache_control: str | None) -> int | None:
    match = re.search(r"(?:^|[,\s])max-age=(\d+)", cache_control or "")
    return int(match.group(1)) if match else None


def content_addressed(url: str) -> bool:
    name = urllib.parse.urlsplit(url).path.rsplit("/", 1)[-1]
    return bool(CONTENT_ADDRESSED.search(name.split(".", 1)[0]))


def cache_control_fault(url: str, cache_control: str | None) -> str | None:
    """Why the origin's cache-control would hold a republish back at the edge, if it would."""
    age = max_age(cache_control)
    if age is not None and age <= MAX_AGE_LIMIT:
        return None
    if content_addressed(url):
        return None
    return (
        f"the origin sends cache-control {cache_control or '(none)'}; the next republish "
        f"would stay behind at the edge past {MAX_AGE_LIMIT} s"
    )


def catalogue_dataset_urls(catalog_url: str) -> list[str]:
    """Every dataset's readable-copy URL, read from the catalogue's `meta.descriptors`."""
    try:
        import duckdb
    except ImportError as exc:
        raise ProbeError(
            "listing all datasets from the catalogue requires the `duckdb` Python package; "
            "pass dataset addresses or URLs to run without it"
        ) from exc

    con = duckdb.connect()
    try:
        con.execute("INSTALL ducklake; INSTALL httpfs; LOAD ducklake; LOAD httpfs")
        quoted = "'" + f"ducklake:{catalog_url}".replace("'", "''") + "'"
        con.execute(f"ATTACH {quoted} AS lake (READ_ONLY)")
        rows = con.execute(
            "SELECT table_name, descriptor::VARCHAR FROM lake.meta.descriptors ORDER BY 1"
        ).fetchall()
    except duckdb.Error as exc:
        raise ProbeError(f"cannot read catalogue {catalog_url}: {exc}") from exc
    finally:
        con.close()

    if not rows:
        raise ProbeError(f"{catalog_url}: meta.descriptors lists no tables")

    urls: list[str] = []
    for table_name, text in rows:
        try:
            descriptor = json.loads(text)
        except ValueError as exc:
            raise ProbeError(f"{catalog_url}: {table_name} descriptor is not JSON: {exc}") from exc
        resources = descriptor.get("resources") if isinstance(descriptor, dict) else None
        if not isinstance(resources, list) or len(resources) != 1 or not isinstance(resources[0], dict):
            raise ProbeError(f"{catalog_url}: {table_name} descriptor does not declare one resource")
        path = resources[0].get("path")
        if not isinstance(path, str) or not path.startswith(("http://", "https://")):
            raise ProbeError(f"{catalog_url}: {table_name} resource path is not an http(s) URL")
        urls.append(path)
    return list(dict.fromkeys(urls))


def resolve(
    addresses: list[str],
    lake: str,
    timeout: float,
    *,
    include_reference_index: bool = False,
) -> list[str]:
    """Turn the arguments into URLs: always the catalogue when dataset addresses are checked."""
    del timeout  # reserved for signature compatibility with callers
    base = lake if lake.endswith("/") else f"{lake}/"
    catalog_url = urllib.parse.urljoin(base, STABLE_CATALOGUE)
    ref_index_url = urllib.parse.urljoin(base, STABLE_REFERENCE_INDEX)
    if not addresses:
        urls = [catalog_url]
        if include_reference_index:
            urls.append(ref_index_url)
        urls.extend(catalogue_dataset_urls(catalog_url))
        return list(dict.fromkeys(urls))

    has_dataset = any(not a.startswith(("http://", "https://")) for a in addresses)
    urls = [catalog_url] if has_dataset else []
    if include_reference_index:
        urls.append(ref_index_url)
    for address in addresses:
        if address.startswith(("http://", "https://")):
            urls.append(address)
        elif DATASET_ADDRESS.match(address):
            urls.append(urllib.parse.urljoin(base, f"{address}.parquet"))
        else:
            raise ProbeError(f"{address}: expected `<namespace>/<name>` or an http(s) URL")
    return list(dict.fromkeys(urls))


def probe_pair(url: str, timeout: float) -> tuple[Probe, Probe]:
    return probe(bust(url), timeout), probe(url, timeout)


def check(urls: list[str], within: float, interval: float, timeout: float) -> int:
    start = time.monotonic()
    pending = list(urls)
    behind = False
    with ThreadPoolExecutor(max_workers=8) as pool:
        while True:
            pairs = list(pool.map(lambda url: probe_pair(url, timeout), pending))
            waited = time.monotonic() - start
            still = []
            for url, (origin, edge) in zip(pending, pairs):
                if not (origin.etag and edge.etag == origin.etag):
                    still.append((url, origin, edge))
                    continue
                fault = cache_control_fault(url, origin.cache_control)
                if fault:
                    behind = True
                    print(f"FAIL {url}: {fault}")
                else:
                    print(f"ok   {url}: edge matches origin after {waited:.0f} s ({edge.describe()})")
            pending = [url for url, _, _ in still]
            if not pending:
                break
            if time.monotonic() - start + interval > within:
                for url, origin, edge in still:
                    behind = True
                    print(
                        f"FAIL {url}: edge still differs from origin after {within:.0f} s "
                        f"(edge {edge.describe()}; origin etag {origin.etag or '(none)'})"
                    )
                break
            time.sleep(interval)
    return EXIT_BEHIND if behind else EXIT_OK


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("addresses", nargs="*", help="dataset addresses (fda/ndc) or URLs; none means every stable address")
    ap.add_argument("--lake", default=LAKE, help="the lake's public base URL")
    ap.add_argument("--within", type=float, default=120.0, help="seconds the edge has to hand over")
    ap.add_argument("--interval", type=float, default=10.0, help="seconds between rounds")
    ap.add_argument("--timeout", type=float, default=30.0, help="seconds per request")
    ap.add_argument(
        "--reference-index",
        action="store_true",
        help="also check catalog/reference-index.json.gz alongside the requested addresses",
    )
    args = ap.parse_args(argv)
    try:
        urls = resolve(
            args.addresses,
            args.lake,
            args.timeout,
            include_reference_index=args.reference_index,
        )
        return check(urls, args.within, args.interval, args.timeout)
    except ProbeError as exc:
        print(f"ERROR {exc}", file=sys.stderr)
        return EXIT_ERROR


if __name__ == "__main__":
    sys.exit(main())
