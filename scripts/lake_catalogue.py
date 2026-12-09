#!/usr/bin/env python3
"""When and from which Run each table in the open lake was published, read from the lake.

A table's descriptor in `meta.descriptors` leaves out the package's `created` and its
resource's `bytes` and `hash`. This module finds them as arc's `lake_descriptor@1` and
`arc lake descriptor` do, from the catalogue, the Runs' logs and the readable copy:

- A table's **publication** is the newest catalogue snapshot naming the table whose Run
  uploaded its readable copy. Each snapshot `ducklake_write@1` commits names, in its
  commit info, the tables it wrote, the address of its Run's log (`run_log`, or
  `run_record` before arc renamed it) and, from arcform PR 260 on, each readable copy it
  meant to serve (`copies`: url, bytes, sha256).
- `created` is that snapshot's commit time, ISO UTC to the second.
- `hash` is the sha256 the Run's publish report gives for the upload.
- `bytes` is the served copy's length, read with a one-byte ranged GET, which must equal
  the length the Run uploaded.

A Run that lists the copy `unchanged` or `superseded` is passed over, and so is a
snapshot that names no Run log (a local publish serves nothing live). A publish that
failed after its snapshot landed left no report; its snapshot's `copies` stand in, as
arc reads them. Everything is read over https with no credential.
"""

from __future__ import annotations

import json
import re
import secrets
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

import duckdb

PUBLIC_CATALOG = "https://openlake.meridian.online/catalog/open.ducklake"
USER_AGENT = "open-analytics-lake-catalogue"  # the CDN refuses urllib's default
HEX64 = re.compile(r"[0-9a-f]{64}")


class LakeError(Exception):
    """The lake cannot say what was asked; the message names the table and what is missing."""


@dataclass(frozen=True)
class Copy:
    url: str
    bytes: int
    sha256: str


@dataclass(frozen=True)
class Write:
    """One snapshot naming a table."""

    snapshot: int
    published: str
    log: str | None
    copies: tuple[Copy, ...]


@dataclass(frozen=True)
class Publication:
    """Where a table's readable copy came from: when, its length and digest, and the Run's log."""

    created: str
    bytes: int
    sha256: str
    log: str | None


def _is_sha256(value: object) -> bool:
    return isinstance(value, str) and bool(HEX64.fullmatch(value))


def commit_names(extra: str | None) -> tuple[list[str], str | None, tuple[Copy, ...]]:
    """The tables, the Run log and the copies a snapshot's commit info names."""
    try:
        info = json.loads(extra or "")
    except ValueError:
        return [], None, ()
    if not isinstance(info, dict):
        return [], None, ()
    tables = []
    for t in info.get("tables") or []:
        name = t.get("table") if isinstance(t, dict) else None
        if isinstance(name, str):
            # A table published without a schema is in `main`, as meta.descriptors names it.
            tables.append(name if "." in name else f"main.{name}")
    log = info.get("run_log") or info.get("run_record")
    copies = []
    for c in info.get("copies") or []:
        if not isinstance(c, dict):
            continue
        url, size, sha = c.get("url"), c.get("bytes"), c.get("sha256")
        if isinstance(url, str) and isinstance(size, int) and not isinstance(size, bool) and size >= 0 and _is_sha256(sha):
            copies.append(Copy(url, size, sha))
    return tables, log if isinstance(log, str) else None, tuple(copies)


def iso_second(micros: int) -> str:
    """Microseconds since the epoch as ISO UTC to the second; fractions are dropped."""
    return datetime.fromtimestamp(micros // 1_000_000, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _get(url: str, headers: dict[str, str] | None = None):
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, **(headers or {})})
    return urllib.request.urlopen(request, timeout=60)


def fetch_json(url: str) -> Any | None:
    """The JSON document at `url`, or None when there is none (404)."""
    try:
        with _get(url) as r:
            body = r.read()
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise LakeError(f"download {url}: {e}") from e
    except OSError as e:
        raise LakeError(f"download {url}: {e}") from e
    try:
        return json.loads(body)
    except ValueError as e:
        raise LakeError(f"{url} is not JSON: {e}") from e


