#!/usr/bin/env python3
"""Offline self-test for scripts/reference_index.py.

Builds scratch DuckLake catalogues, real local Parquet files, and a local loopback
HTTP + S3-compatible server (verifying AWS SigV4 signatures, headers, and idempotency)
with zero network access.
"""

from __future__ import annotations

import base64
import gzip
import hashlib
import http.server
import json
import os
import stat
import subprocess
import sys
import tempfile
import threading
import unittest
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import duckdb

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))

import reference_index as ri  # noqa: E402

SCRIPT = SCRIPTS / "reference_index.py"


def make_parquet(path: Path, sql_create: str) -> bytes:
    """Create a real Parquet file at `path` from a DuckDB query and return its bytes."""
    path.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()
    try:
        escaped = str(path).replace("'", "''")
        con.execute(f"COPY ({sql_create}) TO '{escaped}' (FORMAT PARQUET)")
    finally:
        con.close()
    return path.read_bytes()


class MockLakeAndS3:
    """Loopback server serving readable Parquet copies, Run logs, and an S3 PUT/HEAD target."""

    def __init__(self, root: Path, *, access_key: str = "AKIA_TEST", secret_key: str = "SECRET_TEST_VALUE") -> None:
        self.root = root
        self.access_key = access_key
        self.secret_key = secret_key
        self.objects: dict[str, bytes] = {}
        self.stale: dict[str, bytes] = {}
        self.s3_objects: dict[str, dict[str, Any]] = {}
        self.s3_requests: list[tuple[str, str, dict[str, str]]] = []
        self.fail_put_status: int | None = None
        self.lock = threading.Lock()

        parent = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args: object) -> None:
                pass

            def _verify_sigv4(self, method: str, body: bytes) -> bool:
                auth = self.headers.get("Authorization") or ""
                if not auth.startswith("AWS4-HMAC-SHA256 "):
                    return False
                parts: dict[str, str] = {}
                for item in auth[len("AWS4-HMAC-SHA256 ") :].split(", "):
                    if "=" in item:
                        k, v = item.split("=", 1)
                        parts[k.strip()] = v.strip()
                cred = parts.get("Credential", "")
                signed_headers = parts.get("SignedHeaders", "")
                got_sig = parts.get("Signature", "")
                if not cred.startswith(f"{parent.access_key}/"):
                    return False
                amz_date = self.headers.get("x-amz-date") or ""
                if len(amz_date) != 16:
                    return False
                ts = datetime.strptime(amz_date, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
                extra: dict[str, str] = {}
                for h in signed_headers.split(";"):
                    if h in ("host", "x-amz-content-sha256", "x-amz-date"):
                        continue
                    val = self.headers.get(h)
                    if val is None:
                        return False
                    extra[h] = val
                url = f"http://{self.headers['Host']}{self.path}"
                expected = ri.sign_s3_headers(
                    method=method,
                    url=url,
                    payload_sha256=hashlib.sha256(body).hexdigest(),
                    access_key_id=parent.access_key,
                    secret_access_key=parent.secret_key,
                    region="auto",
                    extra_headers=extra,
                    now=ts,
                )
                return expected["Authorization"] == auth and bool(got_sig)

            def do_HEAD(self) -> None:  # noqa: N802
                parsed = urlsplit(self.path)
                path = parsed.path
                if path.startswith("/s3/"):
                    s3_path = path[len("/s3") :]
                    if not self._verify_sigv4("HEAD", b""):
                        self.send_response(403)
                        self.end_headers()
                        return
                    with parent.lock:
                        parent.s3_requests.append(("HEAD", s3_path, dict(self.headers.items())))
                        obj = parent.s3_objects.get(s3_path)
                    if obj is None:
                        self.send_response(404)
                        self.end_headers()
                        return
                    self.send_response(200)
                    self.send_header("ETag", obj["etag"])
                    if obj.get("sha256"):
                        self.send_header("x-amz-meta-sha256", obj["sha256"])
                    if obj.get("cache_control"):
                        self.send_header("Cache-Control", obj["cache_control"])
                    self.send_header("Content-Length", str(len(obj["body"])))
                    self.end_headers()
                    return
                has_query = bool(parsed.query)
                with parent.lock:
                    stale = parent.stale.get(path) if not has_query else None
                    body = stale if stale is not None else parent.objects.get(path)
                if body is None:
                    self.send_response(404)
                    self.end_headers()
                    return
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Accept-Ranges", "bytes")
                self.send_header("ETag", f'"{hashlib.md5(body).hexdigest()}"')
                self.send_header("Cache-Control", ri.CACHE_CONTROL)
                self.end_headers()

            def do_PUT(self) -> None:  # noqa: N802
                path = urlsplit(self.path).path
                length = int(self.headers.get("Content-Length") or "0")
                body = self.rfile.read(length)
                if not path.startswith("/s3/"):
                    self.send_response(404)
                    self.end_headers()
                    return
                if not self._verify_sigv4("PUT", body):
                    self.send_response(403)
                    self.end_headers()
                    return
                if parent.fail_put_status is not None:
                    self.send_response(parent.fail_put_status)
                    self.end_headers()
                    return
                s3_path = path[len("/s3") :]
                etag = f'"{hashlib.md5(body).hexdigest()}"'
                with parent.lock:
                    parent.s3_requests.append(("PUT", s3_path, dict(self.headers.items())))
                    parent.s3_objects[s3_path] = {
                        "body": body,
                        "etag": etag,
                        "sha256": self.headers.get("x-amz-meta-sha256"),
                        "content_type": self.headers.get("Content-Type"),
                        "cache_control": self.headers.get("Cache-Control"),
                    }
                    # Also expose under the public path (strip `/<bucket>`) so GET verify can read it.
                    parts = s3_path.lstrip("/").split("/", 1)
                    if len(parts) == 2:
                        parent.objects["/" + parts[1]] = body
                self.send_response(200)
                self.send_header("ETag", etag)
                self.send_header("Content-Length", "0")
                self.end_headers()

            def do_GET(self) -> None:  # noqa: N802
                parsed = urlsplit(self.path)
                path = parsed.path
                has_query = bool(parsed.query)
                with parent.lock:
                    stale = parent.stale.get(path) if not has_query else None
                    body = stale if stale is not None else parent.objects.get(path)
                if body is None:
                    self.send_response(404)
                    self.end_headers()
                    return
                range_hdr = self.headers.get("Range")
                if range_hdr and range_hdr.startswith("bytes="):
                    spec = range_hdr[len("bytes=") :]
                    start_s, end_s = spec.split("-", 1)
                    start = int(start_s)
                    end = min(int(end_s) if end_s else len(body) - 1, len(body) - 1)
                    if start > end or start >= len(body):
                        self.send_response(416)
                        self.send_header("Content-Range", f"bytes */{len(body)}")
                        self.end_headers()
                        return
                    chunk = body[start : end + 1]
                    self.send_response(206)
                    self.send_header("Content-Range", f"bytes {start}-{end}/{len(body)}")
                    self.send_header("Content-Length", str(len(chunk)))
                    self.send_header("Accept-Ranges", "bytes")
                    self.send_header("ETag", f'"{hashlib.md5(body).hexdigest()}"')
                    self.send_header("Cache-Control", ri.CACHE_CONTROL)
                    self.end_headers()
                    self.wfile.write(chunk)
                    return
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Accept-Ranges", "bytes")
                self.send_header("ETag", f'"{hashlib.md5(body).hexdigest()}"')
                self.send_header("Cache-Control", ri.CACHE_CONTROL)
                self.end_headers()
                self.wfile.write(body)

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}/"
        self.s3_endpoint = f"http://127.0.0.1:{self.server.server_address[1]}/s3"
        self.catalog = root / "open.ducklake"
        self.runs = 0
        con = self._connect()
        con.execute("CREATE SCHEMA l.meta")
        con.execute("CREATE TABLE l.meta.descriptors (table_name VARCHAR, descriptor JSON)")
        con.execute(
            """
            CREATE TABLE l.meta.fields (
                table_name VARCHAR,
                column_name VARCHAR,
                ordinal INTEGER,
                type VARCHAR,
                finetype_label VARCHAR,
                description VARCHAR,
                constraints JSON,
                is_key BOOLEAN
            )
            """
        )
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
        return self.base + key.lstrip("/")

    def add_table(
        self,
        table_name: str,
        copy_key: str,
        parquet_bytes: bytes,
        fields: list[dict[str, Any]],
        *,
        title: str | None = None,
        licence_name: str = "other-pd",
        licence_title: str = "Public Domain",
        attribution: str = "",
    ) -> None:
        desc = {
            "name": table_name.split(".")[-1],
            "title": title or table_name,
            "description": f"Test table {table_name}",
            "licenses": [
                {
                    "name": licence_name,
                    "title": licence_title,
                    **({"x-attribution": attribution} if attribution else {}),
                }
            ],
            "resources": [
                {
                    "name": table_name.split(".")[-1],
                    "format": "parquet",
                    "path": self.url(copy_key),
                }
            ],
        }
        self.runs += 1
        run_key = f"runs/run-{self.runs}.json"
        sha = hashlib.sha256(parquet_bytes).hexdigest()
        info = {
            "tables": [{"table": table_name}],
            "run_log": self.url(run_key),
            "copies": [{"url": self.url(copy_key), "bytes": len(parquet_bytes), "sha256": sha}],
        }
        con = self._connect()
        con.execute("BEGIN")
        con.execute("DELETE FROM l.meta.descriptors WHERE table_name = ?", [table_name])
        con.execute("INSERT INTO l.meta.descriptors VALUES (?, ?)", [table_name, json.dumps(desc)])
        con.execute("DELETE FROM l.meta.fields WHERE table_name = ?", [table_name])
        for ordinal, f in enumerate(fields):
            con.execute(
                "INSERT INTO l.meta.fields VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                [
                    table_name,
                    f["name"],
                    ordinal,
                    f.get("type", "string"),
                    f.get("finetype_label"),
                    f.get("description", ""),
                    json.dumps(f["constraints"]) if f.get("constraints") else None,
                    bool(f.get("is_key", False)),
                ],
            )
        con.execute("CALL l.set_commit_message('arc', 'publish', extra_info => ?)", [json.dumps(info)])
        con.execute("COMMIT")
        con.execute("DETACH l")

        with self.lock:
            self.objects["/" + copy_key] = parquet_bytes
            log_doc = {
                "run": {"run_id": f"run-{self.runs}"},
                "steps": [
                    {
                        "name": "publish",
                        "report": {
                            "run_log": run_key,
                            "uploaded": [{"key": copy_key, "bytes": len(parquet_bytes), "sha256": sha}],
                            "unchanged": [],
                        },
                    }
                ],
            }
            self.objects["/" + run_key] = json.dumps(log_doc).encode("utf-8")

    def serve_catalog(self) -> str:
        """Expose the DuckLake catalogue file itself over HTTP at `/catalog/open.ducklake`."""
        with self.lock:
            self.objects["/catalog/open.ducklake"] = self.catalog.read_bytes()
        return self.url("catalog/open.ducklake")


