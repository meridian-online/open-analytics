#!/usr/bin/env python3
"""Hold the engine that wrote each published Parquet to the engine this check runs as.

Every resource of `datasets/<slug>/datapackage.json`, and of each per-table
`datasets/<slug>/<table>.datapackage.json` a Protocol that publishes several tables
keeps instead, is a Parquet object. Parquet's footer carries a `created_by` field
the writer sets itself — for DuckDB it reads
`DuckDB version vX.Y.Z (build ...)` — so the file is honest about what wrote it even
when nothing else is. This script reads that field back out of every published
resource with `parquet_file_metadata()` (a footer read, not a download) and holds it
to the DuckDB its own Protocol pins: the `duckdb==X.Y.Z` in the `stamp_descriptor.py`
steps of `datasets/<slug>/arcform.yaml`, which were the steps that wrote the published
Parquet. All such pins in one Protocol must agree, else the check exits 2 naming them.
A Protocol that pins none falls back to `DUCKDB_VERSION`, the version this very check
just had installed. The Protocols now write the published Parquet with arc's own
`parquet_export@1`, so they pin none, and the fallback holds each footer to the DuckDB
arc links, which `DUCKDB_VERSION` is kept equal to. The pin stands in for the writer's version, which is only sound
while a Protocol that has moved to a new DuckDB pins the same DuckDB that arc links;
each Protocol's pin therefore moves when it moves onto the publish step, and the
footers it wrote move with it.

Why this exists: the descriptor check in `check_descriptors.py` proves a descriptor
agrees with the bytes it describes, on the assumption that reading those bytes back
means the same thing to the writer and the reader. A version skew between the two
breaks that assumption silently — a run pinned to one DuckDB version can build
different bytes, at the same declared size, than a run pinned to another, so a real
engine skew and a real data defect can look identical to a check that only compares
sizes and hashes. One shipped undetected: a published object's own footer recorded a
different DuckDB build than the pipeline that was supposed to have produced it, and
the disagreement it caused was read and resolved as a data problem, because a
size/hash comparison has no vocabulary for "the writer was not the version you
expected." This script gives it one.

A mismatch here is never a claim about the data. The rows, encodings and row groups
this script touches are exactly zero — it reads one string out of the footer and
compares it to one string this job installed. Two different engines can write
identical rows; that is not what this checks. It checks whether the engine that
wrote the file this run is judging is the engine this run is pinned to, which is the
one thing a byte-for-byte comparison cannot see either way.

Exit codes, matching check_descriptors.py's convention:

  0  every checked resource's footer names the same DuckDB version this check is
     pinned to
  1  at least one writer/reader engine mismatch — named with both versions
  2  the check could not run: unreadable resource, missing/unparseable created_by,
     a Protocol whose stamp steps pin different DuckDB versions, or no datasets found

`--datasets-dir` and `--only` mirror check_descriptors.py so the two can be pointed
at the same fixture tree in a test; this script otherwise shares no code and no
state with it.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable

EXIT_OK = 0
EXIT_MISMATCH = 1
EXIT_ERROR = 2

# `created_by` for a DuckDB-written file reads e.g. "DuckDB version v1.5.5 (build
# d8cdaa33fd)". Only the semantic version is compared — the build hash identifies a
# specific compile of that version and is not part of the pin this check reads.
CREATED_BY_VERSION = re.compile(r"DuckDB version v?(\d+\.\d+\.\d+)", re.IGNORECASE)


class CheckError(Exception):
    """The check could not be performed. Never an engine verdict."""


@dataclass
class Mismatch:
    package: str
    resource: str
    path: str
    writer_version: str
    reader_pin: str
    pin_source: str

    def line(self) -> str:
        return (
            f"{self.package} :: {self.resource}\n"
            f"    engine.version: WRITER/READER ENGINE MISMATCH (not a data disagreement) — "
            f"{self.path} was written by DuckDB {self.writer_version}; {self.pin_source} "
            f"DuckDB {self.reader_pin}. The bytes may be entirely correct; the engine that wrote "
            f"them is not the engine judging them."
        )


def resolve_path(descriptor_path: Path, raw: str) -> tuple[str, bool]:
    """Return (path-for-duckdb, is_remote). Relative paths resolve next to the descriptor."""
    if re.match(r"^[a-z][a-z0-9+.-]*://", raw, re.IGNORECASE):
        if raw.lower().startswith(("http://", "https://", "s3://", "gs://", "r2://", "az://")):
            return raw, True
        raise CheckError(f"unsupported resource scheme in path: {raw}")
    return str((descriptor_path.parent / raw).resolve()), False


def discover(datasets_dir: Path, only: Iterable[str] | None) -> list[Path]:
    """Every descriptor of a published dataset: `<slug>/datapackage.json` for a Protocol
    that publishes one package, and `<slug>/<table>.datapackage.json` for each table of a
    Protocol that publishes several. `--only` selects by `<slug>`, so it reaches both."""
    paths = sorted(
        set(datasets_dir.glob("*/datapackage.json")) | set(datasets_dir.glob("*/*.datapackage.json"))
    )
    if only:
        wanted = set(only)
        paths = [path for path in paths if path.parent.name in wanted]
        missing = wanted - {path.parent.name for path in paths}
        if missing:
            raise CheckError(f"no descriptor for dataset(s): {', '.join(sorted(missing))}")
    if not paths:
        raise CheckError(f"no datasets/*/datapackage.json or datasets/*/*.datapackage.json under {datasets_dir}")
    return paths


def descriptor_label(path: Path) -> str:
    """`<slug>` for a package descriptor, `<slug>/<table>` for a per-table one."""
    if path.name == "datapackage.json":
        return path.parent.name
    return f"{path.parent.name}/{path.name.removesuffix('.datapackage.json')}"


def load_descriptor(path: Path) -> dict:
    try:
        with path.open(encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        raise CheckError(f"{path}: cannot read descriptor: {exc}") from exc


def footer_created_by(con, path: str) -> str:
    """The writer's own `created_by` string, straight out of the Parquet footer."""
    try:
        rows = con.execute("SELECT created_by FROM parquet_file_metadata(?)", [path]).fetchall()
    except Exception as exc:  # duckdb raises a family of errors; all mean "cannot read"
        raise CheckError(f"cannot read the footer of {path}: {exc}") from exc
    if not rows or not rows[0][0]:
        raise CheckError(f"{path}: footer carries no created_by, so no writer engine is on record")
    return rows[0][0]


