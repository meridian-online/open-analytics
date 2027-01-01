#!/usr/bin/env python3
# /// script
# requires-python = "==3.12.*"
# dependencies = []
# ///
"""The registry's fields agree with each other, and the check can fail.

`datasets/registry.json` says in prose how a dataset is addressed, and it carries the same
rules as data: each entry's address (its `moves_to`, or its `schema` and `name`) names a namespace, `namespaces` lists the namespaces,
and `reserved` lists the names no one can register. Prose cannot be held to the data it
describes, so a namespace added without being reserved, an address that points at a
namespace the registry does not list, or two entries moving to one address would pass every
other job on this page. `problems()` reads those rules back out of the document and names
each one that fails.

It asserts structure and not today's values. An entry's address is its `moves_to` while it
has one and its `schema`/`name` once the cutover has been made, and the rules hold either way,
so no address is written down here. An alias names an old schema and name; its name must be
reserved unless it is the namespace of the entry's own address (`source.gleif` for `gleif/lei`).

The public-repo rule is held too: the registry names no planning reference and no local
path. The words are written as one-letter character classes so that this file does not
contain them either.

An entry may carry a lifecycle `status` (`active` when absent) with the dates, reason and
successor that go with it, and each status is held to its fields: 90 days' notice before a
delisting, 365 days of pinned snapshots after it. An entry's `dependents` are the other
Protocols in this repository that read its published dataset or declare a join to it; the
list is worked out from the Protocols themselves, so it cannot fall behind them.

Each Protocol the registry points to is named for what it publishes: its manifest's `name:`
is the name of the address it builds (`lei` for `gleif/lei`), or, for a Protocol that builds
several, the name of one of them or their shared namespace (`naturalearth`). arc refuses a
name outside `[a-z][a-z0-9_]*`; this holds the name to the address as well.

Each declared join (`x-joins` in an overrides file) points to the website address of the
table it references, names that table's resource, and names columns that both tables'
overrides declare: `fields` and `where.field` in its own overrides file, and
`reference.fields` in the linked table's (`descriptor.overrides.json`, or
`<table>.overrides.json` for a Protocol of several tables).

Nothing here touches the network, and the shipped registry and Protocols are only read.
"""

from __future__ import annotations

import copy
import json
import re
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from typing import Any

REGISTRY = Path(__file__).resolve().parent.parent / "datasets" / "registry.json"

ADDRESS = re.compile(r"^[a-z][a-z0-9_]*/[a-z][a-z0-9_]*$")
# `<schema>.<name>`: what an entry's old address looks like once it joins `aliases`.
ALIAS = re.compile(r"^[a-z][a-z0-9_]*\.[a-z][a-z0-9_]*$")
KINDS = ("held", "registered", "library")
LEAKS = re.compile(r"bearin[g]|j6d[m]|kat[a]|/Volume[s]/|/User[s]/", re.IGNORECASE)

ENTRY_FIELDS = {"uid", "schema", "name", "title", "aliases", "catalog", "doi", "protocol", "moves_to", "dependents"}
NOTICE_FIELDS = ("deprecated_at", "delists_at", "delisting_reason", "delisting_issue")
# What each status needs; a lifecycle field a status does not need does not belong on it.
STATUS_FIELDS: dict[str, tuple[str, ...]] = {
    "active": (),
    "frozen": (),
    "deprecated": NOTICE_FIELDS,
    "delisted": (*NOTICE_FIELDS, "delisted_at", "snapshots_expire_at"),
    "withdrawn": ("withdrawn_at",),
}
LIFECYCLE_FIELDS = {field for fields in STATUS_FIELDS.values() for field in fields}
NOTICE = timedelta(days=90)
SNAPSHOTS_KEPT = timedelta(days=365)


# A registry that breaks no rule, with invented names: the cases below each break one rule in
# a copy of it, so that a failure names that rule alone and not whatever the shipped registry
# happens to hold.
GOOD: dict[str, Any] = {
    "schemas": {
        "library": "Meridian's curated set.",
        "main": "Held for compatibility views.",
        "source": "Held for compatibility views.",
    },
    "namespaces": {
        "acme": {"kind": "held", "issuer": "Acme Institute", "claimed": False},
        "library": {"kind": "library"},
    },
    "reserved": ["library", "meridian", "acme", "main", "source", "new"],
    "datasets": [
        {"uid": "u-1", "schema": "source", "name": "alpha", "aliases": [], "moves_to": "acme/alpha_2022"},
        {"uid": "u-2", "schema": "crosswalk", "name": "beta", "aliases": [], "moves_to": "library/beta"},
        {"uid": "u-3", "schema": "library", "name": "gamma", "aliases": []},
    ],
}


def address_of(entry: dict[str, Any]) -> Any:
    """Where an entry is addressed: its `moves_to` before the cutover, `<schema>/<name>` after it."""
    if "moves_to" in entry:
        return entry["moves_to"]
    if entry.get("schema") and entry.get("name"):
        return f"{entry['schema']}/{entry['name']}"
    return None


