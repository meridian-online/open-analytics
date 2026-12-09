#!/usr/bin/env python3
"""Self-test for lake_catalogue.py, against a scratch DuckLake whose Run logs and readable
copies a local http server serves, laid out as the live lake is."""

from __future__ import annotations

import hashlib
import http.server
import json
import tempfile
import threading
import unittest
from pathlib import Path

import duckdb

import lake_catalogue as lcat


class _Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args: object) -> None:
        pass

    def do_GET(self) -> None:
        path = self.path.split("?", 1)[0]
        # An edge still holding an older copy answers the plain address; a query string
        # reaches the origin.
        stale = self.server.stale.get(path) if "?" not in self.path else None  # type: ignore[attr-defined]
        body = stale if stale is not None else self.server.objects.get(path)  # type: ignore[attr-defined]
        if body is None:
            self.send_response(404)
            self.end_headers()
            return
        if self.headers.get("Range") == "bytes=0-0":
            if not body:
                self.send_response(416)
                self.send_header("Content-Range", "bytes */0")
                self.end_headers()
                return
            self.send_response(206)
            self.send_header("Content-Range", f"bytes 0-0/{len(body)}")
            self.send_header("Content-Length", "1")
            self.end_headers()
            self.wfile.write(body[:1])
            return
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def descriptor(name: str, path: str) -> dict:
    return {
        "name": name,
        "licenses": [{"name": "other-pd"}],
        "resources": [
            {
                "name": name,
                "format": "parquet",
                "path": path,
                "schema": {"fields": [{"name": "code", "type": "string"}]},
            }
        ],
    }


class FakeLake:
    """A catalogue at `<root>/t.ducklake` and, over http, each Run's log at `runs/<id>.json`
    and each readable copy at its key. `publish` commits a snapshot as `ducklake_write@1`
    does, naming its tables, its Run's log and the copies it meant to serve."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        self.server.objects = {}  # type: ignore[attr-defined]
        self.server.stale = {}  # type: ignore[attr-defined]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}/"
        self.catalog = root / "t.ducklake"
        self.runs = 0
        con = self._connect()
        con.execute("CREATE SCHEMA l.meta")
        con.execute("CREATE TABLE l.meta.descriptors (table_name VARCHAR, descriptor JSON)")
        con.execute("DETACH l")

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()

    def _connect(self) -> duckdb.DuckDBPyConnection:
        con = duckdb.connect()
        con.execute("INSTALL ducklake; LOAD ducklake")
        con.execute(f"ATTACH 'ducklake:{self.catalog}' AS l (DATA_PATH '{self.root / 'data'}/')")
        return con

    def url(self, key: str) -> str:
        return self.base + key

    def store(self, table: str, d: dict) -> None:
        con = self._connect()
        con.execute("DELETE FROM l.meta.descriptors WHERE table_name = ?", [table])
        con.execute("INSERT INTO l.meta.descriptors VALUES (?, ?)", [table, json.dumps(d)])
        con.execute("DETACH l")

    def serve(self, key: str, body: bytes | None) -> None:
        objects = self.server.objects  # type: ignore[attr-defined]
        if body is None:
            objects.pop("/" + key, None)
        else:
            objects["/" + key] = body

    def stale_at_edge(self, key: str, body: bytes) -> None:
        """The edge serves `body` at `key`'s plain address until a query string bypasses it."""
        self.server.stale["/" + key] = body  # type: ignore[attr-defined]

    def publish(
        self,
        tables: dict[str, tuple[str, bytes]],
        *,
        report: str | None = "uploaded",
        log: str = "served",
        copies: bool = True,
        legacy: bool = False,
        live: bool = True,
    ) -> str:
        """Commit a snapshot writing `tables` (table to (copy key, bytes)), and serve them.

        `report`: "uploaded", "unchanged" or None (the publish failed after its snapshot
        landed and left no report, and its upload did land). `log`: "served" or
        "missing". `legacy` names the log `run_record`, as arc did before the rename.
        `live=False` is a local publish, naming no log. Returns the Run's log key.
        """
        self.runs += 1
        key = f"runs/run-{self.runs}.json"
        name = "run_record" if legacy else "run_log"
        info: dict = {"tables": [{"table": t} for t in tables]}
        if live:
            info[name] = self.url(key)
        if copies:
            info["copies"] = [
                {"url": self.url(k), "bytes": len(b), "sha256": hashlib.sha256(b).hexdigest()}
                for k, b in tables.values()
            ]
        con = self._connect()
        con.execute("BEGIN")
        con.execute(f"CREATE TABLE l.t{self.runs} (a INTEGER)")
        con.execute("CALL l.set_commit_message('arc', 'publish', extra_info => ?)", [json.dumps(info)])
        con.execute("COMMIT")
        con.execute("DETACH l")
        if not live:
            return key
        steps = [{"name": "prepare"}]
        if report is not None:
            body: dict = {name: key, "uploaded": [], "unchanged": []}
            for k, b in tables.values():
                if report == "uploaded":
                    body["uploaded"].append({"key": k, "bytes": len(b), "sha256": hashlib.sha256(b).hexdigest()})
                else:
                    body["unchanged"].append(k)
            steps.append({"name": "publish", "report": body})
        if report in ("uploaded", None):
            for k, b in tables.values():
                self.serve(k, b)
        if log == "served":
            self.serve(key, json.dumps({"run": {"run_id": f"run-{self.runs}"}, "steps": steps}).encode())
        return key


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


