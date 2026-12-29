#!/usr/bin/env python3
"""Self-test for emit_descriptor.py, against a scratch DuckLake whose Run logs and readable
copies a local http server serves (test_lake_catalogue.FakeLake)."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from test_lake_catalogue import FakeLake, descriptor

EMITTER = Path(__file__).with_name("emit_descriptor.py")

COPIES = {"census.fips": ("census/fips.parquet", b"fips bytes"), "bls.soc_2018": ("bls/soc_2018.parquet", b"soc bytes!")}
NAMES = {"census.fips": "fips", "bls.soc_2018": "soc_2018"}


def hexdigest(table: str) -> str:
    return hashlib.sha256(COPIES[table][1]).hexdigest()


def arcform(tables: list[tuple[str, str]]) -> str:
    rows = "".join(
        f"        - table: {t}\n          descriptor: {d}\n" for t, d in tables
    )
    return (
        "name: scratch\nsteps:\n  - name: other\n    op: http_fetch@1\n"
        "  - name: publish\n    op: ducklake_write@1\n    with:\n      tables:\n" + rows
    )


class Scratch:
    """A lake storing and publishing `stored` (default both tables) and a datasets tree, in one temp dir."""

    def __init__(self, tmp: str, stored=None, published=None, description=None) -> None:
        self.root = Path(tmp)
        self.lake = FakeLake(self.root)
        stored = list(COPIES) if stored is None else stored
        published = stored if published is None else published
        self.stored = {}
        for t in stored:
            d = descriptor(NAMES[t], self.lake.url(COPIES[t][0]))
            if description:
                d["description"] = description
            self.stored[t] = d
            self.lake.store(t, d)
        self.lake.publish({t: COPIES[t] for t in published})
        self.catalog = self.lake.catalog
        self.datasets = self.root / "src" / "datasets"
        for slug, tables in {
            "fips": [("census.fips", "datapackage.json")],
            "soc_2018": [("bls.soc_2018", "soc_2018.datapackage.json")],
        }.items():
            d = self.datasets / slug
            (d / "build").mkdir(parents=True)
            (d / "build" / "leftover.parquet").write_text("x")
            (d / "arcform.yaml").write_text(arcform(tables))
            (d / "descriptor.overrides.json").write_text("{}")
            for _, name in tables:
                (d / name).write_text('{"committed": true}')
            (d / "other.datapackage.json").write_text('{"committed": true}')
        (self.datasets / "label-agreement.json").write_text("{}")

    def close(self) -> None:
        self.lake.close()

    def created(self) -> str:
        import lake_catalogue

        return lake_catalogue.read_lake(str(self.catalog)).writes["census.fips"][0].published

    def run(self, *args: str, catalog=None, env=None, text=True) -> subprocess.CompletedProcess:
        return subprocess.run(
            [
                sys.executable,
                str(EMITTER),
                "--catalog",
                catalog or f"ducklake:{self.catalog}",
                "--datasets",
                str(self.datasets),
                *args,
            ],
            capture_output=True,
            text=text,
            check=False,
            env=env,
        )


def scratch(case: unittest.TestCase, **kwargs) -> Scratch:
    tmp = tempfile.TemporaryDirectory()
    case.addCleanup(tmp.cleanup)
    s = Scratch(tmp.name, **kwargs)
    case.addCleanup(s.close)
    return s


class Emit(unittest.TestCase):
    def test_single_table_round_trips(self) -> None:
        s = scratch(self)
        r = s.run("census.fips")
        self.assertEqual(r.returncode, 0, r.stderr)
        want = json.loads(json.dumps(s.stored["census.fips"]))
        want["created"] = s.created()
        want["resources"][0]["bytes"] = len(COPIES["census.fips"][1])
        want["resources"][0]["hash"] = f"sha256:{hexdigest('census.fips')}"
        self.assertEqual(json.loads(r.stdout), want)

    def test_a_stored_table_no_snapshot_publishes_is_refused(self) -> None:
        s = scratch(self, published=["bls.soc_2018"])
        r = s.run("census.fips")
        self.assertEqual(r.returncode, 1)
        self.assertIn("census.fips", r.stderr)
        self.assertIn("no catalogue snapshot publishes this table", r.stderr)
        self.assertNotIn("Traceback", r.stderr)

    def test_unreachable_catalogue_refused(self) -> None:
        s = scratch(self)
        r = s.run("census.fips", catalog="ducklake:/nonexistent/x.ducklake")
        self.assertEqual(r.returncode, 1)
        self.assertIn("/nonexistent/x.ducklake", r.stderr)

    def test_tree_layout(self) -> None:
        s = scratch(self)
        out = s.root / "out"
        r = s.run("--all", "--tree", str(out))
        self.assertEqual(r.returncode, 0, r.stderr)
        d = out / "datasets"
        self.assertEqual(json.loads((d / "fips" / "datapackage.json").read_text())["name"], "fips")
        soc = json.loads((d / "soc_2018" / "soc_2018.datapackage.json").read_text())
        self.assertEqual(soc["created"], s.created())
        self.assertTrue((d / "label-agreement.json").is_file())
        self.assertTrue((d / "fips" / "descriptor.overrides.json").is_file())
        self.assertTrue((d / "soc_2018" / "descriptor.overrides.json").is_file())
        self.assertEqual(list(out.rglob("build")), [])

    def test_bypass_edge(self) -> None:
        s = scratch(self)
        plain, bypass = s.root / "plain", s.root / "bypass"
        self.assertEqual(s.run("--all", "--tree", str(plain)).returncode, 0)
        self.assertEqual(s.run("--all", "--tree", str(bypass), "--bypass-edge").returncode, 0)
        fips = s.lake.url(COPIES["census.fips"][0])
        p = json.loads((plain / "datasets/fips/datapackage.json").read_text())
        self.assertEqual(p["resources"][0]["path"], fips)
        b = json.loads((bypass / "datasets/fips/datapackage.json").read_text())
        self.assertEqual(b["resources"][0]["path"], f"{fips}?v={hexdigest('census.fips')[:16]}")
        b = json.loads((bypass / "datasets/soc_2018/soc_2018.datapackage.json").read_text())
        soc = s.lake.url(COPIES["bls.soc_2018"][0])
        self.assertEqual(b["resources"][0]["path"], f"{soc}?v={hexdigest('bls.soc_2018')[:16]}")

    def test_runs_names_each_tables_copy_and_run_log(self) -> None:
        s = scratch(self)
        runs = s.root / "runs.json"
        r = s.run("--all", "--tree", str(s.root / "out"), "--runs", str(runs))
        self.assertEqual(r.returncode, 0, r.stderr)
        log = s.lake.url("runs/run-1.json")
        self.assertEqual(
            json.loads(runs.read_text()),
            {t: {"url": s.lake.url(k), "run_log": log} for t, (k, _) in COPIES.items()},
        )

    def test_runs_alone(self) -> None:
        s = scratch(self)
        runs = s.root / "runs.json"
        r = s.run("--all", "--runs", str(runs))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(sorted(json.loads(runs.read_text())), sorted(COPIES))

    def test_bypass_edge_reads_each_copy_from_the_origin(self) -> None:
        s = scratch(self)
        s.lake.stale_at_edge(COPIES["census.fips"][0], b"older")
        self.assertEqual(s.run("census.fips").returncode, 1)
        r = s.run("census.fips", "--bypass-edge")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout)["resources"][0]["bytes"], len(COPIES["census.fips"][1]))

    def test_runs_needs_all(self) -> None:
        s = scratch(self)
        r = s.run("census.fips", "--runs", str(s.root / "runs.json"))
        self.assertEqual(r.returncode, 2)
        self.assertIn("--runs needs --all", r.stderr)

    def test_unpublished_table_omitted(self) -> None:
        s = scratch(self, stored=["census.fips"])
        out, bundle = s.root / "out", s.root / "bundle.json"
        r = s.run("--all", "--tree", str(out))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("not yet published: bls.soc_2018", r.stderr)
        self.assertFalse((out / "datasets/soc_2018/soc_2018.datapackage.json").exists())
        self.assertFalse((out / "datasets/soc_2018/other.datapackage.json").exists())
        self.assertEqual(list((out / "datasets/soc_2018").glob("*datapackage.json")), [])
        self.assertTrue((out / "datasets/fips/datapackage.json").is_file())
        r = s.run("--all", "--bundle", str(bundle))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("not yet published: bls.soc_2018", r.stderr)
        self.assertEqual(list(json.loads(bundle.read_text())), ["census.fips"])

    def test_single_table_ignores_other_tables_gaps(self) -> None:
        s = scratch(self, published=["census.fips"])
        r = s.run("census.fips")
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_one_encoding_for_every_mode(self) -> None:
        s = scratch(self, stored=["census.fips"], description="Census\u2019s codes")
        single = s.run("census.fips").stdout
        out = s.root / "out"
        s.run("--all", "--tree", str(out))
        tree = (out / "datasets/fips/datapackage.json").read_text(encoding="utf-8")
        self.assertEqual(single, tree)
        self.assertIn("Census\u2019s", single)

    def test_single_table_stdout_is_utf8_whatever_the_locale(self) -> None:
        s = scratch(self, stored=["census.fips"], description="Census\u2019s codes")
        out = s.root / "single.json"
        self.assertEqual(s.run("census.fips", "--out", str(out)).returncode, 0)
        env = {**os.environ, "PYTHONIOENCODING": "ascii", "LC_ALL": "C", "LANG": "C", "PYTHONUTF8": "0"}
        r = s.run("census.fips", env=env, text=False)
        self.assertEqual(r.returncode, 0, r.stderr.decode("utf-8", "replace"))
        self.assertEqual(r.stdout, out.read_bytes())
        self.assertIn("Census\u2019s".encode("utf-8"), r.stdout)

    def test_ducklake_write_inside_a_block_gives_its_tables_to_protocol_tables(self) -> None:
        import emit_descriptor

        s = scratch(self)
        (s.datasets / "fips" / "arcform.yaml").write_text(
            "name: fips\n"
            "steps:\n"
            "  - name: maybe_publish\n"
            "    only_if: \"SELECT true\"\n"
            "    steps:\n"
            "      - name: publish\n"
            "        op: ducklake_write@1\n"
            "        with:\n"
            "          tables:\n"
            "            - table: census.fips\n"
            "              descriptor: build/datapackage.json\n",
            encoding="utf-8",
        )
        self.assertIn(
            ("fips", "census.fips", "datapackage.json"),
            emit_descriptor.protocol_tables(s.datasets),
        )
        out = s.root / "out"
        r = s.run("--all", "--tree", str(out))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads((out / "datasets" / "fips" / "datapackage.json").read_text())["name"], "fips")


class LakeBundleFixtures(unittest.TestCase):
    """The lake bundle the tests read is one snapshot, copied into each Protocol whose
    `arc test` fixtures `emit_descriptors`, because a fixture lives in its Protocol's folder.
    A copy regenerated without the others would test that Protocol against another lake."""

    def test_every_protocol_copy_is_the_scripts_copy(self) -> None:
        root = Path(__file__).resolve().parent.parent
        canonical = (root / "scripts" / "testdata" / "lake_descriptors.json").read_bytes()
        copies = sorted((root / "datasets").glob("*/testdata/lake_descriptors.json"))
        self.assertTrue(copies, "no Protocol carries a lake bundle fixture")
        for copy in copies:
            with self.subTest(copy=str(copy.relative_to(root))):
                self.assertEqual(copy.read_bytes(), canonical, "regenerate every copy together")


if __name__ == "__main__":
    unittest.main()
