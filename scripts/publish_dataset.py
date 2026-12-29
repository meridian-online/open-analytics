#!/usr/bin/env python3
"""Check a served dataset object against its descriptor, and name the Run that made it.

Two readers' tools, each reading a published object from its URL by a code path
apart from the one that wrote it. Neither publishes anything.

Publishing is not done here. Each Protocol under `datasets/` ends in arc's lake
publish step (`ducklake_write@1`), which writes the table, its descriptor and its
readable copy into the open lake inside the Run, and records the Run beside them.
The publishing pipeline that once ran outside this repository and called this
script to upload each dataset has stopped, and the subcommands it used (`publish`,
`provenance` and `restamp`) went with it. See docs/publishing.md.

  verify  refuse when a descriptor and the object its resource path names disagree
          on `bytes` or `hash`
  trace   name the Run that made a served object, from its URL alone

`verify` reads `<datasets-dir>/<slug>/datapackage.json`. No descriptor is
committed under `datasets/` any more, so point `--datasets-dir` at `DIR/datasets`
in a tree `scripts/emit_descriptor.py --all --tree DIR` lays out from the lake.
It does not read the per-table `<slug>/<table>.datapackage.json` files a
multi-table Protocol emits. `scripts/lake_check.py --check verify` runs the same
measurement over every stored descriptor, those included, by importing this
module.

`bytes` and `hash` are measured from a single pass over one stream, so they
cannot describe different bytes from each other. A short read is an error
rather than a smaller number: `HTTPResponse.read()` returns what arrived and
closes when a body is truncated, so a size taken from an interrupted download
would look entirely plausible. Completeness is decided against the announced
`Content-Length`, so a response that announces none is an error too: there is
no length to check a truncation against.

`trace URL` needs `duckdb` (with the `ducklake` and `httpfs` extensions), and no
checkout or credential. It attaches `catalog/open.ducklake` at the object's
origin (or `--catalog`), finds the snapshot whose commit info (`copies`) or
publish report uploaded bytes matching the served SHA-256, fetches the Run record
that snapshot names (`run_log` or `run_record`), and checks that a step the Run
reached produced a file whose `content_hash` is the served bytes' SHA-256. A step
arcform stamps `skipped` with no `skip_reason`, or with `condition_no` or
`upstream_skipped`, did not run its work, so a file the Run's asset graph lists under
it does not count.

Exit codes are distinct on purpose, because a status alone cannot tell a refusal
apart from a crash:

  0  the descriptor declares what the endpoint serves; for `trace`, a Run's
     record names the bytes served
  1  a disagreement; for `trace`, the object cannot be traced to a Run, and the
     message says which link is missing
  2  the operation could not be completed: unreachable endpoint, malformed
     descriptor, a catalogue that cannot be read. Never a verdict about the data.
"""

from __future__ import annotations

import argparse
import hashlib
import http.client
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, BinaryIO, Iterable

EXIT_OK = 0
EXIT_DISAGREEMENT = 1
EXIT_ERROR = 2

CHUNK = 1 << 20
USER_AGENT = "meridian-open-analytics publish (+https://github.com/meridian-online/open-analytics)"

# The Run record contract versions `trace` knows how to read. A record announcing
# any other version is not traced rather than being guessed at.
RUN_CONTRACT_VERSIONS = ("b4/1", "b5/1", "b6/1")

# Skip reasons that mean the step's output was already up to date, so the file it
# names is still its own. `condition_no`, `upstream_skipped`, `child_publish_disabled`
# and a null reason mean the step did not run its work, so an asset listed under it
# does not count.
CURRENT_SKIP_REASONS = frozenset(
    {
        "hash_clean",
        "precondition_fresh",
        "precondition_modified_after",
        "precondition_tool",
    }
)

# What `trace` reads at an object's origin: the DuckLake catalogue whose
# snapshots' commit info names the tables written, the Run log (`run_log` or the
# older `run_record`), and the readable copies (`copies`: url, bytes, sha256).
CATALOG_PATH = "catalog/open.ducklake"
HEX64 = re.compile(r"[0-9a-f]{64}")


class PublishError(Exception):
    """The operation could not be completed. Never a verdict about the data."""


