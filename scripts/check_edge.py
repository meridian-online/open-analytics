#!/usr/bin/env python3
"""Check, straight after a publish, that the open lake's edge serves what the origin holds.

A publish rewrites objects at stable addresses: each readable copy
(`<namespace>/<name>.parquet`), `manifest.json` and the catalogue. Cloudflare serves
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

Every publish rewrites `manifest.json` and the catalogue, so a run with dataset
addresses checks those too. A run with only URLs checks only those URLs.

Usage:
    check_edge.py                     # manifest.json, the catalogue, every dataset's URL
    check_edge.py fda/ndc census/naics_2022   # those two, manifest.json and the catalogue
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


def fetch_json(url: str, timeout: float) -> dict:
    request = urllib.request.Request(bust(url), headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.load(response)
    except (urllib.error.URLError, http.client.HTTPException, OSError, ValueError) as exc:
        raise ProbeError(f"{url}: {exc}") from exc


def resolve(addresses: list[str], lake: str, timeout: float) -> list[str]:
    """Turn the arguments into URLs: always the manifest and catalogue when it is read."""
    manifest_url = urllib.parse.urljoin(lake, "manifest.json")
    needs_manifest = not addresses or any(not a.startswith(("http://", "https://")) for a in addresses)
    manifest = fetch_json(manifest_url, timeout) if needs_manifest else {}
    datasets = manifest.get("datasets", {})
    urls: list[str] = []
    if needs_manifest:
        urls = [manifest_url, urllib.parse.urljoin(lake, STABLE_CATALOGUE)]
        catalogue = (manifest.get("catalog") or {}).get("url")
        if catalogue and urllib.parse.urljoin(lake, catalogue) not in urls:
            urls.append(urllib.parse.urljoin(lake, catalogue))
    if not addresses:
        return urls + [entry["url"] for _, entry in sorted(datasets.items()) if entry.get("url")]
    for address in addresses:
        if address.startswith(("http://", "https://")):
            urls.append(address)
        elif (datasets.get(address) or {}).get("url"):
            urls.append(datasets[address]["url"])
        else:
            raise ProbeError(f"{address}: not a dataset in {manifest_url}")
    return urls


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
    args = ap.parse_args(argv)
    try:
        urls = resolve(args.addresses, args.lake, args.timeout)
        return check(urls, args.within, args.interval, args.timeout)
    except ProbeError as exc:
        print(f"ERROR {exc}", file=sys.stderr)
        return EXIT_ERROR


if __name__ == "__main__":
    sys.exit(main())