def parse_writer_version(created_by: str, path: str) -> str:
    match = CREATED_BY_VERSION.search(created_by)
    if match is None:
        raise CheckError(
            f"{path}: footer created_by is {created_by!r}, which does not name a DuckDB version "
            "this check knows how to parse"
        )
    return match.group(1)


# Splits the Protocol into steps. Assumes the two-space step indentation every
# arcform.yaml here uses; any other indentation makes no step match, so no pin is found
# and the footer meets the DUCKDB_VERSION fallback, which surfaces as a footer mismatch
# rather than a silent pass.
STAMP_STEP = re.compile(r"^  - name:", re.MULTILINE)
DUCKDB_DEP = re.compile(r"^\s*-\s*duckdb==(\S+?)\s*$", re.MULTILINE)


def expected_version(dataset_dir: Path, default: str) -> tuple[str, str]:
    """(version, source) this dataset's footer is held to: its Protocol's pin, else `default`.

    `source` is the phrase the mismatch message uses to say where the version came from.
    """
    pinned = protocol_pin(dataset_dir)
    if pinned:
        return pinned, "its Protocol pins"
    return default, "this check's DUCKDB_VERSION fallback is"


def protocol_pin(dataset_dir: Path) -> str | None:
    """The DuckDB version this dataset's own Protocol pins for its writing steps, or None.

    Reads `<dataset_dir>/arcform.yaml` as text (the workflow installs no YAML library)
    and collects the `duckdb==X` dependency of every step running `stamp_descriptor.py`.
    Disagreeing pins are an error rather than a pick; none at all returns None.
    """
    protocol = dataset_dir / "arcform.yaml"
    if not protocol.exists():
        return None
    try:
        text = protocol.read_text(encoding="utf-8")
    except OSError as exc:
        raise CheckError(f"{protocol}: cannot read Protocol: {exc}") from exc
    pins: list[str] = []
    for step in STAMP_STEP.split(text):
        if "stamp_descriptor.py" in step:
            pins.extend(DUCKDB_DEP.findall(step))
    if len(set(pins)) > 1:
        raise CheckError(
            f"{protocol}: its stamp_descriptor.py steps pin different DuckDB versions "
            f"({', '.join(sorted(set(pins)))}); they all write published Parquet and must agree"
        )
    return pins[0] if pins else None


def reader_pin() -> str:
    """The DuckDB version this check itself is pinned to.

    `DUCKDB_VERSION` is what the workflow installs immediately before this script
    runs, so it is authoritative when set. A local run with no such env falls back to
    the version actually imported — the two are the same thing by construction in CI,
    since the install step pins the exact version this reads.
    """
    pinned = os.environ.get("DUCKDB_VERSION")
    if pinned:
        return pinned
    import duckdb

    return duckdb.__version__


