#!/usr/bin/env python3
"""Self-test for check_edge.py against a local server playing both edge and origin.

A request with a query string is answered as the origin; one without is answered as
the edge, which may hold an older ETag for a set number of requests before it catches
up. Each case runs the script as a subprocess and asserts its exit status and message.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

import duckdb

CHECKER = Path(__file__).with_name("check_edge.py")

EXIT_OK = 0
EXIT_BEHIND = 1
EXIT_ERROR = 2

RANGE_RE = re.compile(r"^bytes=(\d+)-(\d*)$")


class Lake:
    """What each path serves: body bytes, the origin's ETag and cache-control, and a stale edge."""

    def __init__(self) -> None:
        self.objects: dict[str, dict] = {}
        self.requests: list[str] = []
        self.lock = threading.Lock()

    def put(
        self,
        path: str,
        etag: str,
        *,
        body: bytes = b"PAR1",
        stale: str | None = None,
        stale_for: int = 0,
        cache_control: str | None = "public, max-age=60",
    ) -> None:
        self.objects[path] = {
            "body": body,
            "etag": etag,
            "stale": stale,
            "stale_for": stale_for,
            "cache_control": cache_control,
        }


def build_catalogue(root: Path, entries: dict[str, str]) -> bytes:
    """Build a DuckLake catalogue whose `meta.descriptors` holds one row per entry."""
    catalog = root / "open.ducklake"
    con = duckdb.connect()
    try:
        con.execute("INSTALL ducklake; LOAD ducklake")
        con.execute(f"ATTACH 'ducklake:{catalog}' AS l (DATA_PATH '{root / 'data'}/')")
        con.execute("CREATE SCHEMA l.meta")
        con.execute("CREATE TABLE l.meta.descriptors (table_name VARCHAR, descriptor JSON)")
        for table_name, resource_url in entries.items():
            descriptor = {
                "name": table_name.split(".")[-1],
                "resources": [{"name": table_name.split(".")[-1], "format": "parquet", "path": resource_url}],
            }
            con.execute(
                "INSERT INTO l.meta.descriptors VALUES (?, ?)",
                [table_name, json.dumps(descriptor)],
            )
        con.execute("DETACH l")
    finally:
        con.close()
    return catalog.read_bytes()


def make_handler(lake: Lake):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: object) -> None:  # noqa: A002 - base signature
            pass

        def _serve(self, *, send_body: bool) -> None:
            parts = urlsplit(self.path)
            with lake.lock:
                lake.requests.append(parts.path)
            obj = lake.objects.get(parts.path)
            if obj is None:
                self.send_error(404)
                return
            as_origin = bool(parts.query)
            with lake.lock:
                if send_body and not as_origin and obj["stale_for"] > 0:
                    obj["stale_for"] -= 1
                    etag, status = obj["stale"], "HIT"
                else:
                    etag, status = obj["etag"], "DYNAMIC" if as_origin else "REVALIDATED"
            body: bytes = obj["body"]
            range_header = self.headers.get("Range")
            if range_header:
                match = RANGE_RE.match(range_header.strip())
                if not match:
                    self.send_error(416)
                    return
                start = int(match.group(1))
                end = int(match.group(2)) if match.group(2) else len(body) - 1
                end = min(end, len(body) - 1)
                if start > end or start >= len(body):
                    self.send_error(416)
                    return
                chunk = body[start : end + 1]
                self.send_response(206)
                self.send_header("Content-Range", f"bytes {start}-{end}/{len(body)}")
            else:
                chunk = body
                self.send_response(200)
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("ETag", etag)
            self.send_header("cf-cache-status", status)
            self.send_header("Age", "0")
            if obj["cache_control"]:
                self.send_header("Cache-Control", obj["cache_control"])
            self.send_header("Content-Length", str(len(chunk)))
            self.end_headers()
            if send_body:
                self.wfile.write(chunk)

        def do_HEAD(self) -> None:  # noqa: N802 - http.server naming
            self._serve(send_body=False)

        def do_GET(self) -> None:  # noqa: N802 - http.server naming
            self._serve(send_body=True)

    return Handler


class CheckEdgeSelfTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="check-edge-")
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.lake = Lake()
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.lake))
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}/"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

        self.catalog_bytes = build_catalogue(
            self.root,
            {
                "fda.ndc": f"{self.base}fda/ndc.parquet",
                "usitc.hts": f"{self.base}usitc/hts.parquet",
                "edgar.company_tickers": f"{self.base}edgar/3dc65776711ebb9a.parquet",
            },
        )
        self.lake.put("/catalog/open.ducklake", '"c"', body=self.catalog_bytes)
        self.lake.put(
            "/edgar/3dc65776711ebb9a.parquet",
            '"e"',
            cache_control="public, max-age=31536000, immutable",
        )
        self.lake.put("/fda/ndc.parquet", '"new"')
        self.lake.put("/usitc/hts.parquet", '"h"')

    def run_check(self, *args: str, within: str = "2", env: dict[str, str] | None = None) -> subprocess.CompletedProcess:
        return subprocess.run(
            [
                sys.executable,
                str(CHECKER),
                "--lake",
                self.base,
                "--within",
                within,
                "--interval",
                "0.05",
                "--timeout",
                "5",
                *args,
            ],
            capture_output=True,
            text=True,
            timeout=60,
            env=env,
        )

    def test_every_stable_address_matches(self) -> None:
        r = self.run_check()
        self.assertEqual(r.returncode, EXIT_OK, r.stdout + r.stderr)
        for path in (
            "catalog/open.ducklake",
            "fda/ndc.parquet",
            "usitc/hts.parquet",
            "edgar/3dc65776711ebb9a.parquet",
        ):
            self.assertIn(f"ok   {self.base}{path}: edge matches origin", r.stdout)
        expected = {
            "/catalog/open.ducklake",
            "/fda/ndc.parquet",
            "/usitc/hts.parquet",
            "/edgar/3dc65776711ebb9a.parquet",
        }
        requested = set(self.lake.requests) - {"/catalog/open.ducklake.wal"}
        self.assertEqual(requested, expected)

    def test_a_missing_catalogue_in_no_arg_mode_is_an_error(self) -> None:
        del self.lake.objects["/catalog/open.ducklake"]
        r = self.run_check()
        self.assertEqual(r.returncode, EXIT_ERROR, r.stdout + r.stderr)
        self.assertIn("cannot read catalogue", r.stderr)

    def test_edge_catching_up_within_the_window_passes(self) -> None:
        self.lake.put("/fda/ndc.parquet", '"new"', stale='"old"', stale_for=3)
        r = self.run_check("fda/ndc")
        self.assertEqual(r.returncode, EXIT_OK, r.stdout + r.stderr)
        self.assertIn("edge matches origin", r.stdout)
        self.assertIn('etag "new"', r.stdout)

    def test_edge_behind_past_the_window_fails_and_names_both_etags(self) -> None:
        self.lake.put("/fda/ndc.parquet", '"new"', stale='"old"', stale_for=10_000)
        r = self.run_check("fda/ndc", within="0.5")
        self.assertEqual(r.returncode, EXIT_BEHIND, r.stdout + r.stderr)
        self.assertIn("edge still differs from origin", r.stdout)
        self.assertIn('etag "old"', r.stdout)
        self.assertIn('origin etag "new"', r.stdout)
        self.assertIn("cf-cache-status HIT", r.stdout)

    def test_origin_without_a_short_max_age_fails(self) -> None:
        self.lake.put("/usitc/hts.parquet", '"h"', cache_control=None)
        self.lake.put("/fda/ndc.parquet", '"new"', cache_control="public, max-age=14400")
        r = self.run_check("usitc/hts", "fda/ndc")
        self.assertEqual(r.returncode, EXIT_BEHIND, r.stdout + r.stderr)
        self.assertIn("hts.parquet: the origin sends cache-control (none)", r.stdout)
        self.assertIn("ndc.parquet: the origin sends cache-control public, max-age=14400", r.stdout)

    def test_immutable_at_a_stable_address_fails(self) -> None:
        self.lake.put("/fda/ndc.parquet", '"new"', cache_control="public, max-age=31536000, immutable")
        r = self.run_check("fda/ndc")
        self.assertEqual(r.returncode, EXIT_BEHIND, r.stdout + r.stderr)
        self.assertIn("ndc.parquet: the origin sends cache-control public, max-age=31536000, immutable", r.stdout)

    def test_named_addresses_also_check_the_catalogue(self) -> None:
        r = self.run_check("fda/ndc")
        self.assertEqual(r.returncode, EXIT_OK, r.stdout + r.stderr)
        for path in ("catalog/open.ducklake", "fda/ndc.parquet"):
            self.assertIn(f"ok   {self.base}{path}: edge matches origin", r.stdout)
        self.assertNotIn("usitc/hts.parquet", r.stdout)
        self.assertEqual(set(self.lake.requests), {"/catalog/open.ducklake", "/fda/ndc.parquet"})

    def test_named_addresses_need_no_duckdb(self) -> None:
        blocker = self.root / "block-duckdb"
        blocker.mkdir()
        (blocker / "duckdb.py").write_text("raise ImportError('no duckdb here')\n", encoding="utf-8")
        env = dict(os.environ)
        env["PYTHONPATH"] = str(blocker) + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
        r = self.run_check("fda/ndc", env=env)
        self.assertEqual(r.returncode, EXIT_OK, r.stdout + r.stderr)
        self.assertIn(f"ok   {self.base}fda/ndc.parquet: edge matches origin", r.stdout)

        r_all = self.run_check(env=env)
        self.assertEqual(r_all.returncode, EXIT_ERROR, r_all.stdout + r_all.stderr)
        self.assertIn("requires the `duckdb` Python package", r_all.stderr)

    def test_a_stale_catalogue_fails_a_run_with_named_addresses(self) -> None:
        self.lake.put(
            "/catalog/open.ducklake",
            '"c2"',
            body=self.catalog_bytes,
            stale='"c1"',
            stale_for=10_000,
        )
        r = self.run_check("fda/ndc", within="0.5")
        self.assertEqual(r.returncode, EXIT_BEHIND, r.stdout + r.stderr)
        self.assertIn(f"FAIL {self.base}catalog/open.ducklake: edge still differs", r.stdout)

    def test_a_content_addressed_object_needs_no_max_age(self) -> None:
        self.lake.put("/edgar/3dc65776711ebb9a.parquet", '"e"', cache_control=None)
        r = self.run_check(f"{self.base}edgar/3dc65776711ebb9a.parquet")
        self.assertEqual(r.returncode, EXIT_OK, r.stdout + r.stderr)
        self.assertIn(f"ok   {self.base}edgar/3dc65776711ebb9a.parquet", r.stdout)

    def test_a_url_is_checked_without_the_catalogue(self) -> None:
        r = self.run_check(f"{self.base}fda/ndc.parquet")
        self.assertEqual(r.returncode, EXIT_OK, r.stdout + r.stderr)
        self.assertNotIn("catalog/open.ducklake", r.stdout)
        self.assertEqual(set(self.lake.requests), {"/fda/ndc.parquet"})

    def test_a_malformed_address_is_an_error(self) -> None:
        r = self.run_check("not-an-address")
        self.assertEqual(r.returncode, EXIT_ERROR, r.stdout + r.stderr)
        self.assertIn("not-an-address: expected `<namespace>/<name>`", r.stderr)

    def test_a_missing_address_is_an_error(self) -> None:
        r = self.run_check("nope/missing")
        self.assertEqual(r.returncode, EXIT_ERROR, r.stdout + r.stderr)
        self.assertIn("404", r.stderr)

    def test_a_failed_request_is_an_error(self) -> None:
        r = self.run_check(f"{self.base}gone.parquet")
        self.assertEqual(r.returncode, EXIT_ERROR, r.stdout + r.stderr)
        self.assertIn("ERROR", r.stderr)

    def test_reference_index_flag_checks_index_handover_and_cache_control(self) -> None:
        self.lake.put("/catalog/reference-index.json.gz", '"ri1"', body=b"\x1f\x8btest")
        r = self.run_check("--reference-index", "fda/ndc")
        self.assertEqual(r.returncode, EXIT_OK, r.stdout + r.stderr)
        self.assertIn(f"ok   {self.base}catalog/reference-index.json.gz: edge matches origin", r.stdout)
        self.assertEqual(
            set(self.lake.requests),
            {"/catalog/open.ducklake", "/catalog/reference-index.json.gz", "/fda/ndc.parquet"},
        )

        self.lake.put("/catalog/reference-index.json.gz", '"ri2"', body=b"\x1f\x8btest", cache_control=None)
        r_bad = self.run_check("--reference-index", "fda/ndc")
        self.assertEqual(r_bad.returncode, EXIT_BEHIND, r_bad.stdout + r_bad.stderr)
        self.assertIn("reference-index.json.gz: the origin sends cache-control (none)", r_bad.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
