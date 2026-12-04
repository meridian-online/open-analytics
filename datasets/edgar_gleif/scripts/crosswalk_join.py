#!/usr/bin/env python3
# /// script
# requires-python = "==3.12.*"
# ///
# The interpreter this script runs under, for anything that runs it as a `uv` script.
# duckdb is NOT declared here on purpose: the version is pinned once, in the manifest
# step that runs this (`op: uv@1`, `deps:`), so it cannot drift from the pin the
# arcform operator refuses an unpinned value against. `uv run --script` installs what
# THIS block names as well as what the step names, so a second copy here would be a
# second thing to keep in step. Running the file with a plain `python` is unaffected —
# these are comments.
"""Run the joins a package declares, against the objects that package points at.

`schema.foreignKeys` says *every* value on the left exists on the right. When that
is false the honest declaration is not a foreign key, so this repo states a partial
relationship under the package-level `x-joins` key instead — and a claim nothing
executes is a claim nobody can trust. This is the executor.

It is deliberately incurious about which datasets it is run over. Everything it
needs comes out of the descriptors: which columns join, which resource they point
at, where that resource's bytes live, whether the comparison needs a rendering, and
which subset of rows the join applies to. Nothing about EDGAR, GLEIF, CIKs or fund
identifiers is written here. That is the point — if the join can only be run by a
program that already knows the answer, the descriptor did not describe it.

The declaration it reads, at the root of a `datapackage.json`:

    "x-joins": {
      "joins": [
        {
          "name":        short label for the referenced package
          "fields":      [column, ...]        columns on this side
          "reference":   {"resource": name, "fields": [column, ...]}
          "compareAs":   "text" | "exact"     how to compare the two sides
          "where":       {"field": col, "equals": value}      optional row filter
          "coverage":    {"rows": int, "matched": int}
          "measuredAgainst": "sha256:<hex>"   the referenced object coverage was measured on
          "cardinality": "<clause>. <explanation>"             optional
        }
      ]
    }

`coverage` is the pinned part. `rows` is how many rows the join applies to after
`where`; `matched` is how many of those find a partner. Both are measured against
the exact objects named in `resources[].path`, so they move when those objects are
republished — the same property `bytes` and `hash` already have, and the reason the
workflow runs this on a schedule rather than only on merge.

`measuredAgainst` says which referenced object that was: the SHA-256 of the bytes
WRITE mode read for the referenced resource. It makes `coverage` a statement about
one pair of objects, which stays true when the referenced package is republished
and this one is not. Without it, every republish of `edgar` or `gleif` falsified the
crosswalk's coverage until the crosswalk itself was rebuilt — a four-hour Splink run
— and the check reddened whichever pull request came next. CHECK reads it against
the `hash` the referenced package now declares:

  - the same hash: the object coverage was measured on is still the one served, so
    coverage is measured again and a disagreement fails, exactly as without it;
  - a different hash: the referenced object has been republished since this build.
    The join is reported as due a rebuild and not measured, and does not fail — the
    figures describe the object they name, which a newer object cannot contradict;
  - no `measuredAgainst`, or a referenced package that declares no `hash`: measured
    against what is served, and a disagreement fails.

`cardinality` is prose for a reader, and its first sentence restates `coverage`:
`complete — all N rows match.` or `partial — M of N rows match.` That sentence
belongs to this script, not to a person — a hand-typed one is prose about a
measurement written at a different time from the measurement, and it goes stale the
same way a hand-typed row count did. Everything after it is the explanation, and that
stays a person's: WRITE mode carries it over unchanged. The first sentence ends at the
first `.` followed by whitespace or the end of the string, so an explanation must not
be packed into it.

Two modes, one measurement:

  CHECK (default): each join is measured against the objects `resources[].path`
  names — which for a published package is the live URL — and a disagreement is
  reported. This is what the weekly lake check runs. When `coverage` is present on
  the join, the measured counts must match it exactly, and `cardinality` is checked
  against the sentence that coverage derives (`--strict` turns a mismatch into
  exit 1; a join with no `cardinality` claims nothing). When `coverage` is absent
  (Protocols that record coverage in an arc `measure:` step omit it from the
  published descriptor), the join still executes, zero rows in scope or zero
  matches exits 1, and `cardinality` is not compared against a coverage figure.

  WRITE (`--write`): `coverage` is optional on input and is unconditionally
  overwritten with what gets measured, and so are `measuredAgainst` and the first
  sentence of `cardinality`; the descriptor is rewritten in place. A referenced
  resource whose bytes are remote is downloaded once and both hashed and measured
  from that copy, so the hash names exactly the bytes the figures came from. Pass
  `--local NAME=PATH` (repeatable) to read resource NAME from a local file instead
  of its declared `path`. No Protocol currently runs WRITE mode; Protocols measure
  joins with `measure:` and `check:` steps instead.

Where the descriptors come from. By default every `<datasets-dir>/*/datapackage.json`.
The repository commits no descriptor, so a Protocol passes `--lake-bundle FILE`
instead: `emit_descriptor.py --all --bundle`'s output, table name to the descriptor the
open lake holds. Each is filed under its package `name`, which is its dataset's slug,
and `--descriptor SLUG=PATH` still replaces one. A slug the bundle does not hold is
accepted only when `--package` names it too, which is the Protocol's own table on its
first publish; any other is refused, as one with no descriptor under `--datasets-dir`
is, since a misspelt slug would otherwise measure the lake's copy and write it out as
this build's.

Exit codes, distinct because a status alone cannot tell a refusal from a crash:

  0  every declared join ran — and, in CHECK mode, its declared coverage was exact
  1  CHECK mode only: a join ran and the data disagreed with what the descriptor
     claims — or, under `--strict`, a `cardinality` does not open with the sentence
     its `coverage` derives
  2  the run could not complete — a declaration this script does not implement, a
     reference that does not resolve, or bytes it could not read
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
import tempfile
import urllib.request
from pathlib import Path
from typing import Any

EXIT_OK = 0
EXIT_VIOLATIONS = 1
EXIT_ERROR = 2

# Comparisons this script performs. `text` renders both sides with DuckDB's VARCHAR
# cast before comparing; `exact` compares the stored values and leaves the engine to
# reconcile the two sides, which it does by casting the text one. A declaration
# naming anything else is EXIT_ERROR, never a pass: an unimplemented comparison must
# not read as a satisfied one.
SUPPORTED_COMPARISONS = {"text", "exact"}
SUPPORTED_WHERE_KEYS = {"field", "equals"}
REQUIRED_COVERAGE_KEYS = {"rows", "matched"}
MEASURED_AGAINST = re.compile(r"^sha256:[0-9a-f]{64}$")
# Seconds a stalled read of a referenced object may wait before WRITE gives up on it.
DOWNLOAD_TIMEOUT = 300
# The User-Agent every Protocol's fetches send. openlake's edge refuses Python's
# default one with 403, so a download without it never reaches the object.
USER_AGENT = "Meridian Protocol (open-analytics; research@meridian.online)"


class JoinError(Exception):
    """The join could not be run. Never a verdict about the data."""


# The end of `cardinality`'s first sentence: a full stop followed by whitespace or the
# end of the text. A full stop inside a token — `datapackage.json`, 95.5% — is not one.
SENTENCE_END = re.compile(r"\.(?=\s|$)")


def coverage_clause(coverage: dict[str, int]) -> str:
    """The sentence `cardinality` opens with, stated from `coverage` and nothing else."""
    rows, matched = coverage["rows"], coverage["matched"]
    if rows == 0:
        return "empty — the join applies to no rows."
    if matched == rows:
        return "complete — the one row matches." if rows == 1 else f"complete — all {rows:,} rows match."
    return f"partial — {matched:,} of {rows:,} rows match."


def split_cardinality(text: str) -> tuple[str, str]:
    """(first sentence, the explanation after it) of a `cardinality` string."""
    end = SENTENCE_END.search(text)
    if end is None:
        return text.strip(), ""
    return text[: end.end()].strip(), text[end.end() :].strip()


def derive_cardinality(text: str | None, coverage: dict[str, int]) -> str:
    """`text` with its first sentence replaced by the one `coverage` derives."""
    _, explanation = split_cardinality(text or "")
    clause = coverage_clause(coverage)
    return f"{clause} {explanation}" if explanation else clause


def file_sha256(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return f"sha256:{digest.hexdigest()}"


def download(url: str, directory: str) -> str:
    """Copy a remote object to a local file, so it is hashed and measured as one set of bytes."""
    if not re.match(r"^https?://", url, re.IGNORECASE):
        raise JoinError(f"cannot download {url} to hash it: only http(s) objects are downloaded")
    target = Path(directory) / (url.rstrip("/").rsplit("/", 1)[-1] or "object.parquet")
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})  # noqa: S310
    try:
        with urllib.request.urlopen(request, timeout=DOWNLOAD_TIMEOUT) as response, target.open("wb") as out:  # noqa: S310
            shutil.copyfileobj(response, out)
    except OSError as exc:
        raise JoinError(f"could not download {url}: {exc}") from exc
    return str(target)


def quote_ident(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def quote_literal(value: Any) -> str:
    return "'" + str(value).replace("'", "''") + "'"


def is_remote(raw: str) -> bool:
    return bool(re.match(r"^(https?|s3|gs|r2|az)://", raw, re.IGNORECASE))


def resolve_path(descriptor_path: Path, raw: str) -> str:
    if re.match(r"^[a-z][a-z0-9+.-]*://", raw, re.IGNORECASE):
        if not is_remote(raw):
            raise JoinError(f"unsupported resource scheme in path: {raw}")
        return raw
    return str((descriptor_path.parent / raw).resolve())


def load_descriptor(path: Path) -> dict[str, Any]:
    try:
        with path.open(encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        raise JoinError(f"{path}: cannot read descriptor: {exc}") from exc


def save_descriptor(path: Path, document: dict[str, Any]) -> None:
    """Rewrite a descriptor after WRITE mode measured fresh coverage into it.

    2-space indent, sorted keys, unescaped non-ASCII, trailing newline — the same
    convention stamp_finetype_version.py uses at the same pipeline stage (right
    after `describe`, before the descriptor is stamped or published). Sorted keys
    matter here specifically: `coverage` is a NEW key on a join that previously had
    none, and an unsorted dump would append it after `where` instead of restoring
    the alphabetical order every other key in this file already keeps.
    """
    body = json.dumps(document, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(body, encoding="utf-8")
    tmp.replace(path)


def index_resources(paths: list[Path]) -> dict[str, list[tuple[Path, dict[str, Any]]]]:
    """resource name -> [(descriptor path, resource), ...] across every package."""
    index: dict[str, list[tuple[Path, dict[str, Any]]]] = {}
    for path in paths:
        descriptor = load_descriptor(path)
        for resource in descriptor.get("resources") or []:
            index.setdefault(resource.get("name", ""), []).append((path, resource))
    return index


def declared_fields(resource: dict[str, Any]) -> dict[str, str]:
    return {
        field["name"]: field.get("type", "any")
        for field in (resource.get("schema") or {}).get("fields") or []
    }


def own_resource(descriptor: dict[str, Any], columns: list[str], label: str) -> dict[str, Any]:
    """The resource in this package that declares every column the join names."""
    matches = [
        resource
        for resource in descriptor.get("resources") or []
        if set(columns) <= set(declared_fields(resource))
    ]
    if not matches:
        raise JoinError(f"join {label!r}: no resource in this package declares all of {columns}")
    if len(matches) > 1:
        names = ", ".join(sorted(str(resource.get("name")) for resource in matches))
        raise JoinError(f"join {label!r}: {columns} is declared by more than one resource ({names})")
    return matches[0]


def validate(
    join: dict[str, Any], label: str, *, require_coverage: bool = True
) -> tuple[list[str], list[str], str, dict[str, Any] | None, dict[str, int] | None]:
    local = join.get("fields") or []
    if isinstance(local, str):
        local = [local]
    reference = join.get("reference") or {}
    target = reference.get("fields") or []
    if isinstance(target, str):
        target = [target]
    if not local or not target:
        raise JoinError(f"join {label!r}: declares no fields on one side")
    if len(local) != len(target):
        raise JoinError(f"join {label!r}: maps {len(local)} field(s) onto {len(target)}")
    if not reference.get("resource"):
        raise JoinError(f"join {label!r}: names no referenced resource")

    compare = join.get("compareAs", "exact")
    if compare not in SUPPORTED_COMPARISONS:
        raise JoinError(
            f"join {label!r}: compareAs {compare!r} is not a comparison this script performs "
            f"({', '.join(sorted(SUPPORTED_COMPARISONS))}); refusing to report the join as running"
        )

    where = join.get("where")
    if where is not None:
        unsupported = set(where) - SUPPORTED_WHERE_KEYS
        if unsupported or "field" not in where or "equals" not in where:
            raise JoinError(
                f"join {label!r}: `where` must name exactly {sorted(SUPPORTED_WHERE_KEYS)}; "
                f"got {sorted(where)}"
            )

    cardinality = join.get("cardinality")
    if cardinality is not None and not isinstance(cardinality, str):
        raise JoinError(
            f"join {label!r}: `cardinality` must be a string; got {type(cardinality).__name__}"
        )

    measured_against = join.get("measuredAgainst")
    if require_coverage and measured_against is not None and not (
        isinstance(measured_against, str) and MEASURED_AGAINST.match(measured_against)
    ):
        raise JoinError(
            f"join {label!r}: `measuredAgainst` must be 'sha256:' and 64 lowercase hex digits; "
            f"got {measured_against!r}"
        )

    coverage = join.get("coverage")
    if not require_coverage:
        # WRITE mode: whatever is here (present, absent, or stale) is about to be
        # overwritten with a measurement, so it is never validated as a claim.
        return local, target, compare, where, coverage if isinstance(coverage, dict) else None
    if coverage is None:
        # Protocols that record join coverage in an arc `measure:` step omit `coverage`
        # from the published descriptor; CHECK mode still runs the join and requires
        # rows > 0 and matched > 0.
        return local, target, compare, where, None
    if not isinstance(coverage, dict) or set(coverage) != REQUIRED_COVERAGE_KEYS:
        raise JoinError(
            f"join {label!r}: `coverage` must declare exactly {sorted(REQUIRED_COVERAGE_KEYS)}; "
            f"got {sorted(coverage) if isinstance(coverage, dict) else type(coverage).__name__}"
        )
    for key in sorted(REQUIRED_COVERAGE_KEYS):
        if not isinstance(coverage[key], int) or isinstance(coverage[key], bool) or coverage[key] < 0:
            raise JoinError(f"join {label!r}: coverage.{key} is not a row count: {coverage[key]!r}")
    if coverage["matched"] > coverage["rows"]:
        raise JoinError(
            f"join {label!r}: declares more matched rows ({coverage['matched']:,}) than rows "
            f"({coverage['rows']:,}), which no data can satisfy"
        )
    return local, target, compare, where, coverage


def rendered(column: str, compare: str, qualifier: str = "") -> str:
    ident = (f"{qualifier}." if qualifier else "") + quote_ident(column)
    return f"CAST({ident} AS VARCHAR)" if compare == "text" else ident


def resource_source(
    local_overrides: dict[str, str], name: str | None, descriptor_path: Path, resource: dict[str, Any]
) -> str:
    """Where to read a resource's bytes from: a `--local` override, or its declared `path`.

    A resource's own `path` is where it lives once published. In WRITE mode the
    left-hand resource is usually the package currently being built — its `path`
    still names the object a previous publish produced, not this build's — so a
    caller that knows better passes `--local` to redirect it.
    """
    if name and name in local_overrides:
        return local_overrides[name]
    return resolve_path(descriptor_path, resource.get("path") or "")


def run_join(
    con,
    descriptor_path: Path,
    descriptor: dict[str, Any],
    join: dict[str, Any],
    index,
    sample: int,
    *,
    write: bool = False,
    local_overrides: dict[str, str] | None = None,
    scratch: str | None = None,
) -> tuple[list[str], list[str], list[str]]:
    """Run one join: (coverage disagreements, cardinality clauses its coverage does not
    state, joins due a rebuild because the object they were measured on was republished).

    WRITE mode returns three empty lists — it replaces every claim with what it measured.
    """
    local_overrides = local_overrides or {}
    label = str(join.get("name") or (join.get("reference") or {}).get("resource") or "<unnamed>")
    local, target, compare, where, coverage = validate(join, label, require_coverage=not write)

    left_resource = own_resource(descriptor, local + ([where["field"]] if where else []), label)
    left_declared = declared_fields(left_resource)

    target_name = (join.get("reference") or {})["resource"]
    candidates = index.get(target_name, [])
    if not candidates:
        raise JoinError(f"join {label!r}: references resource {target_name!r}, which no package declares")
    if len(candidates) > 1:
        owners = ", ".join(sorted(str(path) for path, _ in candidates))
        raise JoinError(
            f"join {label!r}: references resource {target_name!r}, declared by more than one package ({owners})"
        )
    target_descriptor_path, right_resource = candidates[0]
    right_declared = declared_fields(right_resource)
    for column in target:
        if column not in right_declared:
            raise JoinError(
                f"join {label!r}: references {target_name}.{column}, which that package does not declare"
            )

    clauses: list[str] = []
    cardinality = join.get("cardinality")
    if not write and cardinality is not None and coverage is not None:
        opening, _ = split_cardinality(cardinality)
        derived = coverage_clause(coverage)
        if opening != derived:
            clauses.append(
                f"{label}: cardinality opens {opening!r}; its coverage of {coverage['matched']:,} "
                f"of {coverage['rows']:,} row(s) states {derived!r}"
            )

    measured_against = join.get("measuredAgainst")
    served_hash = right_resource.get("hash")
    if not write and measured_against and served_hash and served_hash != measured_against:
        print(f"  {label}: not measured")
        print(f"    coverage was measured against {target_name} {measured_against}")
        print(f"    {target_name} now declares {served_hash}")
        return [], clauses, [
            f"{label}: measured against {target_name} {measured_against}; {target_name} has since been "
            f"republished as {served_hash}"
        ]

    left_path = resource_source(local_overrides, left_resource.get("name"), descriptor_path, left_resource)
    right_path = resource_source(local_overrides, target_name, target_descriptor_path, right_resource)
    if write and is_remote(right_path):
        assert scratch is not None
        right_path = download(right_path, scratch)
    for path in (left_path, right_path):
        if is_remote(path):
            con.execute("INSTALL httpfs")
            con.execute("LOAD httpfs")
        elif not Path(path).exists():
            raise JoinError(f"join {label!r}: resource points at {path}, which does not exist")

    left_columns = sorted(set(local) | ({where["field"]} if where else set()))
    filter_sql = (
        f" WHERE {quote_ident(where['field'])} = {quote_literal(where['equals'])}" if where else ""
    )
    try:
        con.execute("DROP TABLE IF EXISTS _left")
        con.execute("DROP TABLE IF EXISTS _right")
        con.execute(
            f"CREATE TEMP TABLE _left AS SELECT {', '.join(quote_ident(c) for c in left_columns)} "  # noqa: S608
            f"FROM read_parquet({quote_literal(left_path)}){filter_sql}"
        )
        con.execute(
            f"CREATE TEMP TABLE _right AS SELECT DISTINCT "  # noqa: S608
            f"{', '.join(f'{rendered(c, compare)} AS k{i}' for i, c in enumerate(target))} "
            f"FROM read_parquet({quote_literal(right_path)})"
        )
    except Exception as exc:  # duckdb raises a family of errors; all mean "cannot read"
        raise JoinError(f"join {label!r}: could not read the joined bytes: {exc}") from exc

    predicate = " AND ".join(
        f"{rendered(column, compare, 'l')} = r.k{i}" for i, column in enumerate(local)
    )
    try:
        rows, matched = con.execute(
            f"SELECT count(*), count(r.k0) FROM _left l LEFT JOIN _right r ON {predicate}"  # noqa: S608
        ).fetchone()
    except Exception as exc:
        raise JoinError(f"join {label!r}: the join would not execute: {exc}") from exc

    pairs = ", ".join(
        f"{left_resource.get('name')}.{a} ({left_declared[a]}) = {target_name}.{b} ({right_declared[b]})"
        for a, b in zip(local, target)
    )
    print(f"  {label}: {pairs}")
    if where:
        print(f"    where {where['field']} = {where['equals']!r}; compared as {compare}")
    else:
        print(f"    every row; compared as {compare}")
    if not write and coverage is not None:
        print(f"    declared  rows {coverage['rows']:,}  matched {coverage['matched']:,}")
    print(f"    measured  rows {rows:,}  matched {matched:,}")

    if sample and matched:
        example = con.execute(
            f"SELECT {', '.join('l.' + quote_ident(c) for c in local)} "  # noqa: S608
            f"FROM _left l JOIN _right r ON {predicate} LIMIT {int(sample)}"
        ).fetchall()
        rendering = ", ".join(str(value[0]) if len(value) == 1 else str(value) for value in example)
        print(f"    joined rows, e.g.: {rendering}")

    if write:
        # The measurement IS the new declaration — there is nothing to compare it
        # to. Mutate the join in place; `descriptor` (and this dict inside it) is
        # what the caller re-serialises once every join in it has been measured.
        join["coverage"] = {"rows": rows, "matched": matched}
        join["measuredAgainst"] = file_sha256(right_path)
        print(f"    coverage written: rows {rows:,}  matched {matched:,}")
        print(f"    measured against {target_name} {join['measuredAgainst']}")
        # The sentence that states the coverage is rewritten from the same measurement,
        # in the same pass, so the two cannot be written at different times.
        join["cardinality"] = derive_cardinality(join.get("cardinality"), join["coverage"])
        print(f"    cardinality written: {join['cardinality']}")
        return [], [], []

    if cardinality is not None:
        print(f"    cardinality opens  {split_cardinality(cardinality)[0]}")

    problems: list[str] = []
    if coverage is None:
        if rows <= 0:
            problems.append(f"{label}: join has no rows in scope")
        elif matched <= 0:
            problems.append(f"{label}: join matched 0 of {rows:,} row(s)")
        return problems, clauses, []

    if rows != coverage["rows"]:
        problems.append(
            f"{label}: descriptor declares {coverage['rows']:,} row(s) in scope; the published data has {rows:,}"
        )
    if matched != coverage["matched"]:
        problems.append(
            f"{label}: descriptor declares {coverage['matched']:,} matched row(s); the join finds {matched:,}"
        )
    return problems, clauses, []


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--datasets-dir", default="datasets", type=Path)
    parser.add_argument(
        "--package",
        action="append",
        metavar="SLUG",
        help="only run the joins declared by this dataset (repeatable); default is every dataset that declares any",
    )
    parser.add_argument("--sample", default=3, type=int, help="joined values to print per join (0 to suppress)")
    parser.add_argument(
        "--write",
        action="store_true",
        help="measure coverage from the data and write it into each descriptor's x-joins, "
        "instead of checking a declared value against the data",
    )
    parser.add_argument(
        "--local",
        action="append",
        metavar="NAME=PATH",
        help="read resource NAME from local file PATH instead of its declared `path` (repeatable); "
        "for --write against a build that has not published yet",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="CHECK mode: also exit 1 on a join whose `cardinality` does not open with the "
        "sentence its `coverage` states (reported either way)",
    )
    parser.add_argument(
        "--descriptor",
        action="append",
        metavar="SLUG=PATH",
        help="read dataset SLUG's descriptor from PATH instead of <datasets-dir>/SLUG/datapackage.json "
        "(repeatable); for a descriptor a step produced somewhere other than where it is published",
    )
    parser.add_argument(
        "--lake-bundle",
        type=Path,
        metavar="PATH",
        help="read every dataset's descriptor from this bundle (emit_descriptor.py --all --bundle: "
        "table name to descriptor), each under its package `name`, instead of globbing "
        "<datasets-dir>/*/datapackage.json",
    )
    parser.add_argument(
        "--out",
        type=Path,
        metavar="PATH",
        help="with --write: write the measured descriptor here instead of over the one it was read from, "
        "so a step that measures does not rewrite the file the step before it produced "
        "(needs exactly one descriptor to write)",
    )
    args = parser.parse_args(argv)

    try:
        import duckdb
    except ImportError:
        print("crosswalk join: the duckdb Python package is required", file=sys.stderr)
        return EXIT_ERROR

    local_overrides: dict[str, str] = {}
    for item in args.local or []:
        name, sep, raw_path = item.partition("=")
        if not sep or not name or not raw_path:
            print(f"crosswalk join: --local expects NAME=PATH, got {item!r}", file=sys.stderr)
            return EXIT_ERROR
        local_overrides[name] = str(Path(raw_path).resolve())

    bundle_dir = tempfile.TemporaryDirectory(prefix="crosswalk-join-bundle-")
    try:
        return _main(args, duckdb, local_overrides, Path(bundle_dir.name))
    finally:
        bundle_dir.cleanup()


def unbundle(bundle_path: Path, dest: Path) -> list[Path]:
    """Write each descriptor in a lake bundle to `dest/<package name>/datapackage.json`."""
    bundle = load_descriptor(bundle_path)
    if not isinstance(bundle, dict):
        raise JoinError(f"{bundle_path}: a lake bundle is a JSON object of table name to descriptor")
    paths: list[Path] = []
    for table, descriptor in sorted(bundle.items()):
        name = descriptor.get("name") if isinstance(descriptor, dict) else None
        if not isinstance(name, str) or not name or "/" in name or name.startswith("."):
            raise JoinError(f"{bundle_path}: {table}'s descriptor declares no usable package `name`")
        path = dest / name / "datapackage.json"
        if path.exists():
            raise JoinError(f"{bundle_path}: more than one descriptor declares package {name!r}")
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps(descriptor), encoding="utf-8")
        paths.append(path)
    return paths


def _main(args: argparse.Namespace, duckdb: Any, local_overrides: dict[str, str], bundle_dir: Path) -> int:
    if args.lake_bundle:
        try:
            descriptor_paths = unbundle(args.lake_bundle, bundle_dir)
        except JoinError as exc:
            print(f"crosswalk join: {exc}", file=sys.stderr)
            return EXIT_ERROR
        source = str(args.lake_bundle)
    else:
        descriptor_paths = sorted(args.datasets_dir.glob("*/datapackage.json"))
        source = str(args.datasets_dir)
    if not descriptor_paths:
        what = "descriptor in" if args.lake_bundle else "datasets/*/datapackage.json under"
        print(f"crosswalk join: no {what} {source}", file=sys.stderr)
        return EXIT_ERROR

    descriptor_overrides: dict[str, Path] = {}
    for item in args.descriptor or []:
        slug, sep, raw_path = item.partition("=")
        if not sep or not slug or not raw_path:
            print(f"crosswalk join: --descriptor expects SLUG=PATH, got {item!r}", file=sys.stderr)
            return EXIT_ERROR
        if slug not in {path.parent.name for path in descriptor_paths}:
            if not (args.lake_bundle and slug in (args.package or [])):
                print(f"crosswalk join: --descriptor names no dataset {slug!r} in {source}", file=sys.stderr)
                return EXIT_ERROR
            # The Protocol's own table on its first publish: the lake does not hold it yet.
            descriptor_paths.append(bundle_dir / slug / "datapackage.json")
            descriptor_paths.sort()
        descriptor_overrides[slug] = Path(raw_path)
    if args.out and not args.write:
        print("crosswalk join: --out only means something with --write", file=sys.stderr)
        return EXIT_ERROR

    def read_from(path: Path) -> Path:
        """Where a dataset's descriptor is actually read: its override, else the published path."""
        return descriptor_overrides.get(path.parent.name, path)

    if args.package:
        wanted = set(args.package)
        selected = [path for path in descriptor_paths if path.parent.name in wanted]
        missing = wanted - {path.parent.name for path in selected}
        if missing:
            print(f"crosswalk join: no descriptor for dataset(s): {', '.join(sorted(missing))}", file=sys.stderr)
            return EXIT_ERROR
    else:
        selected = descriptor_paths

    con = duckdb.connect()
    problems: list[str] = []
    clauses: list[str] = []
    due: list[str] = []
    ran = 0
    scratch = tempfile.TemporaryDirectory(prefix="crosswalk-join-")

    try:
        index = index_resources([read_from(path) for path in descriptor_paths])
        written: list[Path] = []
        for selected_path in selected:
            descriptor_path = read_from(selected_path)
            descriptor = load_descriptor(descriptor_path)
            declaration = descriptor.get("x-joins")
            if declaration is None:
                continue
            joins = declaration.get("joins") if isinstance(declaration, dict) else None
            if not joins:
                raise JoinError(f"{descriptor_path}: `x-joins` declares no joins")
            print(f"{descriptor_path}")
            for join in joins:
                join_problems, join_clauses, join_due = run_join(
                    con,
                    descriptor_path,
                    descriptor,
                    join,
                    index,
                    args.sample,
                    write=args.write,
                    local_overrides=local_overrides,
                    scratch=scratch.name,
                )
                problems.extend(join_problems)
                clauses.extend(join_clauses)
                due.extend(join_due)
                ran += 1
            if args.write:
                if args.out and written:
                    raise JoinError(
                        f"--out names one file but more than one descriptor declares joins "
                        f"({written[0]}, {descriptor_path}); name one with --package"
                    )
                target = args.out or descriptor_path
                save_descriptor(target, descriptor)
                written.append(target)
    except JoinError as exc:
        print(f"crosswalk join: {exc}", file=sys.stderr)
        return EXIT_ERROR
    finally:
        scratch.cleanup()

    if not ran:
        packages = ", ".join(path.parent.name for path in selected)
        print(f"crosswalk join: no dataset declares `x-joins` ({packages})", file=sys.stderr)
        return EXIT_ERROR

    if args.write:
        print(
            f"\ncrosswalk join: wrote measured coverage for {ran} declared join(s) into "
            f"{len(written)} descriptor(s), each with the cardinality clause that states it"
        )
        for path in written:
            print(f"  wrote {path}")
        return EXIT_OK

    if due:
        print(
            f"\ncrosswalk join: {len(due)} join(s) due a rebuild — the object each was measured "
            f"against has been republished, so its coverage was not re-measured and is not failed on\n"
        )
        for item in due:
            print(f"  {item}")

    # Reported before the coverage verdict and whatever that verdict is: a clause that
    # disagrees with its coverage is a second defect, not a consequence of the first.
    if clauses:
        print(
            f"\ncrosswalk join: {len(clauses)} join(s) whose cardinality does not open with the "
            f"sentence its coverage states — `--write` derives it\n"
        )
        for clause in clauses:
            print(f"  {clause}")

    if problems:
        print(f"\ncrosswalk join: {len(problems)} declared join fact(s) the data does not bear out\n")
        for problem in problems:
            print(f"  {problem}")
        print(f"\ncrosswalk join: FAILED — {len(problems)} disagreement(s) across {ran} join(s)")
        return EXIT_VIOLATIONS

    if clauses and args.strict:
        print(
            f"\ncrosswalk join: FAILED under --strict — {len(clauses)} cardinality clause(s) "
            f"do not open with the sentence their coverage states"
        )
        return EXIT_VIOLATIONS

    measured = ran - len(due)
    print(
        f"\ncrosswalk join: {measured} declared join(s) ran against the published bytes and covered what they claim"
        + (f"; {len(due)} due a rebuild, not measured" if due else "")
    )
    if clauses:
        print(
            f"crosswalk join: {len(clauses)} cardinality clause(s) reported above, "
            f"not failed without --strict"
        )
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