class Refusal(Exception):
    """The descriptor and the object disagree, or the object cannot be traced to a Run."""


@dataclass(frozen=True)
class Measurement:
    """A size and a digest taken from the same pass over the same bytes."""

    size: int
    digest: str  # "sha256:<hex>"

    def describe(self) -> str:
        return f"{self.size:,} bytes, {self.digest}"


def measure_stream(stream: BinaryIO) -> Measurement:
    digest = hashlib.sha256()
    size = 0
    while True:
        chunk = stream.read(CHUNK)
        if not chunk:
            break
        digest.update(chunk)
        size += len(chunk)
    return Measurement(size, "sha256:" + digest.hexdigest())


def measure_url(url: str, *, timeout: float = 600.0) -> Measurement:
    """Size and SHA-256 of what the endpoint serves, from one streamed GET.

    A body that stops short of its announced `Content-Length` raises rather than
    returning the short measurement — see the module docstring.
    """
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            announced = response.headers.get("Content-Length")
            measured = measure_stream(response)
    except http.client.HTTPException as exc:  # IncompleteRead and its siblings
        raise PublishError(f"{url} delivered an incomplete response: {exc!r}") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise PublishError(f"GET {url} failed: {exc}") from exc

    if announced is None or not announced.strip().isdigit():
        raise PublishError(
            f"{url} announced no usable Content-Length ({announced!r}); a complete response "
            "cannot be told from a truncated one, so there is nothing safe to declare"
        )
    expected = int(announced.strip())
    if expected != measured.size:
        raise PublishError(
            f"{url} delivered an incomplete response: {measured.size:,} bytes "
            f"of an announced {expected:,}"
        )
    return measured


def load_descriptor(path: Path) -> dict[str, Any]:
    try:
        with path.open(encoding="utf-8") as handle:
            document = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        raise PublishError(f"{path}: cannot read descriptor: {exc}") from exc
    if not isinstance(document, dict):
        raise PublishError(f"{path}: descriptor is not a JSON object")
    return document


def resource_url(resource: dict[str, Any], descriptor_path: Path) -> str:
    path = resource.get("path")
    if not path:
        raise PublishError(f"{descriptor_path}: resource {resource.get('name')!r} declares no path")
    if not str(path).lower().startswith(("http://", "https://")):
        raise PublishError(
            f"{descriptor_path}: resource {resource.get('name')!r} points at {path!r}, "
            "which is not an endpoint this seam can read back"
        )
    return str(path)


def declared_measurement(resource: dict[str, Any]) -> Measurement | None:
    size, digest = resource.get("bytes"), resource.get("hash")
    if size is None or digest is None:
        return None
    return Measurement(int(size), str(digest))


def descriptor_for(datasets_dir: Path, slug: str) -> Path:
    path = datasets_dir / slug / "datapackage.json"
    if not path.is_file():
        raise PublishError(f"no descriptor at {path}")
    return path


# ------------------------------------------------------- which Run made these


@dataclass(frozen=True)
class Run:
    """One `arc run` record: what it produced, and which of its steps got there."""

    path: Path
    run_id: str
    outcome: str
    started_at: str
    assets: tuple[dict[str, Any], ...]
    steps: dict[str, dict[str, Any]]
    # The whole record as parsed, so `trace` prints what the record says without
    # a second read.
    document: dict[str, Any] = field(default_factory=dict, compare=False, repr=False)

    def produced_asset(self, digest: str) -> dict[str, Any] | None:
        """The recorded file asset this Run PRODUCED holding exactly these bytes.

        By content, not by path: a served object's URL is not a path any Run
        recorded, and a digest is the stronger claim. A path says where a file
        was, the digest says what it holds.

        `produced_by` must name a step this Run got to. Without that, an asset a
        Run only READ would be traced to it (a glob input carries `produced_by:
        null`, and an unreached step's outputs are still listed by the graph),
        and the whole point is that some step wrote these bytes.
        """
        for asset in self.assets:
            if asset.get("kind") != "file" or recorded_digest(asset) != digest:
                continue
            producer = asset.get("produced_by")
            if producer and step_reached(self.steps.get(str(producer))):
                return asset
        return None