def day(value: Any) -> date | None:
    """`value` as a date when it is written `YYYY-MM-DD`, otherwise nothing."""
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def lifecycle_problems(entry: dict[str, Any], addresses: list[Any]) -> list[str]:
    """Each way one entry's status and the fields that go with it disagree."""
    label = f"{entry.get('schema')}.{entry.get('name')}"
    found = [
        f"{label}: field {field!r} is not one the registry knows"
        for field in entry
        if field not in ENTRY_FIELDS | LIFECYCLE_FIELDS | {"status", "successor"}
    ]
    if "successor" in entry:
        successor = entry["successor"]
        if successor == address_of(entry) or successor not in addresses:
            found.append(f"{label}: successor {successor!r} is not another entry's address")
    status = entry.get("status", "active")
    if status not in STATUS_FIELDS:
        found.append(f"{label}: status {status!r} is not one of {', '.join(STATUS_FIELDS)}")
        return found
    needed = STATUS_FIELDS[status]
    found += [f"{label}: status {status!r} needs `{field}`" for field in needed if not entry.get(field)]
    found += [
        f"{label}: `{field}` does not belong to status {status!r}"
        for field in sorted(LIFECYCLE_FIELDS - set(needed))
        if field in entry
    ]
    dates: dict[str, date] = {}
    for field in needed:
        if field.endswith("_at") and entry.get(field):
            parsed = day(entry[field])
            if parsed is None:
                found.append(f"{label}: `{field}` {entry[field]!r} is not a date written YYYY-MM-DD")
            else:
                dates[field] = parsed
    if {"deprecated_at", "delists_at"} <= dates.keys() and dates["delists_at"] - dates["deprecated_at"] < NOTICE:
        found.append(f"{label}: `delists_at` gives fewer than {NOTICE.days} days' notice")
    if {"delists_at", "delisted_at"} <= dates.keys() and dates["delisted_at"] < dates["delists_at"]:
        found.append(f"{label}: `delisted_at` is before `delists_at`, inside the notice")
    if {"delisted_at", "snapshots_expire_at"} <= dates.keys():
        if dates["snapshots_expire_at"] - dates["delisted_at"] < SNAPSHOTS_KEPT:
            found.append(f"{label}: `snapshots_expire_at` keeps snapshots fewer than {SNAPSHOTS_KEPT.days} days")
    return found


def problems(registry: dict[str, Any], text: str | None = None) -> list[str]:
    """Every rule the registry breaks, each as one sentence. Empty when it breaks none."""
    found: list[str] = []
    datasets = registry.get("datasets") or []
    namespaces = registry.get("namespaces")
    reserved = registry.get("reserved")

    if not isinstance(namespaces, dict) or not namespaces:
        found.append("`namespaces` is missing or empty")
        namespaces = {}
    if not isinstance(reserved, list) or not reserved:
        found.append("`reserved` is missing or empty")
        reserved = []

    uids = [entry.get("uid") for entry in datasets]
    for uid in sorted({str(u) for u in uids if uids.count(u) > 1}):
        found.append(f"uid {uid} belongs to more than one entry")

    targets = [address_of(entry) for entry in datasets]
    for entry in datasets:
        label = f"{entry.get('schema')}.{entry.get('name')}"
        target = address_of(entry)
        if target is None:
            found.append(f"{label}: has no address (`moves_to`, or `schema` and `name`)")
            continue
        field = "moves_to" if "moves_to" in entry else "address"
        if not isinstance(target, str) or not ADDRESS.match(target):
            found.append(f"{label}: {field} {target!r} is not `<namespace>/<name>`")
            continue
        namespace = target.split("/")[0]
        if namespace not in namespaces:
            found.append(f"{label}: {field} namespace {namespace!r} is not a key of `namespaces`")
        if targets.count(target) > 1:
            found.append(f"{label}: {field} {target!r} is claimed by more than one entry")
        for alias in entry.get("aliases") or []:
            if not isinstance(alias, str) or not ALIAS.match(alias):
                found.append(f"{label}: alias {alias!r} is not `<schema>.<name>`")
                continue
            old_schema, old_name = alias.split(".")
            if isinstance(registry.get("schemas"), dict) and old_schema not in registry["schemas"]:
                found.append(f"{label}: alias {alias!r} is in schema {old_schema!r}, which `schemas` does not hold")
            if old_name not in reserved and old_name != namespace:
                found.append(f"{label}: alias {alias!r} names {old_name!r}, which is not in `reserved`")

    for entry in datasets:
        found += lifecycle_problems(entry, targets)

    schemas = registry.get("schemas")
    for schema in sorted(schemas) if isinstance(schemas, dict) else []:
        if schema not in reserved:
            found.append(f"schema {schema!r} is not in `reserved`")

    for name in sorted({n for n in reserved if reserved.count(n) > 1}):
        found.append(f"reserved lists {name!r} more than once")
    for name, space in namespaces.items():
        if name not in reserved:
            found.append(f"namespace {name!r} is not in `reserved`")
        kind = space.get("kind")
        if kind not in KINDS:
            found.append(f"namespace {name!r}: kind {kind!r} is not one of {', '.join(KINDS)}")
        if kind == "held":
            if not isinstance(space.get("claimed"), bool):
                found.append(f"namespace {name!r}: a held namespace carries `claimed`, true or false")
            if not space.get("issuer"):
                found.append(f"namespace {name!r}: a held namespace names its `issuer`")

    leaked = LEAKS.findall(text if text is not None else json.dumps(registry, ensure_ascii=False))
    if leaked:
        found.append(f"the registry is public and names {sorted(set(map(str.lower, leaked)))}")
    return found


