#!/usr/bin/env python3
"""Self-test for check_edge.py against a local server playing both edge and origin.

A request with a query string is answered as the origin; one without is answered as
the edge, which may hold an older ETag for a set number of requests before it catches
up. Each case runs the script as a subprocess and asserts its exit status and message.
"""

from __future__ import annotations

import json
import subprocess
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

CHECKER = Path(__file__).with_name("check_edge.py")

EXIT_OK = 0
EXIT_BEHIND = 1
EXIT_ERROR = 2


class Lake:
    """What each path serves: the origin's ETag and cache-control, and a stale edge."""

    def __init__(self) -> None:
        self.objects: dict[str, dict] = {}
        self.lock = threading.Lock()

    def put(self, path: str, etag: str, *, stale: str | None = None, stale_for: int = 0,
            cache_control: str | None = "public, max-age=60") -> None:
        self.objects[path] = {"etag": etag, "stale": stale, "stale_for": stale_for,
                              "cache_control": cache_control}


def make_handler(lake: Lake, base: list[str]):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: object) -> None:  # noqa: A002 - base signature
            pass

        def do_GET(self) -> None:  # noqa: N802 - http.server naming
            parts = urlsplit(self.path)
            if parts.path == "/manifest.json":
                body = json.dumps({
                    "catalog": {"url": "catalog/open-0c3c09e199919d7b.ducklake"},
                    "datasets": {
                        "fda/ndc": {"url": f"{base[0]}fda/ndc.parquet"},
                        "usitc/hts": {"url": f"{base[0]}usitc/hts.parquet"},
                        "edgar/company_tickers": {"url": f"{base[0]}edgar/3dc65776711ebb9a.parquet"},
                    },
                }).encode()
                obj = lake.objects.get("/manifest.json", {"etag": '"m"', "cache_control": "public, max-age=60"})
                self.send_response(200)
                self.send_header("ETag", obj["etag"])
                if obj["cache_control"]:
                    self.send_header("Cache-Control", obj["cache_control"])
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            obj = lake.objects.get(parts.path)
            if obj is None:
                self.send_error(404)
                return
            as_origin = bool(parts.query)
            with lake.lock:
                if not as_origin and obj["stale_for"] > 0:
                    obj["stale_for"] -= 1
                    etag, status = obj["stale"], "HIT"
                else:
                    etag, status = obj["etag"], "DYNAMIC" if as_origin else "REVALIDATED"
            body = b"PAR1"
            self.send_response(206)
            self.send_header("ETag", etag)
            self.send_header("cf-cache-status", status)
            self.send_header("Age", "0")
            if obj["cache_control"]:
                self.send_header("Cache-Control", obj["cache_control"])
            self.send_header("Content-Range", f"bytes 0-3/4")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    return Handler


class CheckEdgeSelfTest(unittest.TestCase):
    def setUp(self) -> None:
        self.lake = Lake()
        base: list[str] = [""]
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.lake, base))
        base[0] = f"http://127.0.0.1:{self.server.server_address[1]}/"
        self.base = base[0]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.lake.put("/catalog/open.ducklake", '"c"')
        self.lake.put("/catalog/open-0c3c09e199919d7b.ducklake", '"cc"', cache_control="public, max-age=31536000, immutable")
        self.lake.put("/edgar/3dc65776711ebb9a.parquet", '"e"', cache_control="public, max-age=31536000, immutable")
        self.lake.put("/fda/ndc.parquet", '"new"')
        self.lake.put("/usitc/hts.parquet", '"h"')

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()

    def run_check(self, *args: str, within: str = "2") -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(CHECKER), "--lake", self.base, "--within", within,
             "--interval", "0.05", "--timeout", "5", *args],
            capture_output=True, text=True, timeout=60,
        )

    def test_every_stable_address_matches(self) -> None:
        r = self.run_check()
        self.assertEqual(r.returncode, EXIT_OK, r.stdout + r.stderr)
        for path in ("manifest.json", "catalog/open.ducklake", "catalog/open-0c3c09e199919d7b.ducklake",
                     "fda/ndc.parquet", "usitc/hts.parquet", "edgar/3dc65776711ebb9a.parquet"):
            self.assertIn(f"ok   {self.base}{path}: edge matches origin", r.stdout)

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

    def test_named_addresses_also_check_the_manifest_and_catalogue(self) -> None:
        r = self.run_check("fda/ndc")
        self.assertEqual(r.returncode, EXIT_OK, r.stdout + r.stderr)
        for path in ("manifest.json", "catalog/open.ducklake", "catalog/open-0c3c09e199919d7b.ducklake", "fda/ndc.parquet"):
            self.assertIn(f"ok   {self.base}{path}: edge matches origin", r.stdout)
        self.assertNotIn("usitc/hts.parquet", r.stdout)

    def test_a_stale_catalogue_fails_a_run_with_named_addresses(self) -> None:
        self.lake.put("/catalog/open.ducklake", '"c2"', stale='"c1"', stale_for=10_000)
        r = self.run_check("fda/ndc", within="0.5")
        self.assertEqual(r.returncode, EXIT_BEHIND, r.stdout + r.stderr)
        self.assertIn(f"FAIL {self.base}catalog/open.ducklake: edge still differs", r.stdout)

    def test_a_content_addressed_object_needs_no_max_age(self) -> None:
        self.lake.put("/edgar/3dc65776711ebb9a.parquet", '"e"', cache_control=None)
        r = self.run_check("edgar/company_tickers")
        self.assertEqual(r.returncode, EXIT_OK, r.stdout + r.stderr)
        self.assertIn(f"ok   {self.base}edgar/3dc65776711ebb9a.parquet", r.stdout)

    def test_a_url_is_checked_without_the_manifest(self) -> None:
        r = self.run_check(f"{self.base}fda/ndc.parquet")
        self.assertEqual(r.returncode, EXIT_OK, r.stdout + r.stderr)
        self.assertNotIn("manifest.json", r.stdout)

    def test_an_unknown_address_is_an_error(self) -> None:
        r = self.run_check("nope/missing")
        self.assertEqual(r.returncode, EXIT_ERROR, r.stdout + r.stderr)
        self.assertIn("nope/missing: not a dataset", r.stderr)

    def test_a_failed_request_is_an_error(self) -> None:
        r = self.run_check(f"{self.base}gone.parquet")
        self.assertEqual(r.returncode, EXIT_ERROR, r.stdout + r.stderr)
        self.assertIn("ERROR", r.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)