def recorded_digest(asset: dict[str, Any]) -> str:
    """The asset's content hash in this module's `sha256:<hex>` form."""
    raw = str(asset.get("content_hash") or "")
    if not raw or raw.startswith("sha256:"):
        return raw
    return "sha256:" + raw


def step_reached(step: dict[str, Any] | None) -> bool:
    """Whether arcform recorded this step as having run or stayed up to date.

    `success` ran. `skipped` with a freshness reason (`hash_clean` or a precondition
    kind) also got there — arcform skipped the step because its output was already
    current. `skipped` with no reason, `condition_no` or `upstream_skipped` means the
    step did not run its work, so the asset graph listing that step as a producer does
    not attest the file.
    """
    if step is None:
        return False
    status = step.get("status") or {}
    state = status.get("state")
    if state == "success":
        return True
    return state == "skipped" and status.get("skip_reason") in CURRENT_SKIP_REASONS


def parse_run_record(document: Any, where: str, *, path: Path, default_id: str = "") -> Run:
    """One b4/1, b5/1 or b6/1 record as a Run, or a PublishError naming what is wrong with it.

    `trace` reads the served copy of a record this way.
    """
    if not isinstance(document, dict):
        raise PublishError(f"{where}: Run record is not a JSON object")
    version = document.get("contract_version")
    if version not in RUN_CONTRACT_VERSIONS:
        supported = ", ".join(repr(v) for v in RUN_CONTRACT_VERSIONS)
        raise PublishError(
            f"{where}: Run record declares contract version {version!r}; trace reads "
            f"{supported} and will not guess at another"
        )
    run = document.get("run")
    if not isinstance(run, dict):
        raise PublishError(f"{where}: Run record declares no run block")
    steps = document.get("steps")
    assets = document.get("assets")
    if not isinstance(steps, list) or not isinstance(assets, list):
        raise PublishError(f"{where}: Run record declares no steps/assets")
    return Run(
        path=path,
        run_id=str(run.get("run_id") or default_id),
        outcome=str(run.get("outcome")),
        started_at=str(run.get("started_at") or ""),
        assets=tuple(asset for asset in assets if isinstance(asset, dict)),
        steps={str(step.get("name")): step for step in steps if isinstance(step, dict)},
        document=document,
    )


# --------------------------------------------------------------------- commands


def command_verify(args: argparse.Namespace) -> int:
    slugs = args.dataset or sorted(p.parent.name for p in args.datasets_dir.glob("*/datapackage.json"))
    if not slugs:
        raise PublishError(f"no */datapackage.json under {args.datasets_dir}")

    disagreements: list[str] = []
    for slug in slugs:
        descriptor_path = descriptor_for(args.datasets_dir, slug)
        document = load_descriptor(descriptor_path)
        for resource in document.get("resources") or []:
            name = resource.get("name") or slug
            url = resource_url(resource, descriptor_path)
            declared = declared_measurement(resource)
            if declared is None:
                disagreements.append(f"{slug} :: {name}\n    declares no bytes/hash for {url}")
                continue
            served = measure_url(url)
            if served == declared:
                print(f"verify: {slug} :: {name} — {served.describe()}")
                continue
            detail = [f"{slug} :: {name}"]
            if served.size != declared.size:
                detail.append(f"    bytes: descriptor declares {declared.size:,}; the endpoint serves {served.size:,}")
            if served.digest != declared.digest:
                detail.append(f"    hash: descriptor declares {declared.digest}; the endpoint serves {served.digest}")
            disagreements.append("\n".join(detail))

    if disagreements:
        print(f"\nverify: {len(disagreements)} disagreement(s) between descriptor and endpoint\n")
        for line in disagreements:
            print(line)
        print(f"\nverify: FAILED — {len(disagreements)} of {len(slugs)} dataset(s) describe an object that moved")
        return EXIT_DISAGREEMENT
    print(f"verify: {len(slugs)} dataset(s) declare what the endpoint serves ({', '.join(slugs)})")
    return EXIT_OK


# ------------------------------------------------- which Run made a served object