MANIFEST_NAME = re.compile(r"^name:[ \t]*['\"]?([^'\"\s#]+)", re.MULTILINE)


def protocol_name_problems(registry: dict[str, Any], root: Path) -> list[str]:
    """Each manifest the registry points to whose `name:` is not its address's name."""
    built: dict[str, list[tuple[str, str]]] = {}
    for entry in registry.get("datasets", []):
        if isinstance(entry, dict) and entry.get("protocol"):
            built.setdefault(entry["protocol"], []).append((str(entry.get("schema")), str(entry.get("name"))))
    found = []
    for protocol, addresses in sorted(built.items()):
        path = root / protocol
        if not path.is_file():
            found.append(f"{protocol}: the registry points to a manifest that does not exist")
            continue
        match = MANIFEST_NAME.search(path.read_text(encoding="utf-8"))
        if not match:
            found.append(f"{protocol}: declares no `name:`")
            continue
        name = match.group(1)
        names = {n for _, n in addresses}
        namespaces = {s for s, _ in addresses}
        if name in names or (len(addresses) > 1 and namespaces == {name}):
            continue
        wanted = " or ".join(f"{n!r}" for n in sorted(names))
        found.append(f"{protocol}: `name: {name}` is not its address's name ({wanted})")
    return found


# How a Protocol names another published dataset: its file or a fixed copy of it on the lake's
# host, or its table in the attached catalogue, under `meridian` or the name it is attached as.
FILE = re.compile(r"openlake\.meridian\.online/([a-z][a-z0-9_]*)/([a-z][a-z0-9_]*)[./]")
ATTACHED = re.compile(r"openlake\.meridian\.online/catalog/open\.ducklake['\"]\s+AS\s+(\w+)", re.IGNORECASE)
# How a declared join names the package it reaches.
JOINED = re.compile(r"meridian\.online/datasets/([a-z][a-z0-9_]*)/([a-z][a-z0-9_]*)/datapackage\.json$")


def reads_of(protocol: Path) -> set[str]:
    """Every `<namespace>/<name>` the Protocol in this directory reads or declares a join to."""
    code: list[str] = []
    for path in protocol.rglob("*"):
        relative = path.relative_to(protocol)
        skipped = {"testdata", "build"} & set(relative.parts) or path.name.startswith("test_") or path.name == "tests.yaml"
        if path.is_file() and path.suffix in (".yaml", ".sql", ".py") and not skipped:
            lines = path.read_text(encoding="utf-8").splitlines()
            code.append("\n".join(line for line in lines if not line.lstrip().startswith(("#", "--"))))
    text = "\n".join(code)
    aliases = "|".join(sorted({"meridian", *ATTACHED.findall(text)}))
    table = re.compile(rf"\b(?:{aliases})\.([a-z][a-z0-9_]*)\.([a-z][a-z0-9_]*)\b")
    found = {f"{m[1]}/{m[2]}" for pattern in (FILE, table) for m in pattern.finditer(text)}
    # `descriptor.overrides.json`, or one `<table>.overrides.json` for each table of several.
    for overrides in sorted(protocol.glob("*.overrides.json")):
        joins = json.loads(overrides.read_text(encoding="utf-8")).get("x-joins", {}).get("joins", [])
        found |= {f"{m[1]}/{m[2]}" for join in joins if (m := JOINED.search(join.get("package") or ""))}
    return found


def dependent_problems(registry: dict[str, Any], root: Path) -> list[str]:
    """Each entry whose `dependents` differs from the other Protocols that read or join it."""
    # Every Protocol two levels down: under `datasets/`, `examples/`, `analyses/` and the like.
    reads = {
        manifest.relative_to(root).as_posix(): reads_of(manifest.parent) for manifest in sorted(root.glob("*/*/arcform.yaml"))
    }
    found = []
    for entry in registry.get("datasets", []):
        address = address_of(entry)
        wanted = {path for path, read in reads.items() if address in read and path != entry.get("protocol")}
        listed = set(entry.get("dependents") or [])
        found += [f"{address}: `dependents` leaves out {path}" for path in sorted(wanted - listed)]
        found += [
            f"{address}: `dependents` lists {path}, which neither reads nor joins it"
            for path in sorted(listed - wanted)
        ]
    return found