def _range_total(header: str | None) -> int | None:
    if not header or "/" not in header:
        return None
    total = header.rsplit("/", 1)[1].strip()
    return int(total) if total.isdigit() else None


def public_length(url: str, bypass_edge: bool = False) -> int | None:
    """The length of the object at `url`, from a one-byte ranged GET; None when it is absent.

    `bypass_edge` adds a one-off query string, so the read reaches the origin rather than
    an edge still holding the copy a newer publish replaced.
    """
    if bypass_edge:
        url = f"{url}{'&' if '?' in url else '?'}v={secrets.token_hex(8)}"
    try:
        with _get(url, {"Range": "bytes=0-0"}) as r:
            if r.status == 206:
                total = _range_total(r.headers.get("Content-Range"))
            elif r.status == 200:
                length = (r.headers.get("Content-Length") or "").strip()
                total = int(length) if length.isdigit() else None
            else:
                raise LakeError(f"{url} answered HTTP {r.status} to a request for its length")
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        if e.code == 416:  # an empty object has no first byte to send
            total = _range_total(e.headers.get("Content-Range"))
        else:
            raise LakeError(f"read the length of {url}: {e}") from e
    except OSError as e:
        raise LakeError(f"read the length of {url}: {e}") from e
    if total is None:
        raise LakeError(f"{url} did not state its length")
    return total


UPLOADED, UNCHANGED, ABSENT = "uploaded", "unchanged", "absent"


def upload_of(log: Any, log_url: str, url: str) -> tuple[str, int | None, str | None]:
    """How the Run whose log is `log` (fetched from `log_url`) treated the object at `url`.

    Each publish report names the key its log was uploaded at, so the log's address less
    that key is the lake's base, and `url` less the base is the object's key.
    """
    verdict: tuple[str, int | None, str | None] = (ABSENT, None, None)
    steps = log.get("steps") if isinstance(log, dict) else None
    for step in steps if isinstance(steps, list) else []:
        report = step.get("report") if isinstance(step, dict) else None
        if not isinstance(report, dict) or not isinstance(report.get("uploaded"), list):
            continue
        own = report.get("run_log") or report.get("run_record")
        if not isinstance(own, str) or not own or not log_url.endswith(own):
            continue
        base = log_url[: -len(own)]
        if not url.startswith(base):
            continue
        key = url[len(base) :]
        for u in report["uploaded"]:
            if isinstance(u, dict) and u.get("key") == key:
                size, sha = u.get("bytes"), u.get("sha256")
                if not isinstance(size, int) or isinstance(size, bool) or size < 0:
                    raise LakeError(f"the run log {log_url} gives no whole-number `bytes` for {key}")
                if not _is_sha256(sha):
                    raise LakeError(f"the run log {log_url} gives {key} a `sha256` that is not 64 lowercase hex characters")
                return UPLOADED, size, sha
        # A copy skipped because a newer snapshot changed its table was published, if at
        # all, by that newer snapshot's Run, which the walk has already passed.
        if key in (report.get("unchanged") or []) or key in (report.get("superseded") or []):
            verdict = (UNCHANGED, None, None)
    return verdict


