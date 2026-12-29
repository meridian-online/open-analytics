#!/usr/bin/env python3
"""Emit a table's datapackage.org descriptor from the open lake.

The lake's `meta.descriptors` holds each table's descriptor without the volatile `created`
and without its resource's `bytes` and `hash`. This script completes it from the lake
itself, as arc's `lake_descriptor@1` does (see `lake_catalogue.py`): `created` from the
snapshot that published the table's readable copy, `hash` from that Run's log, and
`bytes` from the served copy's length. No Protocol has to commit a descriptor.

    emit_descriptor.py <schema.table> [--out FILE]
    emit_descriptor.py --all --bundle FILE [--runs FILE]
    emit_descriptor.py --all --tree DIR [--bypass-edge] [--runs FILE]
    emit_descriptor.py --all --runs FILE

`--tree` copies `datasets/` (every `build/` skipped) to DIR/datasets/ and writes each
published table's descriptor where its Protocol names it. `--bypass-edge` appends
`?v=<first 16 hex of the hash>` to each http resource path, so a reader behind the CDN
fetches the object this descriptor describes, not a cached older one, and
reads each readable copy's length from the origin with a one-off query string. A Protocol table
the catalogue does not hold yet is left out and named on stderr. `--runs` writes, for
each emitted table, its readable copy's address and the address of the log of the Run
that published it (null when that log is missing), which `lake_check.py --runs` reads.

    --catalog   a ducklake URL or path (default: the public catalogue)

Exit codes: 0 done; 1 a table's publication cannot be found, it is not in the lake, or
the catalogue cannot be read.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

import yaml

from lake_catalogue import PUBLIC_CATALOG, LakeError, Publication, read_lake
from protocol_steps import every_step

DATASETS = Path(__file__).resolve().parent.parent / "datasets"


def load_descriptors(
    catalog: str, tables: set[str] | None = None, bypass_edge: bool = False
) -> tuple[dict[str, dict], dict[str, Publication]]:
    """Table name (`census.fips`) to its full descriptor and to its publication, for
    `tables` or else every stored table. A table asked for that the lake does not store
    is left out; a table that is returned must have a publication."""
    lake = read_lake(catalog, bypass_edge)
    chosen = set(lake.stored) if tables is None else tables & set(lake.stored)
    descriptors, publications = {}, {}
    for t in sorted(chosen):
        descriptors[t], publications[t] = lake.full_descriptor(t)
    return descriptors, publications


def protocol_tables(datasets_dir: Path) -> list[tuple[str, str, str]]:
    """`(slug, table_name, descriptor_filename)` from each Protocol's `ducklake_write@1` step."""
    found = []
    for manifest in sorted(Path(datasets_dir).glob("*/arcform.yaml")):
        doc = yaml.safe_load(manifest.read_text()) or {}
        for step, _block in every_step(doc):
            if step.get("op") != "ducklake_write@1":
                continue
            for t in (step.get("with") or {}).get("tables") or []:
                found.append((manifest.parent.name, t["table"], Path(t["descriptor"]).name))
    return list(dict.fromkeys(found))


def encode(value: object) -> str:
    """The one JSON encoding every output mode uses."""
    return json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(encode(value), encoding="utf-8")


def write_bundle(descriptors: dict[str, dict], out: Path) -> None:
    write_json(out, descriptors)


def write_runs(descriptors: dict[str, dict], publications: dict[str, Publication], out: Path) -> None:
    write_json(
        out,
        {
            t: {"url": descriptors[t]["resources"][0]["path"], "run_log": publications[t].log}
            for t in sorted(descriptors)
        },
    )


def write_tree(
    datasets_dir: Path, descriptors: dict[str, dict], out: Path, bypass_edge: bool
) -> None:
    dest = out / "datasets"
    root = Path(datasets_dir).resolve()
    publishing = {slug for slug, _, _ in protocol_tables(datasets_dir)}
    named = {(slug, filename) for slug, _, filename in protocol_tables(datasets_dir)}

    def ignore(directory: str, names: list[str]) -> set[str]:
        skip = {n for n in names if n == "build"}
        d = Path(directory).resolve()
        if d.parent == root and d.name in publishing:
            skip |= {
                n
                for n in names
                if n.endswith("datapackage.json") or (d.name, n) in named
            }
        return skip

    shutil.copytree(datasets_dir, dest, ignore=ignore, dirs_exist_ok=True)
    for slug, table, filename in protocol_tables(datasets_dir):
        d = descriptors.get(table)
        if d is None:
            continue
        if bypass_edge:
            d = json.loads(json.dumps(d))
            for r in d["resources"]:
                if str(r.get("path", "")).startswith(("http://", "https://")):
                    r["path"] += "?v=" + r["hash"].removeprefix("sha256:")[:16]
        write_json(dest / slug / filename, d)


def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("table", nargs="?", help="schema.table, e.g. census.fips")
    ap.add_argument("--out", type=Path)
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--bundle", type=Path)
    ap.add_argument("--tree", type=Path)
    ap.add_argument("--bypass-edge", action="store_true")
    ap.add_argument("--catalog", default=PUBLIC_CATALOG)
    ap.add_argument("--runs", type=Path)
    ap.add_argument("--datasets", type=Path, default=DATASETS)
    args = ap.parse_args()
    if bool(args.table) == args.all:
        ap.error("give a table, or --all")
    if args.all and not (args.bundle or args.tree or args.runs):
        ap.error("--all needs --bundle, --tree or --runs")
    if args.runs and not args.all:
        ap.error("--runs needs --all")

    try:
        if args.table:
            descriptors, _ = load_descriptors(args.catalog, {args.table}, args.bypass_edge)
            if args.table not in descriptors:
                raise LakeError(f"{args.table}: not in the lake's meta.descriptors")
            text = encode(descriptors[args.table])
            if args.out:
                args.out.write_text(text, encoding="utf-8")
            else:
                # UTF-8 whatever the locale, and the same bytes `--out` writes: a
                # descriptor carries non-ASCII prose, and `> datapackage.json` is the
                # advertised use, so the console encoding must not decide the file's.
                sys.stdout.flush()
                sys.stdout.buffer.write(text.encode("utf-8"))
                sys.stdout.buffer.flush()
            return 0
        wanted = {t for _, t, _ in protocol_tables(args.datasets)}
        descriptors, publications = load_descriptors(args.catalog, wanted, args.bypass_edge)
        for table in sorted(wanted - set(descriptors)):
            print(f"not yet published: {table}", file=sys.stderr)
        if args.bundle:
            write_bundle(descriptors, args.bundle)
        if args.tree:
            write_tree(args.datasets, descriptors, args.tree, args.bypass_edge)
        if args.runs:
            write_runs(descriptors, publications, args.runs)
    except LakeError as e:
        print(f"emit_descriptor: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