SITE_LINK = re.compile(r"^https://meridian\.online/datasets/([a-z][a-z0-9_]*)/([a-z][a-z0-9_]*)/datapackage\.json$")


def join_columns(value: Any) -> list[str] | None:
    """One or more non-empty column names as declared in `fields` or `reference.fields`."""
    if isinstance(value, str) and value:
        return [value]
    if isinstance(value, list) and value and all(isinstance(item, str) and item for item in value):
        return value
    return None


def join_link_problems(root: Path) -> list[str]:
    """Each declared join whose link, resource or column names disagree with the two tables.

    The repository commits no descriptor, so a link into it would 404, and a wrong link or
    stale column name is stamped into the published file, where only a republish corrects it.
    """
    # table -> the folder of the Protocol whose publish step names it
    owner = {
        table: manifest.parent.name
        for manifest in root.glob("datasets/*/arcform.yaml")
        for table in re.findall(r"^\s+- table: (\S+)\s*$", manifest.read_text(encoding="utf-8"), re.MULTILINE)
    }
    tables_per_folder: dict[str, int] = {}
    for folder in owner.values():
        tables_per_folder[folder] = tables_per_folder.get(folder, 0) + 1
    overrides_cache: dict[Path, dict[str, Any]] = {}

    def load_overrides(path: Path) -> dict[str, Any]:
        if path not in overrides_cache:
            overrides_cache[path] = json.loads(path.read_text(encoding="utf-8"))
        return overrides_cache[path]

    found = []
    for overrides in sorted(root.glob("datasets/*/*overrides.json")):
        doc = load_overrides(overrides)
        joins = (doc.get("x-joins") or {}).get("joins") or []
        if not joins:
            continue
        own_rel = overrides.relative_to(root).as_posix()
        own_fields = doc.get("fields") if isinstance(doc.get("fields"), dict) else {}
        for join in joins:
            label = f"{own_rel} join {join.get('name')!r}"
            local = join_columns(join.get("fields"))
            if local is None:
                found.append(f"{label}: declares no `fields`")
            else:
                for col in local:
                    if col not in own_fields:
                        found.append(f"{label}: field {col!r} is not in {own_rel}'s `fields`")

            where = join.get("where")
            if where is not None:
                where_field = where.get("field") if isinstance(where, dict) else None
                if not isinstance(where_field, str) or not where_field:
                    found.append(f"{label}: `where` names no `field`")
                elif where_field not in own_fields:
                    found.append(f"{label}: where.field {where_field!r} is not in {own_rel}'s `fields`")

            link = SITE_LINK.match(join.get("package") or "")
            if link is None:
                found.append(f"{label}: package {join.get('package')!r} is not a site descriptor address")
                continue
            table = f"{link[1]}.{link[2]}"
            reference = join.get("reference") if isinstance(join.get("reference"), dict) else {}
            resource = reference.get("resource")
            if table not in owner:
                found.append(f"{label}: no Protocol publishes {table}")
                continue
            folder = owner[table]
            multi = tables_per_folder[folder] > 1
            # A Protocol of one table is a package named by its folder; of several, each by its table.
            expected_resource = link[2] if multi else folder
            if resource != expected_resource:
                found.append(f"{label}: links {table} but references resource {resource!r}")
                continue

            target_cols = join_columns(reference.get("fields"))
            if target_cols is None:
                found.append(f"{label}: `reference` declares no `fields`")
                continue
            if local is not None and len(local) != len(target_cols):
                found.append(f"{label}: maps {len(local)} field(s) onto {len(target_cols)}")
            target_name = f"{link[2]}.overrides.json" if multi else "descriptor.overrides.json"
            target_path = root / "datasets" / folder / target_name
            target_rel = target_path.relative_to(root).as_posix()
            if not target_path.is_file():
                found.append(f"{label}: linked table {table} has no {target_rel}")
                continue
            target_doc = load_overrides(target_path)
            target_fields = target_doc.get("fields") if isinstance(target_doc.get("fields"), dict) else {}
            for col in target_cols:
                if col not in target_fields:
                    found.append(f"{label}: reference.fields {col!r} is not in {target_rel}'s `fields`")
    return found


