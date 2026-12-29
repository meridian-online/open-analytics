#!/usr/bin/env python3
"""Self-test for publish_dataset.py: proves `verify` and `trace` can fail, and on what.

Every case runs a real HTTP object store on localhost, bound to 127.0.0.1 on an
ephemeral port, so no case reads a live lake or dataset host. The assertions
compare what the tool reports against the bytes the server is actually holding.

The `verify` cases hold a descriptor's declared `bytes` and `hash` against the
object its resource path names: an object moved behind the descriptor's back is a
disagreement (exit 1), and a read that cannot be completed (an absent object, a
truncated body, a response announcing no length) is an error (exit 2), never a
verdict about the data. The weekly lake check imports the same measurement.

The `trace` cases run a copy of the script alone in an empty directory with an
environment of PATH and HOME only, against a scratch DuckLake catalogue and Run
record at the store's origin, and each way the trace can break is its own case.
They attach the catalogue over loopback HTTP, which fetches DuckDB's `ducklake`
and `httpfs` extensions once into DuckDB's extension cache if they are not
already installed. Most records are this module's own model of the b4/1,
b5/1 and b6/1 shapes, which cannot catch the model drifting from what `arc run` writes;
`test_trace_reads_arcforms_real_run_record` and
`test_trace_refuses_a_file_arcforms_real_run_record_never_reached` read a
trimmed copy of a real record instead (`scripts/testdata/`).
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import duckdb

PUBLISHER = Path(__file__).with_name("publish_dataset.py")

# A trimmed copy of arcform's own b4/1 Run record for open-analytics's edgar_gleif
# Protocol; see the file's own "_fixture" header for what was trimmed, what was
# reconstructed, and why. Read by real_run_fixture() below.
REAL_RUN_FIXTURE = Path(__file__).parent / "testdata" / "edgar_gleif-20260812-033802-202e6358.run.json"

sys.path.insert(0, str(Path(__file__).parent))
from publish_dataset import CHUNK  # noqa: E402 - the size of one read, so a case can span several

EXIT_OK = 0
EXIT_DISAGREEMENT = 1
EXIT_ERROR = 2


def sha256_of(body: bytes) -> str:
    return "sha256:" + hashlib.sha256(body).hexdigest()


def sha256_hex(body: bytes) -> str:
    """Bare hex — the form arcform writes into a Run record's `content_hash`."""
    return hashlib.sha256(body).hexdigest()


# arcform's own encoding of a step that never got there: `skipped` with no reason.
# A step skipped because its output was already current carries one.
NEVER_REACHED = {"state": "skipped", "skip_reason": None}
CLEAN_SKIP = {"state": "skipped", "skip_reason": "hash_clean"}
RAN = {"state": "success", "skip_reason": None}


class ObjectStoreHandler(BaseHTTPRequestHandler):
    """GET/PUT over an in-memory object store, with a truncating mode."""

    def log_message(self, *_args: Any) -> None:  # keep the suite's output readable
        return

    def do_PUT(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler naming
        length = int(self.headers.get("Content-Length") or 0)
        self.server.objects[self.path] = self.rfile.read(length)  # type: ignore[attr-defined]
        self.send_response(200)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _serve(self, *, send_body: bool) -> None:
        path = urlsplit(self.path).path
        body = self.server.objects.get(path)  # type: ignore[attr-defined]
        if body is None:
            self.send_response(404)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        withheld = self.server.withhold  # type: ignore[attr-defined]
        range_header = self.headers.get("Range")
        if range_header and not withheld and not self.server.omit_length:  # type: ignore[attr-defined]
            match = re.match(r"^bytes=(\d+)-(\d*)$", range_header.strip())
            if not match:
                self.send_response(416)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            start = int(match.group(1))
            end = int(match.group(2)) if match.group(2) else len(body) - 1
            end = min(end, len(body) - 1)
            if start > end or start >= len(body):
                self.send_response(416)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            chunk = body[start : end + 1]
            self.send_response(206)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Range", f"bytes {start}-{end}/{len(body)}")
            self.send_header("Content-Length", str(len(chunk)))
            self.end_headers()
            if send_body:
                self.wfile.write(chunk)
            return
        self.send_response(200)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Accept-Ranges", "bytes")
        if not self.server.omit_length:  # type: ignore[attr-defined]
            self.send_header("Content-Length", str(len(body)))  # announce the whole object
        self.end_headers()
        if send_body:
            self.wfile.write(body[: len(body) - withheld] if withheld else body)

    def do_HEAD(self) -> None:  # noqa: N802
        self._serve(send_body=False)

    def do_GET(self) -> None:  # noqa: N802
        self._serve(send_body=True)


class ObjectStore:
    def __init__(self) -> None:
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), ObjectStoreHandler)
        self.server.objects = {}  # type: ignore[attr-defined]
        self.server.withhold = 0  # type: ignore[attr-defined]
        self.server.omit_length = False  # type: ignore[attr-defined]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    @property
    def origin(self) -> str:
        host, port = self.server.server_address[:2]
        return f"http://{host}:{port}"

    def url(self, name: str) -> str:
        return f"{self.origin}/{name}"

    def put(self, name: str, body: bytes) -> None:
        self.server.objects[f"/{name}"] = body  # type: ignore[attr-defined]

    def get(self, name: str) -> bytes | None:
        return self.server.objects.get(f"/{name}")  # type: ignore[attr-defined]

    def truncate_by(self, count: int) -> None:
        self.server.withhold = count  # type: ignore[attr-defined]

    def stop_announcing_length(self) -> None:
        self.server.omit_length = True  # type: ignore[attr-defined]

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)



class VerifyAndTraceSelfTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="publish-dataset-")
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.datasets = self.root / "datasets"
        self.datasets.mkdir()

        self.store = ObjectStore()
        self.addCleanup(self.store.close)

    # ------------------------------------------------------------- fixtures

    def write_dataset(
        self,
        slug: str = "widgets",
        *,
        declared_bytes: int | None = 1,
        declared_hash: str | None = "sha256:" + "0" * 64,
        url: str | None = None,
    ) -> Path:
        """A descriptor laid out as `emit_descriptor.py --tree` lays one out: <tree>/datasets/<slug>/."""
        package_dir = self.datasets / slug
        package_dir.mkdir(parents=True, exist_ok=True)
        resource: dict[str, Any] = {
            "name": slug,
            "format": "parquet",
            "mediatype": "application/vnd.apache.parquet",
            "path": url if url is not None else self.store.url(f"{slug}.parquet"),
            "schema": {"fields": [{"name": "code", "type": "string", "description": "a coded façade"}]},
        }
        if declared_bytes is not None:
            resource["bytes"] = declared_bytes
        if declared_hash is not None:
            resource["hash"] = declared_hash
        descriptor = package_dir / "datapackage.json"
        descriptor.write_text(
            json.dumps(
                {
                    "$schema": "https://datapackage.org/profiles/2.0/datapackage.json",
                    "created": "2026-08-11T00:00:00Z",
                    "name": slug,
                    "title": "Widgets — a façade",
                    "resources": [resource],
                },
                indent=2,
                ensure_ascii=False,
            )
            + "\n",
            encoding="utf-8",
        )
        return descriptor

    def served_and_declared(self, body: bytes, slug: str = "widgets") -> Path:
        """An object at the store and a descriptor that declares exactly its bytes and hash."""
        self.store.put(f"{slug}.parquet", body)
        return self.write_dataset(slug, declared_bytes=len(body), declared_hash=sha256_of(body))

    def run_record(
        self,
        body: bytes,
        *,
        slug: str = "widgets",
        run_id: str = "20260812-000000-aaaaaaaa",
        contract_version: str = "b5/1",
    ) -> dict[str, Any]:
        """A Run record of the shape `arc run` writes, whose export step produced `body`.

        `run.protocol.dir` is repository-relative, as the record the lake serves is.
        """
        relative = f"build/{slug}.parquet"
        return {
            "contract_version": contract_version,
            "run": {
                "run_id": run_id,
                "attempt_id": run_id,
                "protocol": {
                    "name": slug,
                    "manifest_sha256": sha256_hex(f"arcform.yaml for {slug}".encode()),
                    "dir": f"datasets/{slug}",
                },
                "engine": {"arc": "0.1.0", "duckdb": "v1.5.5"},
                "params": [],
                "started_at": "2026-08-12T00:00:00Z",
                "finished_at": "2026-08-12T00:00:09Z",
                "outcome": "success",
            },
            "assets": [
                {
                    "id": f"file:{relative}",
                    "kind": "file",
                    "name": relative,
                    "path": relative,
                    "bytes": len(body),
                    "row_count": None,
                    "content_hash": sha256_hex(body),
                    "produced_by": "export",
                    "consumed_by": [],
                }
            ],
            "steps": [{"name": "export", "kind": "op", "status": dict(RAN)}],
        }

    def real_run_fixture(self, body: bytes) -> dict[str, Any]:
        """A trimmed copy of arcform's actual b4/1 record, its terminal Parquet's hash patched to `body`'s.

        Only the `content_hash` placeholder is patched (there is no reason to ship the
        real 10MB Parquet as a fixture, and trace matches by content, not by path). Every
        other field, the b4/1 contract version, the skipped-with-null-skip_reason encoding
        and the full step and asset shape, is untouched, so a change to how arcform
        writes any of them reddens a case here along with the real Run it copies.
        """
        document = json.loads(REAL_RUN_FIXTURE.read_text(encoding="utf-8"))
        for asset in document["assets"]:
            if asset["path"] == "build/edgar_gleif.parquet":
                asset["content_hash"] = sha256_hex(body)
                asset["bytes"] = len(body)
        return document

    # -------------------------------------------------------------- running

    def run_seam(self, *argv: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(PUBLISHER), "--datasets-dir", str(self.datasets), *argv],
            capture_output=True,
            text=True,
            check=False,
        )

    def assertOutcome(  # noqa: N802 - unittest naming
        self,
        result: subprocess.CompletedProcess[str],
        expected_exit: int,
        *needles: str,
    ) -> None:
        output = result.stdout + result.stderr
        self.assertEqual(
            result.returncode,
            expected_exit,
            f"expected exit {expected_exit}, got {result.returncode}\n--- output ---\n{output}",
        )
        for needle in needles:
            self.assertIn(needle, output, f"message did not name {needle!r}\n--- output ---\n{output}")

    def resource_of(self, descriptor: Path) -> dict[str, Any]:
        return json.loads(descriptor.read_text(encoding="utf-8"))["resources"][0]

    # --------------------------------------- a move behind the descriptor's back

    def test_verify_catches_a_republish_that_moved_the_object(self) -> None:
        descriptor = self.served_and_declared(b"PAR1" + b"z" * 300)
        self.store.put("widgets.parquet", b"PAR1" + b"z" * 900)  # republished out of band
        self.assertOutcome(
            self.run_seam("verify", "--dataset", "widgets"),
            EXIT_DISAGREEMENT,
            "descriptor declares 304",
            "the endpoint serves 904",
            "hash: descriptor declares",
        )
        self.assertEqual(self.resource_of(descriptor)["bytes"], 304, "verify must not repair what it reports")

    def test_verify_catches_a_hash_that_moved_while_the_size_held_still(self) -> None:
        self.served_and_declared(b"PAR1" + b"m" * 300)
        self.store.put("widgets.parquet", b"PAR1" + b"n" * 300)
        result = self.run_seam("verify", "--dataset", "widgets")
        self.assertOutcome(result, EXIT_DISAGREEMENT, "hash: descriptor declares")
        self.assertNotIn("bytes: descriptor declares", result.stdout + result.stderr)

    def test_verify_passes_when_the_descriptor_matches(self) -> None:
        self.served_and_declared(b"PAR1" + b"q" * 111)
        self.assertOutcome(
            self.run_seam("verify", "--dataset", "widgets"), EXIT_OK, "declare what the endpoint serves"
        )

    def test_verify_reads_every_dataset_in_the_tree_when_none_is_named(self) -> None:
        self.served_and_declared(b"PAR1" + b"a" * 50, slug="alpha")
        self.served_and_declared(b"PAR1" + b"b" * 60, slug="beta")
        self.assertOutcome(self.run_seam("verify"), EXIT_OK, "2 dataset(s)", "alpha, beta")
        self.store.put("beta.parquet", b"PAR1" + b"moved")
        self.assertOutcome(self.run_seam("verify"), EXIT_DISAGREEMENT, "beta :: beta", "1 of 2 dataset(s)")

    def test_a_body_longer_than_one_read_is_measured_whole(self) -> None:
        """A hash over the first read alone would agree with nothing past it."""
        body = b"PAR1" + b"x" * (CHUNK * 2 + 17)
        self.served_and_declared(body)
        self.assertOutcome(self.run_seam("verify", "--dataset", "widgets"), EXIT_OK, f"{len(body):,} bytes")
        self.store.put("widgets.parquet", body[:-1] + b"y")  # a change past the first read
        self.assertOutcome(self.run_seam("verify", "--dataset", "widgets"), EXIT_DISAGREEMENT, "hash: descriptor declares")

    def test_verify_refuses_a_descriptor_that_declares_nothing(self) -> None:
        self.write_dataset(declared_bytes=None, declared_hash=None)
        self.store.put("widgets.parquet", b"PAR1")
        self.assertOutcome(self.run_seam("verify", "--dataset", "widgets"), EXIT_DISAGREEMENT, "declares no bytes/hash")

    def test_verify_of_an_absent_object_is_an_error_not_a_pass(self) -> None:
        self.write_dataset()
        self.assertOutcome(self.run_seam("verify", "--dataset", "widgets"), EXIT_ERROR, "could not complete", "404")

    def test_a_truncated_read_is_not_reported_as_a_disagreement(self) -> None:
        """A short download would name a wrong size in a verdict about the data."""
        self.served_and_declared(b"PAR1" + b"w" * 260)
        self.store.truncate_by(5)
        self.assertOutcome(
            self.run_seam("verify", "--dataset", "widgets"), EXIT_ERROR, "delivered an incomplete response"
        )

    def test_an_endpoint_that_announces_no_length_is_not_measured(self) -> None:
        """With no announced length there is nothing to check a truncation against."""
        self.served_and_declared(b"PAR1" + b"unmeasurable" * 9)
        self.store.stop_announcing_length()
        self.assertOutcome(
            self.run_seam("verify", "--dataset", "widgets"), EXIT_ERROR, "announced no usable Content-Length"
        )

    # ----------------------------------------- could-not-run is not a verdict

    def test_a_relative_resource_path_is_an_error(self) -> None:
        self.write_dataset(url="widgets.parquet")
        self.assertOutcome(
            self.run_seam("verify", "--dataset", "widgets"),
            EXIT_ERROR,
            "not an endpoint this seam can read back",
        )

    def test_a_malformed_descriptor_is_an_error(self) -> None:
        package_dir = self.datasets / "widgets"
        package_dir.mkdir(parents=True)
        (package_dir / "datapackage.json").write_text("{ not json", encoding="utf-8")
        self.assertOutcome(self.run_seam("verify", "--dataset", "widgets"), EXIT_ERROR, "cannot read descriptor")

    def test_an_empty_datasets_tree_is_an_error_not_a_pass(self) -> None:
        self.assertOutcome(self.run_seam("verify"), EXIT_ERROR, "no */datapackage.json")

    def test_the_retired_subcommands_are_gone(self) -> None:
        """Publishing is arc's lake step; nothing here uploads or writes a descriptor."""
        for retired in ("publish", "provenance", "restamp"):
            self.assertOutcome(self.run_seam(retired), EXIT_ERROR, "invalid choice")

    # -------------------------------------- which Run made a served object

    def put_catalogue(
        self,
        snapshots: list[dict[str, Any]],
        descriptors: dict[str, dict[str, Any]] | None = None,
    ) -> None:
        """Build a DuckLake catalogue with `snapshots` and serve it at `catalog/open.ducklake`."""
        lake_dir = self.root / f"lake-{hashlib.sha256(json.dumps(snapshots, sort_keys=True).encode()).hexdigest()[:12]}"
        if lake_dir.exists():
            shutil.rmtree(lake_dir)
        lake_dir.mkdir(parents=True)
        catalog = lake_dir / "open.ducklake"
        con = duckdb.connect()
        try:
            con.execute("INSTALL ducklake; LOAD ducklake")
            con.execute(f"ATTACH 'ducklake:{catalog}' AS l (DATA_PATH '{lake_dir / 'data'}/')")
            con.execute("CREATE SCHEMA l.meta")
            con.execute("CREATE TABLE l.meta.descriptors (table_name VARCHAR, descriptor JSON)")
            for table_name, doc in (descriptors or {}).items():
                con.execute("INSERT INTO l.meta.descriptors VALUES (?, ?)", [table_name, json.dumps(doc)])
            for idx, info in enumerate(snapshots, start=1):
                con.execute("BEGIN")
                con.execute(f"CREATE TABLE l.t{idx} (a INTEGER)")
                con.execute("CALL l.set_commit_message('arc', 'publish', extra_info => ?)", [json.dumps(info)])
                con.execute("COMMIT")
            con.execute("DETACH l")
        finally:
            con.close()
        self.store.put("catalog/open.ducklake", catalog.read_bytes())

    def served_with_record(
        self,
        body: bytes,
        *,
        include_copies: bool = True,
        legacy_log_key: bool = False,
        record: dict[str, Any] | None = None,
    ) -> tuple[str, str, str, dict[str, Any]]:
        """The store as arc's publish step leaves it.

        The object and its Run record are put at `widgets/items.parquet` and
        `runs/<run_id>.json`, with the record's publish step reporting the upload, and
        the catalogue at `catalog/open.ducklake` names the snapshot. Returns the
        object's URL, the run id, the record key and the snapshot's commit info (which
        a case edits and rebuilds).
        """
        record_doc = record if record is not None else self.run_record(body)
        run_id = str(record_doc["run"]["run_id"])

        object_key = "widgets/items.parquet"
        record_key = f"runs/{run_id}.json"
        log_field = "run_record" if legacy_log_key else "run_log"
        record_doc["steps"].append(
            {
                "name": "publish",
                "status": dict(RAN),
                "report": {
                    log_field: record_key,
                    "uploaded": [{"key": object_key, "bytes": len(body), "sha256": sha256_hex(body)}],
                    "unchanged": [],
                },
            }
        )
        self.store.put(object_key, body)
        self.store.put(record_key, json.dumps(record_doc).encode())

        info: dict[str, Any] = {
            "tables": [{"table": "widgets.items"}],
            log_field: self.store.url(record_key),
        }
        if include_copies:
            info["copies"] = [
                {"url": self.store.url(object_key), "bytes": len(body), "sha256": sha256_hex(body)}
            ]
        descriptors = {
            "widgets.items": {
                "name": "items",
                "resources": [{"name": "items", "format": "parquet", "path": self.store.url(object_key)}],
            }
        }
        self.put_catalogue(
            [
                {
                    "tables": [{"table": "other.things"}],
                    "run_log": self.store.url("runs/other.json"),
                    "copies": [{"url": self.store.url("other/things.parquet"), "bytes": 1, "sha256": "0" * 64}],
                },
                info,
            ],
            descriptors=descriptors,
        )
        return self.store.url(object_key), run_id, record_key, info

    def trace(self, url: str) -> subprocess.CompletedProcess[str]:
        """`trace` as a stranger runs it: the script alone in an empty directory, no credentials.

        The copy has no `datasets/` beside it and the environment carries nothing but
        PATH and HOME (for DuckDB's extension cache), so the only things the command
        can read are the URL and its origin. It sits two levels down so that neither
        its directory nor its parent is `self.root`, which holds this suite's own
        `datasets/`.
        """
        alone = self.root / "a-stranger" / "bin"
        alone.mkdir(parents=True, exist_ok=True)
        script = alone / PUBLISHER.name
        shutil.copyfile(PUBLISHER, script)
        env = {"PATH": os.environ.get("PATH", "")}
        if "HOME" in os.environ:
            env["HOME"] = os.environ["HOME"]
        return subprocess.run(
            [sys.executable, str(script), "trace", url],
            capture_output=True,
            text=True,
            check=False,
            cwd=alone,
            env=env,
        )

    def test_trace_names_the_run_that_made_a_served_object(self) -> None:
        """From the URL alone, the run id, the Protocol's manifest_sha256, the engine and the times."""
        body = b"PAR1" + b"traced rows" * 30
        url, run_id, _, _ = self.served_with_record(body)
        result = self.trace(url)
        self.assertOutcome(
            result,
            EXIT_OK,
            f"Run {run_id} made them",
            sha256_hex("arcform.yaml for widgets".encode()),
            "arc 0.1.0, duckdb v1.5.5",
            "2026-08-12T00:00:00Z",
            "2026-08-12T00:00:09Z",
            f"is {sha256_of(body)}, the sha256 of the bytes served",
        )

    def test_trace_reads_an_older_snapshot_without_copies_through_its_publish_report(self) -> None:
        """Snapshots published before commit info carried `copies` still trace through the Run log."""
        body = b"PAR1" + b"pre-copies snapshot" * 30
        url, run_id, _, _ = self.served_with_record(body, include_copies=False, legacy_log_key=True)
        self.assertOutcome(self.trace(url), EXIT_OK, f"Run {run_id} made them")

    def test_trace_matches_by_the_bytes_served_not_by_the_url(self) -> None:
        """Another URL serving the same bytes traces to the same Run."""
        body = b"PAR1" + b"same bytes, other url" * 30
        _, run_id, _, _ = self.served_with_record(body)
        self.store.put("widgets.parquet", body)
        self.assertOutcome(self.trace(self.store.url("widgets.parquet")), EXIT_OK, f"Run {run_id} made them")

    def test_an_object_replaced_by_hand_is_traced_to_no_snapshot(self) -> None:
        """The first way a trace breaks: bytes written after the last publish match no snapshot."""
        self.served_with_record(b"PAR1" + b"published" * 30)
        self.store.put("widgets.parquet", b"PAR1" + b"replaced by hand" * 30)
        self.assertOutcome(
            self.trace(self.store.url("widgets.parquet")),
            EXIT_DISAGREEMENT,
            "no catalogue snapshot matches the bytes served",
            "replaced after the last publish",
        )

    def test_a_snapshot_that_names_no_record_is_not_traced(self) -> None:
        """The second way: a snapshot names the copy bytes but no run log."""
        url, _, _, info = self.served_with_record(b"PAR1" + b"no run log" * 30)
        del info["run_log"]
        self.put_catalogue([info])
        self.assertOutcome(self.trace(url), EXIT_DISAGREEMENT, "names no run record")

    def test_a_record_that_cannot_be_fetched_is_not_traced(self) -> None:
        """The third way: the catalogue points at a record the origin does not serve."""
        url, _, record_key, _ = self.served_with_record(b"PAR1" + b"record gone" * 30)
        del self.store.server.objects["/" + record_key]  # type: ignore[attr-defined]
        self.assertOutcome(self.trace(url), EXIT_DISAGREEMENT, "names cannot be fetched", "404")

    def test_a_record_that_is_not_a_run_record_is_not_traced(self) -> None:
        url, _, record_key, _ = self.served_with_record(b"PAR1" + b"record garbled" * 30)
        self.store.put(record_key, b"{ not json")
        self.assertOutcome(self.trace(url), EXIT_DISAGREEMENT, "cannot be read as a Run record")

    def test_a_record_whose_artefact_hash_differs_is_not_traced(self) -> None:
        """The fourth way: the record served beside the object attests other bytes."""
        body = b"PAR1" + b"attested" * 30
        url, _, record_key, _ = self.served_with_record(body)
        document = json.loads(self.store.get(record_key) or b"{}")
        other = sha256_hex(b"PAR1" + b"some other build" * 30)
        for asset in document["assets"]:
            if asset["path"].endswith(".parquet"):
                asset["content_hash"] = other
        self.store.put(record_key, json.dumps(document).encode())
        self.assertOutcome(
            self.trace(url),
            EXIT_DISAGREEMENT,
            "the run record's content hash for the artefact differs from the bytes served",
            f"build/widgets.parquet sha256:{other}",
        )

    def test_a_record_whose_run_never_reached_the_producing_step_is_not_traced(self) -> None:
        """The record must say the Run PRODUCED the bytes, not merely list them."""
        body = b"PAR1" + b"listed, not produced" * 30
        url, _, record_key, _ = self.served_with_record(body)
        document = json.loads(self.store.get(record_key) or b"{}")
        for step in document["steps"]:
            if step["name"] == "export":
                step["status"] = dict(NEVER_REACHED)
        self.store.put(record_key, json.dumps(document).encode())
        self.assertOutcome(self.trace(url), EXIT_DISAGREEMENT, "differs from the bytes served")

    def test_trace_reads_arcforms_real_run_record(self) -> None:
        """The real b4/1 record: its export step succeeded, so its Parquet traces to it."""
        body = b"PAR1" + b"real record" * 30
        url, run_id, _, _ = self.served_with_record(body, record=self.real_run_fixture(body))
        self.assertEqual(run_id, "20260812-033802-202e6358")
        self.assertOutcome(
            self.trace(url),
            EXIT_OK,
            f"Run {run_id} made them",
            f"build/edgar_gleif.parquet is {sha256_of(body)}",
        )

    def test_trace_refuses_a_file_arcforms_real_run_record_never_reached(self) -> None:
        """The real record lists datapackage.json under `describe`, skipped with no reason: never reached."""
        record = self.real_run_fixture(b"PAR1" + b"the parquet" * 30)
        descriptor_bytes = b'{"name": "edgar_gleif"}'
        for asset in record["assets"]:
            if asset["path"] == "datapackage.json":
                asset["content_hash"] = sha256_hex(descriptor_bytes)
        url, _, _, _ = self.served_with_record(descriptor_bytes, record=record)
        self.assertOutcome(self.trace(url), EXIT_DISAGREEMENT, "differs from the bytes served")

    def test_a_producing_step_skipped_as_current_still_traces(self) -> None:
        """A step arcform skipped because its output was already current got there.

        A re-run over unchanged inputs skips the export with a reason (`hash_clean`), and
        the bytes it left are still that step's. A trace that treated every skip as
        unreached would refuse every object a re-run publishes unchanged.
        """
        body = b"PAR1" + b"unchanged since the last run" * 20
        record = self.run_record(body)
        for step in record["steps"]:
            if step["name"] == "export":
                step["status"] = dict(CLEAN_SKIP)
        url, run_id, _, _ = self.served_with_record(body, record=record)
        self.assertOutcome(self.trace(url), EXIT_OK, f"Run {run_id} made them")

    def test_a_record_of_an_unknown_contract_version_is_not_traced(self) -> None:
        """A record announcing a shape trace does not know is refused, never guessed at."""
        body = b"PAR1" + b"future record" * 30
        url, _, _, _ = self.served_with_record(body, record=self.run_record(body, contract_version="b99/1"))
        self.assertOutcome(self.trace(url), EXIT_DISAGREEMENT, "'b99/1'", "will not guess")

    def test_trace_reads_b6_record_with_block_step(self) -> None:
        """A b6/1 Run record whose producing step ran inside a block traces normally."""
        body = b"PAR1" + b"made inside a block" * 20
        record = self.run_record(body, contract_version="b6/1")
        record["steps"] = [
            {
                "name": "maybe_build",
                "kind": "block",
                "status": dict(RAN),
                "block_info": {"condition": {"sql_text": "SELECT true", "answer": True}},
            },
            {"name": "export", "kind": "op", "block": "maybe_build", "status": dict(RAN)},
        ]
        url, run_id, _, _ = self.served_with_record(body, record=record)
        self.assertOutcome(self.trace(url), EXIT_OK, f"Run {run_id} made them")

    def test_condition_skipped_step_in_b6_record_is_not_traced(self) -> None:
        """A step skipped with condition_no or upstream_skipped did not run its work."""
        from publish_dataset import step_reached

        for reason in ("hash_clean", "precondition_fresh", "precondition_modified_after", "precondition_tool"):
            with self.subTest(current=reason):
                self.assertTrue(step_reached({"status": {"state": "skipped", "skip_reason": reason}}))

        for reason in (None, "child_publish_disabled", "condition_no", "upstream_skipped"):
            with self.subTest(unreached=reason):
                self.assertFalse(step_reached({"status": {"state": "skipped", "skip_reason": reason}}))

        for reason in ("condition_no", "upstream_skipped"):
            with self.subTest(reason=reason):
                skipped = {"name": "export", "kind": "op", "status": {"state": "skipped", "skip_reason": reason}}
                body = b"PAR1" + f"skipped by {reason}".encode() * 20
                record = self.run_record(body, contract_version="b6/1")
                record["steps"] = [skipped]
                url, _, _, _ = self.served_with_record(body, record=record)
                self.assertOutcome(self.trace(url), EXIT_DISAGREEMENT, "differs from the bytes served")

    def test_an_origin_with_no_catalogue_is_an_error_not_a_verdict(self) -> None:
        url, _, _, _ = self.served_with_record(b"PAR1" + b"no catalogue" * 30)
        del self.store.server.objects["/catalog/open.ducklake"]  # type: ignore[attr-defined]
        self.assertOutcome(self.trace(url), EXIT_ERROR, "catalog/open.ducklake")


if __name__ == "__main__":
    unittest.main(verbosity=2)