class Walk(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.lake = FakeLake(Path(tmp.name))
        self.addCleanup(self.lake.close)
        self.copy = "census/fips.parquet"
        self.lake.store("census.fips", descriptor("fips", self.lake.url(self.copy)))

    def found(self) -> lcat.Publication:
        lake = lcat.read_lake(str(self.lake.catalog))
        return lake.publication("census.fips", self.lake.url(self.copy))

    def snapshot_time(self, n: int) -> str:
        """The commit time of the `n`th newest snapshot naming census.fips."""
        return lcat.read_lake(str(self.lake.catalog)).writes["census.fips"][n].published

    def test_a_publish(self) -> None:
        log = self.lake.publish({"census.fips": (self.copy, b"first")})
        got = self.found()
        self.assertEqual((got.bytes, got.sha256, got.log), (5, sha(b"first"), self.lake.url(log)))
        self.assertRegex(got.created, r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")

    def test_a_table_republished_with_new_bytes(self) -> None:
        self.lake.publish({"census.fips": (self.copy, b"first")})
        log = self.lake.publish({"census.fips": (self.copy, b"second!")})
        got = self.found()
        self.assertEqual((got.bytes, got.sha256, got.log), (7, sha(b"second!"), self.lake.url(log)))
        self.assertEqual(got.created, self.snapshot_time(0))

    def test_an_unchanged_rerun_keeps_the_earlier_publication(self) -> None:
        first = self.lake.publish({"census.fips": (self.copy, b"first")})
        self.lake.publish({"census.fips": (self.copy, b"first")}, report="unchanged", copies=False)
        got = self.found()
        self.assertEqual((got.sha256, got.log), (sha(b"first"), self.lake.url(first)))
        self.assertEqual(got.created, self.snapshot_time(1))

    def test_a_local_publish_is_passed_over(self) -> None:
        first = self.lake.publish({"census.fips": (self.copy, b"first")})
        self.lake.publish({"census.fips": (self.copy, b"local")}, live=False)
        self.assertEqual(self.found().log, self.lake.url(first))

    def test_the_log_named_run_record_before_the_rename(self) -> None:
        log = self.lake.publish({"census.fips": (self.copy, b"first")}, legacy=True)
        self.assertEqual(self.found().log, self.lake.url(log))

    def test_a_publish_that_failed_after_its_upload_is_read_from_its_copies(self) -> None:
        self.lake.publish({"census.fips": (self.copy, b"first")})
        failed = self.lake.publish({"census.fips": (self.copy, b"second!")}, report=None)
        got = self.found()
        self.assertEqual((got.bytes, got.sha256, got.log), (7, sha(b"second!"), self.lake.url(failed)))
        self.assertEqual(got.created, self.snapshot_time(0))

    def test_a_failed_publish_of_the_same_bytes_changed_nothing(self) -> None:
        first = self.lake.publish({"census.fips": (self.copy, b"first")})
        self.lake.publish({"census.fips": (self.copy, b"first")}, report=None)
        got = self.found()
        self.assertEqual(got.log, self.lake.url(first))
        self.assertEqual(got.created, self.snapshot_time(1))

    def test_a_copy_changed_since_its_publish_is_refused(self) -> None:
        self.lake.publish({"census.fips": (self.copy, b"first")})
        self.lake.serve(self.copy, b"rewritten by hand")
        with self.assertRaisesRegex(lcat.LakeError, "the copy has changed since"):
            self.found()

    def test_bypass_edge_reads_the_length_from_the_origin(self) -> None:
        self.lake.publish({"census.fips": (self.copy, b"first")})
        log = self.lake.publish({"census.fips": (self.copy, b"second!")})
        self.lake.stale_at_edge(self.copy, b"first")
        with self.assertRaisesRegex(lcat.LakeError, "the copy has changed since"):
            self.found()
        lake = lcat.read_lake(str(self.lake.catalog), bypass_edge=True)
        got = lake.publication("census.fips", self.lake.url(self.copy))
        self.assertEqual((got.bytes, got.log), (7, self.lake.url(log)))

    def test_a_missing_log_is_named(self) -> None:
        self.lake.publish({"census.fips": (self.copy, b"first")}, log="missing", copies=False)
        with self.assertRaisesRegex(lcat.LakeError, "run-1.json was not found"):
            self.found()

    def test_a_table_no_snapshot_names_is_refused(self) -> None:
        with self.assertRaisesRegex(lcat.LakeError, "no catalogue snapshot publishes this table"):
            self.found()

    def test_a_missing_copy_is_refused(self) -> None:
        self.lake.publish({"census.fips": (self.copy, b"first")})
        self.lake.serve(self.copy, None)
        with self.assertRaisesRegex(lcat.LakeError, "was not found"):
            self.found()

    def test_full_descriptor(self) -> None:
        self.lake.publish({"census.fips": (self.copy, b"first")})
        lake = lcat.read_lake(f"ducklake:{self.lake.catalog}")
        d, found = lake.full_descriptor("census.fips")
        self.assertEqual(d["created"], found.created)
        self.assertEqual(d["resources"][0]["bytes"], 5)
        self.assertEqual(d["resources"][0]["hash"], f"sha256:{sha(b'first')}")
        self.assertNotIn("created", lake.stored["census.fips"], "the stored copy is left as it is")

    def test_an_unreadable_catalogue_is_refused(self) -> None:
        with self.assertRaisesRegex(lcat.LakeError, "/nonexistent/x.ducklake"):
            lcat.read_lake("ducklake:/nonexistent/x.ducklake")


class CommitInfo(unittest.TestCase):
    def test_what_a_snapshot_names(self) -> None:
        tables, log, copies = lcat.commit_names(
            json.dumps(
                {
                    "tables": [{"table": "census.fips"}, {"table": "bare"}],
                    "run_log": "https://x/runs/a.json",
                    "copies": [
                        {"url": "https://x/a.parquet", "bytes": 3, "sha256": "ab" * 32},
                        {"url": "https://x/b.parquet", "bytes": 3, "sha256": "AB" * 32},
                    ],
                }
            )
        )
        self.assertEqual(tables, ["census.fips", "main.bare"])
        self.assertEqual(log, "https://x/runs/a.json")
        self.assertEqual([c.url for c in copies], ["https://x/a.parquet"], "a malformed sha256 is no copy")

    def test_commit_info_that_is_not_arcs_names_nothing(self) -> None:
        for extra in (None, "", "not json", "[1]"):
            self.assertEqual(lcat.commit_names(extra), ([], None, ()))

    def test_iso_second_drops_the_fraction(self) -> None:
        self.assertEqual(lcat.iso_second(1_700_000_000_999_999), "2023-11-14T22:13:20Z")


if __name__ == "__main__":
    unittest.main()