class JoinLinks(unittest.TestCase):
    ROOT = REGISTRY.parent.parent
    SITE = "https://meridian.online/datasets/acme/{}/datapackage.json"

    def test_every_shipped_join_links_the_table_it_references(self) -> None:
        shipped = [path for path in self.ROOT.glob("datasets/*/*overrides.json") if '"x-joins"' in path.read_text(encoding="utf-8")]
        self.assertTrue(shipped, "no shipped overrides declare a join")
        self.assertEqual(join_link_problems(self.ROOT), [])

    def problems_with(
        self,
        package: str = SITE.format("gadgets"),
        *,
        titles: bool = False,
        resource: str = "gadgets",
        fields: Any = ("gadget_id",),
        where: Any = None,
        reference_fields: Any = ("id",),
        write_target_overrides: bool = True,
    ) -> list[str]:
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            for name in ("widgets", "gadgets"):
                folder = root / "datasets" / name
                folder.mkdir(parents=True)
                (folder / "arcform.yaml").write_text(f"with:\n  tables:\n    - table: acme.{name}\n", encoding="utf-8")
            # `gadgets` publishes a second table, so its folder's name alone does not say which.
            if titles:
                with (root / "datasets" / "gadgets" / "arcform.yaml").open("a", encoding="utf-8") as manifest:
                    manifest.write("    - table: acme.gadgets_titles\n")
                if write_target_overrides:
                    (root / "datasets" / "gadgets" / "gadgets.overrides.json").write_text(
                        json.dumps({"fields": {"id": {}}}), encoding="utf-8"
                    )
                    (root / "datasets" / "gadgets" / "gadgets_titles.overrides.json").write_text(
                        json.dumps({"fields": {"title_id": {}}}), encoding="utf-8"
                    )
            elif write_target_overrides:
                (root / "datasets" / "gadgets" / "descriptor.overrides.json").write_text(
                    json.dumps({"fields": {"id": {}}}), encoding="utf-8"
                )
            join: dict[str, Any] = {
                "name": "to_gadgets",
                "package": package,
                "fields": list(fields) if isinstance(fields, tuple) else fields,
                "reference": {
                    "resource": resource,
                    "fields": list(reference_fields) if isinstance(reference_fields, tuple) else reference_fields,
                },
            }
            if where is not None:
                join["where"] = where
            overrides = root / "datasets" / "widgets" / "descriptor.overrides.json"
            overrides.write_text(
                json.dumps({"fields": {"gadget_id": {}, "kind": {}}, "x-joins": {"joins": [join]}}),
                encoding="utf-8",
            )
            return join_link_problems(root)

    def test_a_link_that_is_not_the_tables_address_is_named(self) -> None:
        self.assertEqual(self.problems_with(self.SITE.format("gadgets")), [])
        self.assertEqual(self.problems_with(self.SITE.format("gadgets"), titles=True), [])
        self.assertEqual(len(self.problems_with(self.SITE.format("gadgets_titles"), titles=True)), 1)
        for package, said in (
            ("https://github.com/acme/data/blob/main/datasets/gadgets/datapackage.json", "not a site descriptor address"),
            (self.SITE.format("gizmos"), "no Protocol publishes acme.gizmos"),
            (self.SITE.format("widgets"), "links acme.widgets but references resource 'gadgets'"),
        ):
            with self.subTest(package=package):
                found = self.problems_with(package)
                self.assertEqual(len(found), 1, found)
                self.assertIn(said, found[0])

    def test_a_misnamed_join_column_is_named(self) -> None:
        self.assertEqual(self.problems_with(where={"field": "kind", "equals": "a"}), [])
        self.assertEqual(
            self.problems_with(
                self.SITE.format("gadgets_titles"),
                titles=True,
                resource="gadgets_titles",
                reference_fields=("title_id",),
            ),
            [],
        )
        cases = (
            ("fields", {"fields": ("old_id",)}, "field 'old_id' is not in datasets/widgets/descriptor.overrides.json's `fields`"),
            ("empty fields", {"fields": []}, "declares no `fields`"),
            (
                "where.field",
                {"where": {"field": "old_kind", "equals": "a"}},
                "where.field 'old_kind' is not in datasets/widgets/descriptor.overrides.json's `fields`",
            ),
            ("empty where.field", {"where": {"equals": "a"}}, "`where` names no `field`"),
            (
                "reference.fields on single-table protocol",
                {"reference_fields": ("old_id",)},
                "reference.fields 'old_id' is not in datasets/gadgets/descriptor.overrides.json's `fields`",
            ),
            (
                "reference.fields on multi-table protocol",
                {
                    "package": self.SITE.format("gadgets_titles"),
                    "titles": True,
                    "resource": "gadgets_titles",
                    "reference_fields": ("id",),
                },
                "reference.fields 'id' is not in datasets/gadgets/gadgets_titles.overrides.json's `fields`",
            ),
            ("empty reference.fields", {"reference_fields": []}, "`reference` declares no `fields`"),
            (
                "mismatched field counts",
                {"fields": ("gadget_id", "kind"), "reference_fields": ("id",)},
                "maps 2 field(s) onto 1",
            ),
            (
                "missing linked overrides file",
                {"write_target_overrides": False},
                "linked table acme.gadgets has no datasets/gadgets/descriptor.overrides.json",
            ),
        )
        for name, kwargs, said in cases:
            with self.subTest(case=name):
                found = self.problems_with(**kwargs)
                self.assertEqual(len(found), 1, found)
                self.assertIn(said, found[0])