@dataclass
class Lake:
    """Every stored descriptor, and the snapshots naming each table, newest first."""

    stored: dict[str, dict]
    writes: dict[str, list[Write]]
    logs: dict[str, Any] = field(default_factory=dict)
    bypass_edge: bool = False

    def log(self, url: str) -> Any | None:
        if url not in self.logs:
            if not url.startswith(("http://", "https://")):
                raise LakeError(f"the run log {url} is not an http(s) address")
            self.logs[url] = fetch_json(url)
        return self.logs[url]

    def publication(self, table: str, url: str) -> Publication:
        """The publication of `table`'s readable copy at `url`."""
        writes = self.writes.get(table)
        if not writes:
            raise LakeError(f"{table}: no catalogue snapshot publishes this table")
        served: list[int] = []

        def length() -> int:
            if not served:
                n = public_length(url, self.bypass_edge)
                if n is None:
                    raise LakeError(f"{table}: {url} was not found")
                served.append(n)
            return served[0]

        intended: Publication | None = None
        missing: list[str] = []
        for w in writes:
            # Only a live publish names a Run log: a local one serves nothing at the live
            # address, so its snapshot says nothing about the copy there.
            if w.log is None:
                continue
            log = self.log(w.log)
            if log is None:
                missing.append(w.log)
                kind, size, sha = ABSENT, None, None
            else:
                kind, size, sha = upload_of(log, w.log, url)
            if kind == UNCHANGED:
                continue
            if kind == ABSENT:
                if intended is None:
                    copy = next((c for c in w.copies if c.url == url), None)
                    if copy is not None and copy.bytes == length():
                        intended = Publication(w.published, copy.bytes, copy.sha256, w.log if log is not None else None)
                continue
            assert size is not None and sha is not None
            if intended is not None:
                # A failed publish that uploaded the same bytes changed nothing.
                return Publication(w.published, size, sha, w.log) if intended.sha256 == sha else intended
            if length() != size:
                raise LakeError(
                    f"{table}: {url} is {length()} bytes, but snapshot {w.snapshot} uploaded {size}, "
                    "and no later publish meant to serve a copy of that length: the copy has changed since"
                )
            return Publication(w.published, size, sha, w.log)
        if intended is not None:
            return intended
        unfound = ""
        if len(missing) == 1:
            unfound = f" (the run log {missing[0]} was not found)"
        elif missing:
            unfound = f" ({len(missing)} run logs were not found, {missing[0]} among them)"
        raise LakeError(f"{table}: no snapshot naming this table uploaded {url}{unfound}")

    def resource_url(self, table: str) -> str:
        stored = self.stored.get(table)
        if stored is None:
            raise LakeError(f"{table}: the lake's meta.descriptors has no row for this table")
        resources = stored.get("resources") or []
        if len(resources) != 1:
            raise LakeError(f"{table}: the stored descriptor has {len(resources)} resources, not one")
        path = resources[0].get("path")
        if not isinstance(path, str) or not path.startswith(("http://", "https://")):
            raise LakeError(f"{table}: the stored resource's `path` is not the http(s) address of its readable copy")
        return path

    def full_descriptor(self, table: str) -> tuple[dict, Publication]:
        """`table`'s stored descriptor completed with `created`, `bytes` and `hash`, and its publication."""
        found = self.publication(table, self.resource_url(table))
        out = json.loads(json.dumps(self.stored[table]))
        out["created"] = found.created
        out["resources"][0]["bytes"] = found.bytes
        out["resources"][0]["hash"] = f"sha256:{found.sha256}"
        return out, found


def read_lake(catalog: str, bypass_edge: bool = False) -> Lake:
    """The lake whose catalogue is `catalog`, a path or an http(s) URL, with or without `ducklake:`.

    `bypass_edge` reads each readable copy's length from the origin (see `public_length`).
    """
    catalog = catalog.removeprefix("ducklake:")
    try:
        con = duckdb.connect()
        con.execute("INSTALL ducklake; INSTALL httpfs; LOAD ducklake; LOAD httpfs")
        quoted = "'" + f"ducklake:{catalog}".replace("'", "''") + "'"
        con.execute(f"ATTACH {quoted} AS lake (READ_ONLY)")
        rows = con.execute("SELECT table_name, descriptor::VARCHAR FROM lake.meta.descriptors ORDER BY 1").fetchall()
        snapshots = con.execute(
            "SELECT snapshot_id, epoch_us(snapshot_time), commit_extra_info "
            "FROM ducklake_snapshots('lake') ORDER BY snapshot_id DESC"
        ).fetchall()
    except duckdb.Error as e:
        raise LakeError(f"cannot read the catalogue {catalog}: {e}") from e
    stored = {}
    for name, text in rows:
        try:
            stored[name] = json.loads(text)
        except ValueError as e:
            raise LakeError(f"{name}: the stored descriptor is not JSON: {e}") from e
    writes: dict[str, list[Write]] = {}
    for snapshot, micros, extra in snapshots:
        tables, log, copies = commit_names(extra)
        for t in tables:
            writes.setdefault(t, []).append(Write(snapshot, iso_second(micros), log, copies))
    return Lake(stored, writes, bypass_edge=bypass_edge)