def every_declared_resource_was_read(checked: int, declared: int, n_descriptors: int) -> None:
    """Raise unless the run read every resource it was told about.

    THE INVARIANT IS `checked == declared`, NOT `checked > 0`, and the difference is
    the whole guard. A run that read nothing is not a run that agreed — but neither is
    a run that read three of four.

    An earlier version refused only the total shutout, and an independent review
    defeated it in one move: wrapping the remote footer read in
    `try/except CheckError: continue` — a plausible "do not let one flaky object kill
    the whole run" change — left every test green and produced a real false pass. A
    tree with one healthy remote and one broken one printed "1 resource(s) across 2
    descriptor(s) … were written by the DuckDB this check is pinned to" and exited 0,
    having never read the broken one at all.

    Counting what was DECLARED and insisting the two agree closes the class rather than
    that instance: any path that turns a read into a silent skip — broad exception
    handling, a retry with a fallback, a best-effort flag — is visible whether it skips
    one resource or all of them.

    A BACKSTOP, and it is meant to be unreachable. Every resource in `check_resources`
    today is either read or raises, so nothing in the current code can make these two
    disagree. That is why it is a function with its own test rather than an inline
    comparison: an inline one has nothing to redden when it is deleted, which is how
    the version it replaced went untested.
    """
    if checked != declared:
        raise CheckError(
            f"read {checked} of {declared} declared resource footer(s) across "
            f"{n_descriptors} descriptor(s). Every declared resource must be read or "
            "the run must fail; a resource that was skipped is not a resource that "
            "agreed, and from outside the two are identical."
        )


def check_resources(con, descriptor_paths: list[Path], default: str) -> tuple[list[Mismatch], int]:
    mismatches: list[Mismatch] = []
    checked = 0
    declared = 0
    for descriptor_path in descriptor_paths:
        package = str(descriptor_path)
        descriptor = load_descriptor(descriptor_path)
        pin, source = expected_version(descriptor_path.parent, default)
        resources = descriptor.get("resources") or []
        if not resources:
            raise CheckError(f"{package}: declares no resources")
        declared += len(resources)
        for resource in resources:
            raw_path = resource.get("path")
            if not raw_path:
                raise CheckError(f"{package}: resource declares no path")
            path, is_remote = resolve_path(descriptor_path, raw_path)
            if is_remote:
                con.execute("INSTALL httpfs")
                con.execute("LOAD httpfs")
            elif not Path(path).exists():
                raise CheckError(f"{package}: resource points at {path}, which does not exist")
            try:
                created_by = footer_created_by(con, path)
                written = parse_writer_version(created_by, path)
            except CheckError as exc:
                # Re-raised, never swallowed. The package name is added because the
                # bare failure names only a URL, and four published objects on one
                # host are four URLs a reader then has to look up.
                raise CheckError(f"{package}: {exc}") from exc
            checked += 1
            if written != pin:
                mismatches.append(Mismatch(package, resource.get("name", ""), path, written, pin, source))
    every_declared_resource_was_read(checked, declared, len(descriptor_paths))
    return mismatches, checked


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--datasets-dir", default="datasets", type=Path)
    parser.add_argument("--only", action="append", metavar="SLUG", help="restrict to one dataset slug (repeatable)")
    parser.add_argument("--json", metavar="FILE", type=Path, help="also write the findings as JSON")
    args = parser.parse_args(argv)

    try:
        import duckdb
    except ImportError:
        print("engine version check: the duckdb Python package is required", file=sys.stderr)
        return EXIT_ERROR

    try:
        descriptor_paths = discover(args.datasets_dir, args.only)
    except CheckError as exc:
        print(f"engine version check: {exc}", file=sys.stderr)
        return EXIT_ERROR

    pin = reader_pin()
    con = duckdb.connect()

    try:
        mismatches, checked = check_resources(con, descriptor_paths, pin)
    except CheckError as exc:
        print(f"engine version check: {exc}", file=sys.stderr)
        return EXIT_ERROR

    checked_names = ", ".join(descriptor_label(path) for path in descriptor_paths)
    if args.json:
        args.json.write_text(
            json.dumps(
                {
                    "checked": checked_names,
                    "resources": checked,
                    "reader_pin": pin,
                    "mismatches": [asdict(m) for m in mismatches],
                },
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )

    if not mismatches:
        print(
            f"engine version check: {checked} resource(s) across {len(descriptor_paths)} descriptor(s) "
            f"({checked_names}) were written by the DuckDB this check is pinned to (each Protocol's own pin, else {pin})"
        )
        return EXIT_OK

    print(
        f"engine version check: {len(mismatches)} WRITER/READER ENGINE MISMATCH(ES) — not a data "
        "disagreement\n"
    )
    for mismatch in mismatches:
        print(mismatch.line())
    print(
        f"\nengine version check: FAILED — {len(mismatches)} engine mismatch(es) across {checked} "
        f"resource(s) ({checked_names}); this is a version skew between the engine that wrote the "
        "bytes and the engine pinned to check them, not a claim about the data itself"
    )
    return EXIT_MISMATCH


if __name__ == "__main__":
    sys.exit(main())