class ProtocolsTakeTheirAddressesNames(unittest.TestCase):
    def test_each_shipped_protocol_is_named_for_its_address(self) -> None:
        registry = json.loads(REGISTRY.read_text(encoding="utf-8"))
        self.assertEqual(protocol_name_problems(registry, REGISTRY.parent.parent), [])

    def write(self, root: Path, rel: str, name: str) -> None:
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(f"# a comment\nname: {name}\nengine: duckdb\n", encoding="utf-8")

    def test_a_protocol_named_for_its_old_slug_is_named(self) -> None:
        import tempfile

        registry = {"datasets": [{"schema": "gleif", "name": "lei", "protocol": "datasets/gleif/arcform.yaml"}]}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.write(root, "datasets/gleif/arcform.yaml", "gleif")
            self.assertEqual(
                protocol_name_problems(registry, root),
                ["datasets/gleif/arcform.yaml: `name: gleif` is not its address's name ('lei')"],
            )
            self.write(root, "datasets/gleif/arcform.yaml", "lei")
            self.assertEqual(protocol_name_problems(registry, root), [])

    def test_a_protocol_of_several_tables_takes_one_name_or_their_namespace(self) -> None:
        import tempfile

        registry = {
            "datasets": [
                {"schema": "ne", "name": "countries", "protocol": "d/ne/arcform.yaml"},
                {"schema": "ne", "name": "names", "protocol": "d/ne/arcform.yaml"},
            ]
        }
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name, ok in (("countries", True), ("ne", True), ("other", False)):
                with self.subTest(name=name):
                    self.write(root, "d/ne/arcform.yaml", name)
                    self.assertEqual(protocol_name_problems(registry, root) == [], ok)