def fetch(url: str, *, timeout: float = 60.0) -> bytes:
    """The whole body at `url`. For the small files `trace` reads, never an object."""
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.read()
    except http.client.HTTPException as exc:
        raise PublishError(f"{url} delivered an incomplete response: {exc!r}") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise PublishError(f"GET {url} failed: {exc}") from exc


def object_origin(url: str) -> str:
    parts = urllib.parse.urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.netloc:
        raise PublishError(f"{url!r} is not an http(s) URL, and trace reads a served object")
    return f"{parts.scheme}://{parts.netloc}"


@dataclass(frozen=True)
class CatalogueSnapshot:
    """One DuckLake snapshot's publish metadata, read from `ducklake_snapshots`."""

    snapshot_id: int
    published: str
    tables: tuple[str, ...]
    log: str | None
    copies: tuple[tuple[str, int, str], ...]


def _is_sha256(value: object) -> bool:
    return isinstance(value, str) and bool(HEX64.fullmatch(value))


def _iso_second(micros: int) -> str:
    return datetime.fromtimestamp(micros // 1_000_000, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse_commit_info(extra: str | None) -> tuple[tuple[str, ...], str | None, tuple[tuple[str, int, str], ...]]:
    try:
        info = json.loads(extra or "")
    except ValueError:
        return (), None, ()
    if not isinstance(info, dict):
        return (), None, ()
    tables: list[str] = []
    for item in info.get("tables") or []:
        name = item.get("table") if isinstance(item, dict) else None
        if isinstance(name, str):
            tables.append(name if "." in name else f"main.{name}")
    log = info.get("run_log") or info.get("run_record")
    copies: list[tuple[str, int, str]] = []
    for copy_item in info.get("copies") or []:
        if not isinstance(copy_item, dict):
            continue
        copy_url = copy_item.get("url")
        size = copy_item.get("bytes")
        sha = copy_item.get("sha256")
        if isinstance(copy_url, str) and isinstance(size, int) and not isinstance(size, bool) and size >= 0 and _is_sha256(sha):
            copies.append((copy_url, size, sha))
    return tuple(tables), log if isinstance(log, str) and log.strip() else None, tuple(copies)


def read_catalogue(catalog_url: str) -> tuple[dict[str, set[str]], list[CatalogueSnapshot]]:
    """Every snapshot (newest first) and each stored descriptor's resource URL, from `catalog_url`."""
    try:
        import duckdb
    except ImportError as exc:
        raise PublishError(
            "trace requires the `duckdb` Python package (with ducklake and httpfs extensions) "
            "to read the lake catalogue"
        ) from exc

    con = duckdb.connect()
    try:
        con.execute("INSTALL ducklake; INSTALL httpfs; LOAD ducklake; LOAD httpfs")
        quoted = "'" + f"ducklake:{catalog_url}".replace("'", "''") + "'"
        con.execute(f"ATTACH {quoted} AS lake (READ_ONLY)")
        rows = con.execute(
            "SELECT snapshot_id, epoch_us(snapshot_time), commit_extra_info "
            "FROM ducklake_snapshots('lake') ORDER BY snapshot_id DESC"
        ).fetchall()
        url_to_tables: dict[str, set[str]] = {}
        try:
            desc_rows = con.execute(
                "SELECT table_name, descriptor::VARCHAR FROM lake.meta.descriptors ORDER BY 1"
            ).fetchall()
        except duckdb.Error:
            desc_rows = []
    except duckdb.Error as exc:
        raise PublishError(f"cannot read catalogue {catalog_url}: {exc}") from exc
    finally:
        con.close()

    for table_name, text in desc_rows:
        try:
            doc = json.loads(text)
        except ValueError:
            continue
        resources = doc.get("resources") if isinstance(doc, dict) else None
        if isinstance(resources, list):
            for res in resources:
                if isinstance(res, dict) and isinstance(res.get("path"), str):
                    url_to_tables.setdefault(res["path"], set()).add(str(table_name))

    snapshots: list[CatalogueSnapshot] = []
    for snapshot_id, micros, extra in rows:
        tables, log, copies = _parse_commit_info(extra)
        if not tables and log is None and not copies:
            continue
        snapshots.append(CatalogueSnapshot(int(snapshot_id), _iso_second(int(micros)), tables, log, copies))
    return url_to_tables, snapshots


def upload_matches_sha256(document: Any, served_hex: str) -> bool:
    """Whether any publish step in `document` reported uploading bytes matching `served_hex`."""
    steps = document.get("steps") if isinstance(document, dict) else None
    for step in steps if isinstance(steps, list) else []:
        report = step.get("report") if isinstance(step, dict) else None
        uploaded = report.get("uploaded") if isinstance(report, dict) else None
        if not isinstance(uploaded, list):
            continue
        for item in uploaded:
            if not isinstance(item, dict):
                continue
            raw = str(item.get("sha256") or "").strip().lower().removeprefix("sha256:")
            if raw == served_hex:
                return True
    return False


def verify_run_record(record_url: str, body: bytes, url: str, served: Measurement) -> tuple[Run, dict[str, Any]]:
    """Parse `body` as a Run record and confirm a reached step produced `served.digest`."""
    try:
        run = parse_run_record(json.loads(body), record_url, path=Path(urllib.parse.urlsplit(record_url).path))
    except (PublishError, ValueError) as exc:  # JSONDecodeError and UnicodeDecodeError are both ValueErrors
        raise Refusal(f"the run record at {record_url} cannot be read as a Run record: {exc}") from exc
    if not run.run_id:
        raise Refusal(f"the run record at {record_url} cannot be read as a Run record: it names no run_id")

    asset = run.produced_asset(served.digest)
    if asset is None:
        produced = [
            item
            for item in run.assets
            if item.get("kind") == "file" and item.get("produced_by") and step_reached(run.steps.get(str(item["produced_by"])))
        ]
        suffix = Path(urllib.parse.urlsplit(url).path).suffix
        alike = [item for item in produced if suffix and str(item.get("path") or "").endswith(suffix)] or produced
        listed = "; ".join(f"{item.get('path')} {recorded_digest(item) or 'with no recorded hash'}" for item in alike)
        raise Refusal(
            f"the run record's content hash for the artefact differs from the bytes served: {url} hashes to "
            f"{served.digest}, and Run {run.run_id}'s record at {record_url} names {listed or 'no file it produced'}"
        )
    return run, asset


def print_trace_match(
    catalog_url: str,
    snap: CatalogueSnapshot,
    run: Run,
    record_url: str,
    asset: dict[str, Any],
) -> None:
    block = run.document.get("run") or {}
    protocol, engine = block.get("protocol"), block.get("engine")
    protocol = protocol if isinstance(protocol, dict) else {}
    engine = engine if isinstance(engine, dict) else {}
    tables_label = ", ".join(snap.tables) or "unnamed table"
    print(f"trace: {catalog_url} snapshot {snap.snapshot_id} ({snap.published}) lists these bytes for {tables_label}")
    print(f"trace: Run {run.run_id} made them; its record is {record_url}")
    print(f"  protocol         {protocol.get('name') or 'not recorded'} ({protocol.get('dir') or 'no directory recorded'})")
    print(f"  manifest_sha256  {protocol.get('manifest_sha256') or 'not recorded'}")
    print(f"  engine           {', '.join(f'{name} {version}' for name, version in engine.items()) or 'not recorded'}")
    print(f"  started_at       {block.get('started_at') or 'not recorded'}")
    print(f"  finished_at      {block.get('finished_at') or 'not recorded'}")
    print(f"  outcome          {block.get('outcome') or 'not recorded'}")
    print(f"trace: the record's {asset.get('path')} is {recorded_digest(asset)}, the sha256 of the bytes served")


def command_trace(args: argparse.Namespace) -> int:
    url = str(args.url)
    catalog_url = str(args.catalog) if args.catalog else f"{object_origin(url)}/{CATALOG_PATH}"
    served = measure_url(url)
    print(f"trace: {url} serves {served.describe()}")

    served_hex = served.digest.removeprefix("sha256:")
    url_to_tables, snapshots = read_catalogue(catalog_url)
    url_tables = url_to_tables.get(url, set())

    # Check snapshots whose commit info explicitly names these bytes first, then snapshots
    # naming the table that owns `url`, then every remaining snapshot newest first.
    ordered = sorted(
        snapshots,
        key=lambda s: (
            0 if any(sha == served_hex for _, _, sha in s.copies)
            else 1 if (url_tables and set(s.tables) & url_tables)
            else 2,
            -s.snapshot_id,
        ),
    )

    fetched: dict[str, tuple[bytes | None, PublishError | None]] = {}

    def get_record(record_url: str) -> tuple[bytes | None, PublishError | None]:
        if record_url not in fetched:
            try:
                fetched[record_url] = (fetch(record_url), None)
            except PublishError as exc:
                fetched[record_url] = (None, exc)
        return fetched[record_url]

    refusals: list[str] = []
    for snap in ordered:
        copy_matched = any(sha == served_hex for _, _, sha in snap.copies)
        table_matched = bool(url_tables and set(snap.tables) & url_tables)

        if copy_matched:
            if snap.log is None:
                refusals.append(
                    f"catalogue snapshot {snap.snapshot_id} names no run record, so nothing served says "
                    "which Run made these bytes"
                )
                continue
            record_url = urllib.parse.urljoin(catalog_url, snap.log)
            body, err = get_record(record_url)
            if err is not None or body is None:
                refusals.append(f"the run record catalogue snapshot {snap.snapshot_id} names cannot be fetched: {err}")
                continue
            try:
                run, asset = verify_run_record(record_url, body, url, served)
            except Refusal as exc:
                refusals.append(str(exc))
                continue
            print_trace_match(catalog_url, snap, run, record_url, asset)
            return EXIT_OK

        if snap.log is None:
            if table_matched and not snap.copies:
                refusals.append(
                    f"catalogue snapshot {snap.snapshot_id} names no run record, so nothing served says "
                    "which Run made these bytes"
                )
            continue

        record_url = urllib.parse.urljoin(catalog_url, snap.log)
        body, err = get_record(record_url)
        if err is not None or body is None:
            if table_matched and not snap.copies:
                refusals.append(f"the run record catalogue snapshot {snap.snapshot_id} names cannot be fetched: {err}")
            continue
        try:
            doc = json.loads(body)
        except ValueError as exc:
            if table_matched and not snap.copies:
                refusals.append(f"the run record at {record_url} cannot be read as a Run record: {exc}")
            continue
        if not upload_matches_sha256(doc, served_hex):
            continue
        try:
            run, asset = verify_run_record(record_url, body, url, served)
        except Refusal as exc:
            refusals.append(str(exc))
            continue
        print_trace_match(catalog_url, snap, run, record_url, asset)
        return EXIT_OK

    if refusals:
        raise Refusal("\n    ".join(refusals))
    raise Refusal(
        f"no catalogue snapshot matches the bytes served: {url} hashes to {served.digest}, and "
        f"{catalog_url} lists no snapshot that published these bytes. These bytes were not published "
        f"through the catalogue, or were replaced after the last publish"
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument(
        "--datasets-dir",
        default=Path("datasets"),
        type=Path,
        help="the descriptor tree verify reads; an emitted tree's datasets/ (see above)",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    verify = subparsers.add_parser("verify", help="refuse when a descriptor and its endpoint disagree")
    verify.add_argument("--dataset", action="append", metavar="SLUG", help="restrict to one dataset (repeatable)")
    verify.set_defaults(handler=command_verify)

    trace = subparsers.add_parser("trace", help="name the Run that made a served object, from its URL alone")
    trace.add_argument("url", metavar="URL", help=f"the served object; {CATALOG_PATH} is read from its origin")
    trace.add_argument("--catalog", metavar="URL", help=f"catalogue URL to read instead of <origin>/{CATALOG_PATH}")
    trace.set_defaults(handler=command_trace)

    return parser


def main(argv: Iterable[str] | None = None) -> int:
    args = build_parser().parse_args(list(argv) if argv is not None else None)
    try:
        return int(args.handler(args))
    except Refusal as exc:
        verdict = "NOT TRACED" if args.command == "trace" else "REFUSED"
        print(f"{args.command}: {verdict} — {exc}", file=sys.stderr)
        return EXIT_DISAGREEMENT
    except PublishError as exc:
        print(f"{args.command}: could not complete — {exc}", file=sys.stderr)
        return EXIT_ERROR


if __name__ == "__main__":
    sys.exit(main())