def populate_standard_lake(lake: MockLakeAndS3, root: Path) -> None:
    """Populate a representative lake covering ExactBloom, PrefixBloom, shared filters, multi-key, and excluded tables."""
    # 1. Natural Earth countries_110m (bundled, multi-key iso_a3 + iso_a2, geometry)
    lake.add_table(
        "naturalearth.countries_110m",
        "naturalearth/countries_110m.parquet",
        make_parquet(
            root / "p/ne110.parquet",
            "SELECT * FROM (VALUES "
            "('AUS', 'AU', 'Australia', '{\"type\":\"Polygon\"}'), "
            "('GBR', 'GB', 'United Kingdom', '{\"type\":\"Polygon\"}'), "
            "('KOS', '-99', 'Kosovo', '{\"type\":\"Polygon\"}')"
            ") AS t(iso_a3, iso_a2, name, geom)",
        ),
        [
            {"name": "iso_a3", "type": "string", "finetype_label": "geography.location.country_code", "constraints": {"pattern": "^[A-Z]{3}$"}, "is_key": True},
            {"name": "iso_a2", "type": "string", "finetype_label": "geography.location.country_code"},
            {"name": "name", "type": "string"},
            {"name": "geom", "type": "geojson"},
        ],
    )
    # 2. Natural Earth land_50m (must be excluded)
    lake.add_table(
        "naturalearth.land_50m",
        "naturalearth/land_50m.parquet",
        make_parquet(root / "p/land.parquet", "SELECT 1 AS land_id, '{}' AS geom"),
        [{"name": "land_id", "type": "integer", "is_key": True}, {"name": "geom", "type": "geojson"}],
    )
    # 3. ONS postcodes_gb (PrefixBloom: gb_sector, spaced and unspaced inputs)
    lake.add_table(
        "ons.postcodes_gb",
        "ons/postcodes_gb.parquet",
        make_parquet(
            root / "p/gb.parquet",
            "SELECT * FROM (VALUES ('SW1A 1AA', 'London'), ('M11AE', 'Manchester')) AS t(postcode, town)",
        ),
        [
            {"name": "postcode", "type": "string", "finetype_label": "geography.address.postal_code", "constraints": {"pattern": "^([A-Z]{1,2}[0-9][0-9A-Z]?|GIR|NPT) [0-9][A-Z]{2}$"}, "is_key": True},
            {"name": "town", "type": "string"},
        ],
        licence_name="OGL-UK-3.0",
        attribution="Contains OS data",
    )
    # 4. GLEIF LEI (PrefixBloom: lei_lou_mod97)
    lake.add_table(
        "gleif.lei",
        "gleif/lei.parquet",
        make_parquet(
            root / "p/lei.parquet",
            "SELECT * FROM (VALUES ('5493001KJTIIGC8Y1R12', 'Example Ltd'), ('529900T8BM49AURSDO55', 'Other GmbH')) AS t(lei, legal_name)",
        ),
        [
            {"name": "lei", "type": "string", "finetype_label": "finance.securities.lei", "is_key": True},
            {"name": "legal_name", "type": "string"},
        ],
    )
    # 5. FDA NDC (PrefixBloom: ndc_labeler, both unhyphenated 5/9/11 digits and hyphenated)
    lake.add_table(
        "fda.ndc",
        "fda/ndc.parquet",
        make_parquet(
            root / "p/ndc.parquet",
            "SELECT * FROM (VALUES ('0002143301', 'Drug A'), ('1234-5678-90', 'Drug B')) AS t(code, description)",
        ),
        [
            {"name": "code", "type": "string", "finetype_label": "identity.medical.ndc", "is_key": True},
            {"name": "description", "type": "string"},
        ],
    )
    # 6. Shared US ZCTA filter: census.acs_zcta sorts earlier and has fewer rows than census.zcta_2020!
    lake.add_table(
        "census.acs_zcta",
        "census/acs_zcta.parquet",
        make_parquet(
            root / "p/acs.parquet",
            "SELECT * FROM (VALUES ('02139', 35000)) AS t(zcta, pop)",
        ),
        [
            {"name": "zcta", "type": "string", "finetype_label": "geography.address.postal_code", "constraints": {"pattern": "^[0-9]{5}$"}, "is_key": True},
            {"name": "pop", "type": "integer"},
        ],
    )
    lake.add_table(
        "census.zcta_2020",
        "census/zcta_2020.parquet",
        make_parquet(
            root / "p/zcta.parquet",
            "SELECT * FROM (VALUES ('02139', 'MA'), ('99950', 'AK')) AS t(zcta, state)",
        ),
        [
            {"name": "zcta", "type": "string", "finetype_label": "geography.address.postal_code", "constraints": {"pattern": "^[0-9]{5}$"}, "is_key": True},
            {"name": "state", "type": "string"},
        ],
    )


class ReferenceIndexSelfTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="ref-index-")
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.lake = MockLakeAndS3(self.root)
        self.addCleanup(self.lake.close)

    def _run_cli(
        self,
        *args: str,
        env_extra: dict[str, str] | None = None,
        cwd: Path | None = None,
    ) -> subprocess.CompletedProcess:
        env = dict(os.environ)
        for k in ("R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY", "R2_ACCOUNT_ID"):
            env.pop(k, None)
        if env_extra:
            env.update(env_extra)
        return subprocess.run(
            [sys.executable, str(SCRIPT), *args],
            capture_output=True,
            text=True,
            env=env,
            cwd=str(cwd) if cwd is not None else None,
            timeout=60,
            check=False,
        )

    def test_bloom_bit_layout_deterministic_and_membership(self) -> None:
        bloom = ri.build_bloom(["AUS", "GBR", "USA"])
        self.assertEqual(bloom["num_bits"], 256)
        self.assertEqual(bloom["num_hashes"], 7)
        self.assertTrue(ri.bloom_contains(bloom, "AUS"))
        self.assertTrue(ri.bloom_contains(bloom, "GBR"))
        self.assertTrue(ri.bloom_contains(bloom, "USA"))
        self.assertFalse(ri.bloom_contains(bloom, "ZZZ"))
        # Order independence: identical bits regardless of input order.
        self.assertEqual(bloom, ri.build_bloom(["USA", "AUS", "GBR", "AUS"]))

        # Verify exact bit indices match SHA-256 double hashing ((h1 + i*h2) % num_bits, LSB-first).
        raw = base64.b64decode(bloom["bits_b64"])
        digest = hashlib.sha256(b"AUS").digest()
        h1 = int.from_bytes(digest[0:8], "little")
        h2 = int.from_bytes(digest[8:16], "little") | 1
        for i in range(7):
            bit = (h1 + i * h2) % 256
            self.assertTrue(raw[bit >> 3] & (1 << (bit & 7)))

        # Non-power-of-two golden vector (30 keys -> 304 bits, 2^64 % 304 != 0) pinning
        # non-wrapping u128 arithmetic matching Brightfield's Rust BloomFilter::from_keys.
        keys_30 = [f"KEY_{i:02d}" for i in range(30)]
        bloom_30 = ri.build_bloom(keys_30)
        self.assertEqual(bloom_30["num_bits"], 304)
        self.assertEqual(
            bloom_30["bits_b64"],
            "KxHSb2TGK/ME6zWUPbTiQKG2Vf+PUBjX/0hCXIzhzDrI/XrHLi4=",
        )
        for k in keys_30:
            self.assertTrue(ri.bloom_contains(bloom_30, k))

    def test_sigv4_matches_official_aws_s3_put_object_vector(self) -> None:
        # Official AWS S3 Signature Version 4 documentation test vector ("Example: PUT Object").
        body = b"Welcome to Amazon S3."
        payload_sha = hashlib.sha256(body).hexdigest()
        self.assertEqual(
            payload_sha,
            "44ce7dd67c959e0d3524ffac1771dfbba87d2b6b4b4e99e42034a8b803f8b072",
        )
        headers = ri.sign_s3_headers(
            method="PUT",
            url="https://examplebucket.s3.amazonaws.com/test$file.text",
            payload_sha256=payload_sha,
            access_key_id="AKIAIOSFODNN7EXAMPLE",
            secret_access_key="wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY",
            region="us-east-1",
            extra_headers={
                "Date": "Fri, 24 May 2013 00:00:00 GMT",
                "x-amz-storage-class": "REDUCED_REDUNDANCY",
            },
            now=datetime(2013, 5, 24, 0, 0, 0, tzinfo=timezone.utc),
        )
        self.assertEqual(
            headers["Authorization"],
            "AWS4-HMAC-SHA256 "
            "Credential=AKIAIOSFODNN7EXAMPLE/20130524/us-east-1/s3/aws4_request, "
            "SignedHeaders=date;host;x-amz-content-sha256;x-amz-date;x-amz-storage-class, "
            "Signature=98ad721746da40c64f1a55b78f14c238d841ea1380cd77a1b5971af0ece108bd",
        )

    def test_fails_closed_on_missing_meta_fields_missing_resource_and_empty_datasets(self) -> None:
        # Empty datasets list is rejected by validate_index.
        with self.assertRaisesRegex(ri.ValidationError, "at least one dataset"):
            ri.validate_index(
                {
                    "version": 1,
                    "generated_at": "2026-12-26T00:00:00Z",
                    "catalog_url": "https://openlake.meridian.online/catalog/open.ducklake",
                    "filters": {},
                    "datasets": [],
                }
            )

        # Missing meta.fields rows for a non-excluded table fails closed.
        self.lake.add_table(
            "census.fips",
            "census/fips.parquet",
            make_parquet(self.root / "p/fips_nofields.parquet", "SELECT '06001' AS code"),
            [],
        )
        with self.assertRaisesRegex(ri.IndexError_, "census.fips: catalogue meta.fields has no rows"):
            ri.build_index(str(self.lake.catalog), verbose=False)

        # Fields present but none marked is_key = true fails closed.
        self.lake.add_table(
            "census.fips",
            "census/fips.parquet",
            make_parquet(self.root / "p/fips_nokey.parquet", "SELECT '06001' AS code"),
            [{"name": "code", "type": "string", "is_key": False}],
        )
        with self.assertRaisesRegex(ri.IndexError_, "census.fips: catalogue meta.fields marks no column"):
            ri.build_index(str(self.lake.catalog), verbose=False)

        # Missing resources[0].path fails closed.
        con = self.lake._connect()
        con.execute(
            "UPDATE l.meta.descriptors SET descriptor = ? WHERE table_name = 'census.fips'",
            [json.dumps({"name": "fips", "resources": []})],
        )
        con.execute("DETACH l")
        with self.assertRaisesRegex(ri.IndexError_, "census.fips: stored descriptor declares no resources"):
            ri.build_index(str(self.lake.catalog), verbose=False)

    def test_build_schema_ordering_multikey_prefix_shared_and_byte_determinism(self) -> None:
        populate_standard_lake(self.lake, self.root)
        out1 = self.root / "idx1.json.gz"
        out2 = self.root / "idx2.json.gz"

        r1 = self._run_cli("build", "--catalog", f"ducklake:{self.lake.catalog}", "--out", str(out1), "--quiet")
        r2 = self._run_cli("build", "--catalog", f"ducklake:{self.lake.catalog}", "--out", str(out2), "--quiet")
        self.assertEqual(r1.returncode, 0, r1.stderr)
        self.assertEqual(r2.returncode, 0, r2.stderr)
        # Byte-identical gzip output across repeated runs!
        self.assertEqual(out1.read_bytes(), out2.read_bytes())

        doc = ri.decode_index_gz(out1.read_bytes())
        self.assertEqual(doc["version"], 1)
        ids = [d["id"] for d in doc["datasets"]]
        self.assertEqual(
            ids,
            [
                "census/acs_zcta",
                "census/zcta_2020",
                "fda/ndc",
                "gleif/lei",
                "naturalearth/countries_110m",
                "ons/postcodes_gb",
            ],
        )
        # Excluded table omitted.
        self.assertNotIn("naturalearth/land_50m", ids)
        # Filter keys sorted deterministically.
        self.assertEqual(list(doc["filters"]), sorted(doc["filters"]))

        # Multi-key Natural Earth countries_110m (iso_a3 + iso_a2, skipping -99).
        ne = next(d for d in doc["datasets"] if d["id"] == "naturalearth/countries_110m")
        self.assertTrue(ne["bundled"])
        self.assertTrue(ne["has_geometry"])
        self.assertEqual(ne["row_count"], 3)
        self.assertEqual([k["column"] for k in ne["keys"]], ["iso_a3", "iso_a2"])
        self.assertEqual(
            ne["keys"][0]["finetype_labels"],
            ["geography.location.country_code_alpha3", "geography.location.country_code"],
        )
        self.assertTrue(ri.bloom_contains(doc["filters"]["naturalearth_countries_110m__iso_a3"], "KOS"))
        self.assertTrue(ri.bloom_contains(doc["filters"]["naturalearth_countries_110m__iso_a2"], "AU"))
        self.assertFalse(ri.bloom_contains(doc["filters"]["naturalearth_countries_110m__iso_a2"], "-99"))

        # PrefixBloom for ons/postcodes_gb, gleif/lei, and fda/ndc.
        gb_flt = doc["filters"]["ons_postcodes_gb__postcode"]
        self.assertEqual(gb_flt["kind"], "prefix_bloom")
        self.assertEqual(gb_flt["prefix_rule"], "gb_sector")
        self.assertTrue(ri.bloom_contains(gb_flt, "SW1A 1"))
        self.assertTrue(ri.bloom_contains(gb_flt, "M1 1"))
        self.assertFalse(ri.bloom_contains(gb_flt, "BT1 1"))

        lei_flt = doc["filters"]["gleif_lei__lei"]
        self.assertEqual(lei_flt["kind"], "prefix_bloom")
        self.assertEqual(lei_flt["prefix_rule"], "lei_lou_mod97")
        self.assertTrue(ri.bloom_contains(lei_flt, "5493"))
        self.assertTrue(ri.bloom_contains(lei_flt, "5299"))

        ndc_flt = doc["filters"]["fda_ndc__code"]
        self.assertEqual(ndc_flt["kind"], "prefix_bloom")
        self.assertEqual(ndc_flt["prefix_rule"], "ndc_labeler")
        self.assertTrue(ri.bloom_contains(ndc_flt, "00021"))  # unhyphenated 10-digit -> first 5
        self.assertTrue(ri.bloom_contains(ndc_flt, "1234"))   # hyphenated -> before '-'
        self.assertFalse(ri.bloom_contains(ndc_flt, "0002143301"))

        # Shared filter us_zcta_2020 must come from canonical superset census.zcta_2020 (contains 99950!).
        zcta_flt = doc["filters"]["us_zcta_2020"]
        self.assertEqual(zcta_flt["kind"], "exact_bloom")
        self.assertTrue(ri.bloom_contains(zcta_flt, "02139"))
        self.assertTrue(ri.bloom_contains(zcta_flt, "99950"))
        acs = next(d for d in doc["datasets"] if d["id"] == "census/acs_zcta")
        zcta = next(d for d in doc["datasets"] if d["id"] == "census/zcta_2020")
        self.assertEqual(acs["keys"][0]["filter_id"], "us_zcta_2020")
        self.assertEqual(zcta["keys"][0]["filter_id"], "us_zcta_2020")
        self.assertEqual(acs["row_count"], 1)
        self.assertEqual(zcta["row_count"], 2)

    def test_exact_bloom_cap_refuses_table_over_150k_keys(self) -> None:
        # Test exact cap enforcement cleanly with a custom cap and a real Parquet file.
        self.lake.add_table(
            "census.fips",
            "census/fips.parquet",
            make_parquet(self.root / "p/many.parquet", "SELECT lpad(CAST(i AS VARCHAR), 5, '0') AS code FROM range(5) t(i)"),
            [{"name": "code", "type": "string", "is_key": True}],
        )
        with self.assertRaisesRegex(ri.ValidationError, "exceeding the ExactBloom cap"):
            ri.build_index(str(self.lake.catalog), exact_bloom_max_keys=4, verbose=False)
        # Exactly at the cap succeeds.
        idx = ri.build_index(str(self.lake.catalog), exact_bloom_max_keys=5, verbose=False)
        self.assertEqual(len(idx["datasets"]), 1)

    def test_compressed_size_budget_refused(self) -> None:
        populate_standard_lake(self.lake, self.root)
        idx = ri.build_index(str(self.lake.catalog), verbose=False)
        with self.assertRaisesRegex(ri.ValidationError, "exceeds budget"):
            ri.encode_index_gz(idx, max_bytes=100)

    def test_bypass_edge_reads_origin_and_keeps_canonical_urls(self) -> None:
        populate_standard_lake(self.lake, self.root)
        cat_url = self.lake.serve_catalog()
        # Edge holds a stale copy of census/zcta_2020.parquet; origin has the real 2-row file.
        self.lake.stale["/census/zcta_2020.parquet"] = make_parquet(
            self.root / "p/zcta_old.parquet",
            "SELECT '02139' AS zcta, 'MA' AS state",
        )
        # Without --bypass-edge, length disagrees with published copy and fails.
        r_fail = self._run_cli("build", "--catalog", cat_url, "--out", str(self.root / "a.json.gz"), "--quiet")
        self.assertEqual(r_fail.returncode, ri.EXIT_ERROR)

        # With --bypass-edge, reads origin, succeeds, and records clean URLs without `?v=`.
        out = self.root / "b.json.gz"
        r_ok = self._run_cli("build", "--catalog", cat_url, "--bypass-edge", "--out", str(out), "--quiet")
        self.assertEqual(r_ok.returncode, ri.EXIT_OK, r_ok.stderr)
        doc = ri.decode_index_gz(out.read_bytes())
        self.assertEqual(doc["catalog_url"], cat_url)
        for ds in doc["datasets"]:
            self.assertNotIn("?", ds["url"])

    def test_publish_uploads_sigv4_headers_is_idempotent_and_repairs_bad_cache_control(self) -> None:
        populate_standard_lake(self.lake, self.root)
        cat_url = self.lake.serve_catalog()
        creds = {
            "R2_ACCESS_KEY_ID": self.lake.access_key,
            "R2_SECRET_ACCESS_KEY": self.lake.secret_key,
        }

        # Missing credentials fail fast (exit 2).
        r_nocred = self._run_cli("publish", "--catalog", cat_url, "--endpoint-url", self.lake.s3_endpoint, "--quiet")
        self.assertEqual(r_nocred.returncode, ri.EXIT_ERROR)
        self.assertIn("missing required R2 credential", r_nocred.stderr)

        # First publish uploads with Content-Type: application/gzip, Cache-Control: public, max-age=60, x-amz-meta-sha256.
        r1 = self._run_cli(
            "publish",
            "--catalog",
            cat_url,
            "--bucket",
            "meridian-open",
            "--endpoint-url",
            self.lake.s3_endpoint,
            "--quiet",
            env_extra=creds,
        )
        self.assertEqual(r1.returncode, ri.EXIT_OK, r1.stderr)
        self.assertIn("uploaded meridian-open/catalog/reference-index.json.gz", r1.stdout)
        stored = self.lake.s3_objects["/meridian-open/catalog/reference-index.json.gz"]
        self.assertEqual(stored["content_type"], "application/gzip")
        self.assertEqual(stored["cache_control"], "public, max-age=60")
        self.assertEqual(stored["sha256"], hashlib.sha256(stored["body"]).hexdigest())
        self.assertEqual([m for m, _, _ in self.lake.s3_requests], ["HEAD", "PUT"])

        # Second publish with no catalogue change skips PUT (idempotent).
        r2 = self._run_cli(
            "publish",
            "--catalog",
            cat_url,
            "--bucket",
            "meridian-open",
            "--endpoint-url",
            self.lake.s3_endpoint,
            "--quiet",
            env_extra=creds,
        )
        self.assertEqual(r2.returncode, ri.EXIT_OK, r2.stderr)
        self.assertIn("unchanged", r2.stdout)
        self.assertEqual([m for m, _, _ in self.lake.s3_requests], ["HEAD", "PUT", "HEAD"])

        # If remote Cache-Control is missing/too long, publish re-uploads to repair it.
        stored["cache_control"] = "public, max-age=7200"
        r3 = self._run_cli(
            "publish",
            "--catalog",
            cat_url,
            "--bucket",
            "meridian-open",
            "--endpoint-url",
            self.lake.s3_endpoint,
            "--quiet",
            env_extra=creds,
        )
        self.assertEqual(r3.returncode, ri.EXIT_OK, r3.stderr)
        self.assertIn("uploaded", r3.stdout)
        self.assertEqual(
            self.lake.s3_objects["/meridian-open/catalog/reference-index.json.gz"]["cache_control"],
            "public, max-age=60",
        )

        # Upload failure never leaks credentials in stderr.
        self.lake.fail_put_status = 500
        r_err = self._run_cli(
            "publish",
            "--catalog",
            cat_url,
            "--bucket",
            "meridian-open",
            "--endpoint-url",
            self.lake.s3_endpoint,
            "--force",
            "--quiet",
            env_extra=creds,
        )
        self.assertEqual(r_err.returncode, ri.EXIT_ERROR)
        self.assertNotIn(self.lake.secret_key, r_err.stderr)
        self.assertNotIn(self.lake.access_key, r_err.stderr)

    def test_verify_passes_on_fresh_index_and_catches_drift(self) -> None:
        populate_standard_lake(self.lake, self.root)
        cat_url = self.lake.serve_catalog()
        creds = {
            "R2_ACCESS_KEY_ID": self.lake.access_key,
            "R2_SECRET_ACCESS_KEY": self.lake.secret_key,
        }
        r_pub = self._run_cli(
            "publish",
            "--catalog",
            cat_url,
            "--bucket",
            "meridian-open",
            "--endpoint-url",
            self.lake.s3_endpoint,
            "--quiet",
            env_extra=creds,
        )
        self.assertEqual(r_pub.returncode, ri.EXIT_OK, r_pub.stderr)

        index_url = self.lake.url("catalog/reference-index.json.gz")
        r_ok = self._run_cli("verify", "--catalog", cat_url, "--url", index_url, "--bypass-edge")
        self.assertEqual(r_ok.returncode, ri.EXIT_OK, r_ok.stderr)
        self.assertIn("verify: ok", r_ok.stdout)

        # Publish a new table without updating reference-index.json.gz -> verify MUST fail (exit 1).
        self.lake.add_table(
            "census.fips",
            "census/fips.parquet",
            make_parquet(self.root / "p/fips.parquet", "SELECT '06001' AS code, 'Alameda' AS name"),
            [{"name": "code", "type": "string", "is_key": True}, {"name": "name", "type": "string"}],
        )
        self.lake.serve_catalog()
        r_drift = self._run_cli("verify", "--catalog", cat_url, "--url", index_url, "--bypass-edge")
        self.assertEqual(r_drift.returncode, ri.EXIT_FAILED)
        self.assertIn("missing dataset(s): census/fips", r_drift.stderr)

        # Corrupt attribution metadata -> verify catches it (exit 1).
        local_idx = self.root / "attr-drift.json.gz"
        raw_doc = ri.decode_index_gz(
            self.lake.s3_objects["/meridian-open/catalog/reference-index.json.gz"]["body"]
        )
        for ds in raw_doc["datasets"]:
            if ds["id"] == "ons/postcodes_gb":
                ds["attribution"] = "Wrong attribution"
        local_idx.write_bytes(ri.encode_index_gz(raw_doc))
        r_attr = self._run_cli("verify", "--catalog", cat_url, "--file", str(local_idx), "--bypass-edge")
        self.assertEqual(r_attr.returncode, ri.EXIT_FAILED)
        self.assertIn("ons/postcodes_gb.attribution differs", r_attr.stderr)

        # Missing local --file exits 2 cleanly with no traceback.
        r_missing = self._run_cli("verify", "--catalog", cat_url, "--file", str(self.root / "no-such.json.gz"))
        self.assertEqual(r_missing.returncode, ri.EXIT_ERROR)
        self.assertIn("cannot read", r_missing.stderr)
        self.assertNotIn("Traceback", r_missing.stderr)

        # Corrupt version in local file -> fails validation.
        bad = self.root / "bad.json.gz"
        bad.write_bytes(gzip.compress(json.dumps({"version": 99}).encode("utf-8"), mtime=0))
        r_bad = self._run_cli("verify", "--catalog", cat_url, "--file", str(bad))
        self.assertEqual(r_bad.returncode, ri.EXIT_FAILED)
        self.assertIn("unsupported reference index version 99", r_bad.stderr)

    def test_read_protocol_publish_config_finds_ducklake_write_inside_a_block(self) -> None:
        proto_dir = self.root / "datasets" / "fips_blocked"
        proto_dir.mkdir(parents=True)
        (proto_dir / "arcform.yaml").write_text(
            f"""name: fips
steps:
  - name: maybe_publish
    only_if: "SELECT true"
    steps:
      - name: publish
        op: ducklake_write@1
        with:
          public_base: {self.lake.base}
          catalog: catalog/open.ducklake
          credential:
            type: r2
            bucket: meridian-open
            env:
              key_id: R2_ACCESS_KEY_ID
              secret: R2_SECRET_ACCESS_KEY
              account_id: R2_ACCOUNT_ID
""",
            encoding="utf-8",
        )
        cfg = ri.read_protocol_publish_config(proto_dir)
        self.assertEqual(cfg.bucket, "meridian-open")
        self.assertEqual(cfg.index_key, "catalog/reference-index.json.gz")

    def test_publish_protocol_runs_arc_then_uploads_index_and_stops_on_arc_failure(self) -> None:
        populate_standard_lake(self.lake, self.root)
        cat_url = self.lake.serve_catalog()
        proto_dir = self.root / "datasets" / "fips"
        proto_dir.mkdir(parents=True)
        (proto_dir / "arcform.yaml").write_text(
            f"""name: fips
steps:
  - name: publish
    op: ducklake_write@1
    with:
      public_base: {self.lake.base}
      catalog: catalog/open.ducklake
      data_path: lake/
      local_catalog: build/lake/open.ducklake
      tables:
        - table: census.fips
          from: build/fips.parquet
          descriptor: build/datapackage.json
          readable_copy: census/fips.parquet
      credential:
        type: r2
        bucket: meridian-open
        env:
          key_id: R2_ACCESS_KEY_ID
          secret: R2_SECRET_ACCESS_KEY
          account_id: R2_ACCOUNT_ID
""",
            encoding="utf-8",
        )
        marker = self.root / "arc-called.txt"
        fake_arc = self.root / "bin" / "fake-arc"
        fake_arc.parent.mkdir(parents=True, exist_ok=True)
        fake_arc.write_text(
            "#!/bin/sh\n"
            'if [ "$1" = "lake" ] && [ "$2" = "edge-check" ] && [ "$3" = "--help" ]; then\n'
            '  if [ "${FAKE_NO_EDGE_CHECK:-0}" = "1" ]; then\n'
            "    echo \"error: unrecognized subcommand 'edge-check'\" >&2\n"
            "    exit 2\n"
            "  fi\n"
            "  exit 0\n"
            "fi\n"
            f'echo "$@" >> "{marker}"\n'
            'if [ "$1" = "lake" ]; then\n'
            "  exit ${FAKE_EDGE_EXIT:-0}\n"
            "fi\n"
            "exit ${FAKE_ARC_EXIT:-0}\n",
            encoding="utf-8",
        )
        fake_arc.chmod(fake_arc.stat().st_mode | stat.S_IXUSR)

        creds = {
            "R2_ACCESS_KEY_ID": self.lake.access_key,
            "R2_SECRET_ACCESS_KEY": self.lake.secret_key,
            "R2_ACCOUNT_ID": "test-account",
        }

        # When --check-edge is requested against an older `arc` lacking `lake edge-check`,
        # fail up front BEFORE running `arc run --publish` or uploading the index.
        r_old_arc = self._run_cli(
            "publish-protocol",
            str(proto_dir),
            "--arc-bin",
            str(fake_arc),
            "--endpoint-url",
            self.lake.s3_endpoint,
            "--check-edge",
            "--quiet",
            env_extra={**creds, "FAKE_NO_EDGE_CHECK": "1"},
        )
        self.assertEqual(r_old_arc.returncode, ri.EXIT_ERROR)
        self.assertIn("does not support `arc lake edge-check`", r_old_arc.stderr)
        self.assertFalse(marker.exists())
        self.assertNotIn("/meridian-open/catalog/reference-index.json.gz", self.lake.s3_objects)

        # When arc fails, reference-index.json.gz must NOT be uploaded and edge-check must NOT run.
        r_fail = self._run_cli(
            "publish-protocol",
            str(proto_dir),
            "--arc-bin",
            str(fake_arc),
            "--endpoint-url",
            self.lake.s3_endpoint,
            "--check-edge",
            "--quiet",
            env_extra={**creds, "FAKE_ARC_EXIT": "1"},
        )
        self.assertEqual(r_fail.returncode, ri.EXIT_FAILED)
        self.assertEqual(marker.read_text(encoding="utf-8").splitlines(), ["run --publish"])
        self.assertNotIn("/meridian-open/catalog/reference-index.json.gz", self.lake.s3_objects)

        # Nonexistent --arc-bin fails cleanly with exit 2 and no traceback.
        r_noarc = self._run_cli(
            "publish-protocol",
            str(proto_dir),
            "--arc-bin",
            str(self.root / "no-such-arc"),
            "--endpoint-url",
            self.lake.s3_endpoint,
            "--quiet",
            env_extra=creds,
        )
        self.assertEqual(r_noarc.returncode, ri.EXIT_ERROR)
        self.assertIn("cannot run", r_noarc.stderr)
        self.assertNotIn("Traceback", r_noarc.stderr)

        # Without --check-edge, an older `arc` lacking `lake edge-check` still publishes cleanly.
        marker.unlink()
        r_no_edge = self._run_cli(
            "publish-protocol",
            str(proto_dir),
            "--arc-bin",
            str(fake_arc),
            "--endpoint-url",
            self.lake.s3_endpoint,
            "--quiet",
            env_extra={**creds, "FAKE_NO_EDGE_CHECK": "1"},
        )
        self.assertEqual(r_no_edge.returncode, ri.EXIT_OK, r_no_edge.stdout + r_no_edge.stderr)
        self.assertEqual(marker.read_text(encoding="utf-8").splitlines(), ["run --publish"])
        self.assertIn("/meridian-open/catalog/reference-index.json.gz", self.lake.s3_objects)

        # When arc succeeds with a relative --arc-bin path, extra args are forwarded,
        # reference-index.json.gz is uploaded, and --check-edge invokes `arc lake edge-check`.
        marker.unlink()
        self.lake.objects["/census/fips.parquet"] = make_parquet(
            self.root / "p/fips_edge.parquet", "SELECT '06001' AS code"
        )
        r_ok = self._run_cli(
            "publish-protocol",
            str(proto_dir),
            "--arc-bin",
            "./bin/fake-arc",
            "--endpoint-url",
            self.lake.s3_endpoint,
            "--check-edge",
            "--quiet",
            "--",
            "--param",
            "as_of=2026-12-27",
            env_extra=creds,
            cwd=self.root,
        )
        self.assertEqual(r_ok.returncode, ri.EXIT_OK, r_ok.stdout + r_ok.stderr)
        self.assertEqual(
            marker.read_text(encoding="utf-8").splitlines(),
            [
                "run --publish --param as_of=2026-12-27",
                f"lake edge-check --lake {self.lake.base} --catalog {cat_url} --reference-index census/fips",
            ],
        )
        self.assertIn("/meridian-open/catalog/reference-index.json.gz", self.lake.s3_objects)

        # When `arc lake edge-check` fails, publish-protocol propagates its exit status.
        marker.unlink()
        r_edge_fail = self._run_cli(
            "publish-protocol",
            str(proto_dir),
            "--arc-bin",
            str(fake_arc),
            "--endpoint-url",
            self.lake.s3_endpoint,
            "--check-edge",
            "--quiet",
            env_extra={**creds, "FAKE_EDGE_EXIT": "1"},
        )
        self.assertEqual(r_edge_fail.returncode, ri.EXIT_FAILED)
        self.assertEqual(
            marker.read_text(encoding="utf-8").splitlines(),
            [
                "run --publish",
                f"lake edge-check --lake {self.lake.base} --catalog {cat_url} --reference-index census/fips",
            ],
        )

        # Verify the uploaded index matches the catalogue!
        r_ver = self._run_cli(
            "verify",
            "--catalog",
            cat_url,
            "--url",
            self.lake.url("catalog/reference-index.json.gz"),
            "--bypass-edge",
        )
        self.assertEqual(r_ver.returncode, ri.EXIT_OK, r_ver.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)