class RegistryAgreesWithItself(unittest.TestCase):
    def test_the_shipped_registry_breaks_no_rule(self) -> None:
        text = REGISTRY.read_text(encoding="utf-8")
        self.assertEqual(problems(json.loads(text), text), [])

    def test_the_fixture_the_cases_start_from_breaks_no_rule(self) -> None:
        self.assertEqual(problems(self.good()), [])

    # ------------------------------------------------- the check can fail, and on what

    def good(self) -> dict[str, Any]:
        return copy.deepcopy(GOOD)

    def test_a_repeated_uid_is_named(self) -> None:
        registry = self.good()
        registry["datasets"][1]["uid"] = registry["datasets"][0]["uid"]
        self.assertEqual(
            problems(registry),
            [f"uid {registry['datasets'][0]['uid']} belongs to more than one entry"],
        )

    def test_a_moves_to_that_is_not_an_address_is_named(self) -> None:
        for bad in ("alpha", "Acme/alpha", "acme/alpha/extra", "acme.alpha", "acme/2alpha", ""):
            with self.subTest(bad=bad):
                registry = self.good()
                registry["datasets"][0]["moves_to"] = bad
                self.assertEqual(len(problems(registry)), 1)
                self.assertIn("is not `<namespace>/<name>`", problems(registry)[0])

    def test_a_moves_to_into_an_unlisted_namespace_is_named(self) -> None:
        registry = self.good()
        registry["datasets"][0]["moves_to"] = "nowhere/alpha"
        self.assertEqual(len(problems(registry)), 1)
        self.assertIn("'nowhere' is not a key of `namespaces`", problems(registry)[0])

    def test_two_entries_moving_to_one_address_are_named(self) -> None:
        registry = self.good()
        registry["datasets"][1]["moves_to"] = registry["datasets"][0]["moves_to"]
        self.assertEqual(len(problems(registry)), 2)
        self.assertTrue(all("claimed by more than one entry" in line for line in problems(registry)))

    def test_a_namespace_that_is_not_reserved_is_named(self) -> None:
        registry = self.good()
        registry["reserved"].remove("acme")
        self.assertEqual(problems(registry), ["namespace 'acme' is not in `reserved`"])

    def test_a_reserved_name_repeated_is_named_once(self) -> None:
        registry = self.good()
        registry["reserved"] += ["acme", "acme", "new"]
        self.assertEqual(
            problems(registry),
            ["reserved lists 'acme' more than once", "reserved lists 'new' more than once"],
        )

    def test_a_held_namespace_without_a_claim_state_or_issuer_is_named(self) -> None:
        for field in ("claimed", "issuer"):
            with self.subTest(field=field):
                registry = self.good()
                del registry["namespaces"]["acme"][field]
                self.assertEqual(len(problems(registry)), 1)
                self.assertIn("'acme'", problems(registry)[0])

    def test_a_namespace_of_no_known_kind_is_named(self) -> None:
        registry = self.good()
        registry["namespaces"]["library"]["kind"] = "curated"
        self.assertEqual(len(problems(registry)), 1)
        self.assertIn("kind 'curated'", problems(registry)[0])

    def test_a_missing_namespaces_object_is_named_not_crashed_on(self) -> None:
        registry = self.good()
        del registry["namespaces"]
        self.assertEqual(problems(registry)[0], "`namespaces` is missing or empty")

    def test_an_alias_that_is_not_an_old_address_is_named(self) -> None:
        registry = self.good()
        registry["datasets"][0]["aliases"] = ["source.acme", "alpha"]
        self.assertEqual(len(problems(registry)), 1)
        self.assertIn("alias 'alpha' is not `<schema>.<name>`", problems(registry)[0])

    def test_a_schema_that_is_not_reserved_is_named(self) -> None:
        registry = self.good()
        registry["schemas"]["loose"] = "A schema nobody reserved."
        self.assertEqual(problems(registry), ["schema 'loose' is not in `reserved`"])

    def test_an_alias_whose_old_name_is_not_reserved_is_named(self) -> None:
        registry = self.good()
        registry["datasets"][0]["aliases"] = ["source.gamma"]
        self.assertEqual(len(problems(registry)), 1)
        self.assertIn("'gamma'", problems(registry)[0])
        self.assertIn("reserved", problems(registry)[0])

    def test_an_alias_naming_its_own_namespace_needs_no_reservation(self) -> None:
        registry = self.good()
        registry["namespaces"]["alpha"] = {"kind": "held", "issuer": "Alpha Agency", "claimed": False}
        registry["datasets"].append(
            {"uid": "u-4", "schema": "alpha", "name": "lei", "aliases": ["source.alpha"]}
        )
        self.assertEqual(problems(registry), ["namespace 'alpha' is not in `reserved`"])

    def test_an_entry_at_its_address_is_held_to_the_address_rules(self) -> None:
        registry = self.good()
        registry["datasets"][2]["schema"] = "nowhere"
        self.assertEqual(len(problems(registry)), 1)
        self.assertIn("'nowhere' is not a key of `namespaces`", problems(registry)[0])

        registry = self.good()
        registry["datasets"].append({**registry["datasets"][2], "uid": "u-5"})
        self.assertEqual(len(problems(registry)), 2)
        self.assertTrue(all("claimed by more than one entry" in line for line in problems(registry)))

    def test_an_alias_in_a_schema_nobody_holds_is_named(self) -> None:
        registry = self.good()
        registry["datasets"][0]["aliases"] = ["legacy.acme"]
        self.assertEqual(len(problems(registry)), 1)
        self.assertIn("schema 'legacy', which `schemas` does not hold", problems(registry)[0])

    def test_an_entry_with_no_address_is_named(self) -> None:
        registry = self.good()
        del registry["datasets"][2]["schema"]
        self.assertEqual(
            problems(registry),
            ["None.gamma: has no address (`moves_to`, or `schema` and `name`)"],
        )

    def test_a_planning_reference_or_local_path_is_named(self) -> None:
        for leak in ("see bear" + "ing", "j6" + "dm", "Ka" + "ta", "/Vol" + "umes/Dev", "/Us" + "ers/me"):
            with self.subTest(leak=leak):
                registry = self.good()
                registry["note"] = "an invented note " + leak
                self.assertEqual(len(problems(registry)), 1)
                self.assertIn("is public and names", problems(registry)[0])


class LifecycleAndDependents(unittest.TestCase):
    def good(self) -> dict[str, Any]:
        return copy.deepcopy(GOOD)

    def entry(self, **fields: Any) -> dict[str, Any]:
        registry = self.good()
        registry["datasets"][2].update(fields)
        return registry

    DEPRECATED = {
        "status": "deprecated",
        "deprecated_at": "2030-01-01",
        "delists_at": "2030-04-01",
        "delisting_reason": "Little used.",
        "delisting_issue": "https://example.org/issues/1",
    }
    DELISTED = {**DEPRECATED, "status": "delisted", "delisted_at": "2030-04-01", "snapshots_expire_at": "2031-04-01"}

    def test_each_status_with_its_fields_breaks_no_rule(self) -> None:
        cases = (
            {"status": "active"},
            {"status": "frozen"},
            self.DEPRECATED,
            self.DELISTED,
            {**self.DELISTED, "successor": "library/beta"},
            {"status": "withdrawn", "withdrawn_at": "2030-01-01"},
        )
        for fields in cases:
            with self.subTest(fields=fields):
                self.assertEqual(problems(self.entry(**fields)), [])

    def test_a_lifecycle_fault_is_named(self) -> None:
        cases = (
            ({"status": "retired"}, "status 'retired' is not one of"),
            ({"staus": "frozen"}, "field 'staus' is not one the registry knows"),
            ({**self.DEPRECATED, "delists_at": "1 April 2030"}, "`delists_at` '1 April 2030' is not a date"),
            ({**self.DEPRECATED, "delists_at": "2030-02-30"}, "`delists_at` '2030-02-30' is not a date"),
            ({**self.DEPRECATED, "delists_at": "2030-03-31"}, "fewer than 90 days"),
            ({k: v for k, v in self.DEPRECATED.items() if k != "delisting_reason"}, "needs `delisting_reason`"),
            ({k: v for k, v in self.DEPRECATED.items() if k != "delisting_issue"}, "needs `delisting_issue`"),
            ({**self.DELISTED, "delisted_at": "2030-03-31"}, "`delisted_at` is before `delists_at`"),
            ({**self.DELISTED, "snapshots_expire_at": "2031-03-31"}, "fewer than 365 days"),
            ({"status": "withdrawn"}, "needs `withdrawn_at`"),
            ({"delists_at": "2030-04-01"}, "`delists_at` does not belong to status 'active'"),
            ({**self.DEPRECATED, "delisted_at": "2030-04-01"}, "`delisted_at` does not belong"),
            ({"successor": "library/nothing"}, "successor 'library/nothing' is not another entry"),
            ({"successor": "library/gamma"}, "successor 'library/gamma' is not another entry"),
        )
        for fields, message in cases:
            with self.subTest(message=message, fields=fields):
                found = problems(self.entry(**fields))
                self.assertEqual(len(found), 1, found)
                self.assertIn(message, found[0])

    def build(self, root: Path, files: dict[str, str]) -> None:
        for rel, text in files.items():
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text(text, encoding="utf-8")

    def test_dependents_are_the_protocols_that_read_or_join_a_dataset(self) -> None:
        import tempfile

        def entry(name: str, protocol: str, dependents: list[str] | None = None) -> dict[str, Any]:
            made = {"schema": "acme", "name": name, "protocol": f"datasets/{protocol}/arcform.yaml"}
            return made if dependents is None else {**made, "dependents": dependents}

        files = {
            # Its own published file, and a commented-out read, are not dependencies.
            "datasets/up/arcform.yaml": "name: up\n# https://openlake.meridian.online/acme/other.parquet\n"
            "url: https://openlake.meridian.online/acme/up.parquet\n",
            "datasets/other/arcform.yaml": "name: other\n",
            "datasets/reads/arcform.yaml": "url: https://openlake.meridian.online/acme/up.parquet\n",
            "datasets/sql/arcform.yaml": "name: sql\n",
            "datasets/sql/models/a.sql": "-- meridian.acme.other\nSELECT * FROM meridian.acme.up;\n",
            "datasets/joins/arcform.yaml": "name: joins\n",
            "datasets/joins/descriptor.overrides.json": json.dumps(
                {"x-joins": {"joins": [{"package": "https://meridian.online/datasets/acme/up/datapackage.json"}]}}
            ),
            # An analysis beside the datasets, attaching the lake under a name of its own.
            "analyses/study/arcform.yaml": "name: study\n",
            "analyses/study/models/read.sql": "ATTACH 'ducklake:https://openlake.meridian.online/catalog/open.ducklake' "
            "AS lake\n  (READ_ONLY);\nSELECT * FROM lake.acme.up;\n",
            # A Protocol of several tables declares each table's joins in that table's overrides.
            "datasets/many/arcform.yaml": "name: many\n",
            "datasets/many/pairs.overrides.json": json.dumps(
                {"x-joins": {"joins": [{"package": "https://meridian.online/datasets/acme/up/datapackage.json"}]}}
            ),
            # A Protocol's test cases and a stand-in for the lake in test data read nothing.
            "datasets/other/tests.yaml": "sql: SELECT * FROM meridian.acme.up\n",
            "datasets/other/testdata/x.sql": "SELECT * FROM meridian.acme.up;\n",
        }
        wanted = ["analyses/study/arcform.yaml"]
        wanted += [f"datasets/{n}/arcform.yaml" for n in ("joins", "many", "reads", "sql")]
        registry = {"datasets": [entry("up", "up", wanted), entry("other", "other")]}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.build(root, files)
            self.assertEqual(dependent_problems(registry, root), [])
            registry["datasets"][0]["dependents"] = wanted[1:]
            registry["datasets"][1]["dependents"] = [wanted[0]]
            self.assertEqual(
                dependent_problems(registry, root),
                [
                    f"acme/up: `dependents` leaves out {wanted[0]}",
                    f"acme/other: `dependents` lists {wanted[0]}, which neither reads nor joins it",
                ],
            )

    def test_the_shipped_dependents_match_the_shipped_protocols(self) -> None:
        registry = json.loads(REGISTRY.read_text(encoding="utf-8"))
        self.assertEqual(dependent_problems(registry, REGISTRY.parent.parent), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
