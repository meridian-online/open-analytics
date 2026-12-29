#!/usr/bin/env python3
# /// script
# requires-python = "==3.12.*"
# dependencies = ["pyyaml==6.0.3"]
# ///
"""check_uv_digests.py can fail, and the shipped manifests pass it.

Scratch trees each break one thing and assert the exit status and the message:

  * a script edited by one byte after its digest was pinned (the docstring edit that
    used to reach a rebuild before anything noticed);
  * a step that pins no `sha256:`, one that names no `script:`, and one whose script
    is not on disk: each a failure, never a skip;
  * a `uv@1` step that appears only inside a COMMENT, which declares nothing;
  * a tree with no manifest at all, the vacuous pass, refused with exit 2, and so is a
    missing or empty root named beside one that holds manifests.

The last case runs the check over the real `datasets/` and `examples/` (each refused
if it holds no manifest) and asserts at least one `uv@` step was checked, so the job stops meaning anything the day it reads
none, rather than passing quietly.

Nothing here touches the network; the shipped tree is only read.
"""

from __future__ import annotations

import hashlib
import re
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

CHECK = Path(__file__).with_name("check_uv_digests.py")

EXIT_OK = 0
EXIT_DISAGREEMENT = 1
EXIT_ERROR = 2

SCRIPT = b'"""Lay a PDF out as CSV."""\nprint("hello")\n'


def run(*roots: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(CHECK), *map(str, roots)], capture_output=True, text=True, check=False
    )


def write_protocol(root: Path, slug: str, with_block: str, script: bytes | None = SCRIPT) -> Path:
    folder = root / slug
    (folder / "scripts").mkdir(parents=True)
    if script is not None:
        (folder / "scripts" / "extract.py").write_bytes(script)
    manifest = textwrap.dedent(
        """\
        name: {slug}
        steps:
          - name: extract
            op: uv@1
            with:
        {with_block}
        """
    ).format(slug=slug, with_block=textwrap.indent(textwrap.dedent(with_block), " " * 6))
    (folder / "arcform.yaml").write_text(manifest, encoding="utf-8")
    return folder


DIGEST = hashlib.sha256(SCRIPT).hexdigest()


class CheckUvDigests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_an_agreeing_digest_passes_and_is_counted(self) -> None:
        write_protocol(self.root, "a", f"script: scripts/extract.py\nsha256: {DIGEST}\n")
        write_protocol(self.root, "b", f"script: scripts/extract.py\nsha256: {DIGEST.upper()}\n")
        result = run(self.root)
        self.assertEqual(result.returncode, EXIT_OK, result.stdout + result.stderr)
        self.assertIn("checked 2 uv@ step(s) across 2 manifest(s); 0 disagreement(s)", result.stdout)

    def test_a_one_byte_edit_after_pinning_fails(self) -> None:
        edited = SCRIPT.replace(b"CSV.", b"CSV!")
        actual = hashlib.sha256(edited).hexdigest()
        write_protocol(self.root, "a", f"script: scripts/extract.py\nsha256: {DIGEST}\n", script=edited)
        write_protocol(self.root, "b", f"script: scripts/extract.py\nsha256: {DIGEST}\n")
        result = run(self.root)
        self.assertEqual(result.returncode, EXIT_DISAGREEMENT, result.stdout + result.stderr)
        self.assertIn(f"pins sha256 {DIGEST} for scripts/extract.py, but the file hashes to {actual}", result.stdout)
        self.assertIn(f"{self.root / 'a' / 'arcform.yaml'}: step `extract`", result.stdout)
        self.assertNotIn(str(self.root / "b"), result.stdout)
        self.assertIn("checked 2 uv@ step(s) across 2 manifest(s); 1 disagreement(s)", result.stdout)

    def test_no_sha256_fails(self) -> None:
        write_protocol(self.root, "a", "script: scripts/extract.py\n")
        result = run(self.root)
        self.assertEqual(result.returncode, EXIT_DISAGREEMENT, result.stdout + result.stderr)
        self.assertIn("pins no `sha256:` for scripts/extract.py", result.stdout)

    def test_no_script_fails(self) -> None:
        write_protocol(self.root, "a", f"sha256: {DIGEST}\n")
        result = run(self.root)
        self.assertEqual(result.returncode, EXIT_DISAGREEMENT, result.stdout + result.stderr)
        self.assertIn("names no `script:`", result.stdout)

    def test_a_missing_script_fails(self) -> None:
        write_protocol(self.root, "a", f"script: scripts/extract.py\nsha256: {DIGEST}\n", script=None)
        result = run(self.root)
        self.assertEqual(result.returncode, EXIT_DISAGREEMENT, result.stdout + result.stderr)
        self.assertIn("runs scripts/extract.py, which is not at", result.stdout)

    def test_uv_step_with_no_digest_inside_a_block_fails(self) -> None:
        folder = self.root / "a"
        (folder / "scripts").mkdir(parents=True)
        (folder / "scripts" / "extract.py").write_bytes(SCRIPT)
        (folder / "arcform.yaml").write_text(
            textwrap.dedent(
                """\
                name: a
                steps:
                  - name: each_file
                    for_each:
                      values: [one]
                      key: item
                    steps:
                      - name: extract_in_block
                        op: uv@1
                        with:
                          script: scripts/extract.py
                """
            ),
            encoding="utf-8",
        )
        result = run(self.root)
        self.assertEqual(result.returncode, EXIT_DISAGREEMENT, result.stdout + result.stderr)
        self.assertIn("step `extract_in_block` pins no `sha256:` for scripts/extract.py", result.stdout)
        self.assertIn("checked 1 uv@ step(s) across 1 manifest(s); 1 disagreement(s)", result.stdout)

    def test_uv_step_with_agreeing_digest_inside_a_block_passes_and_is_counted(self) -> None:
        folder = self.root / "a"
        (folder / "scripts").mkdir(parents=True)
        (folder / "scripts" / "extract.py").write_bytes(SCRIPT)
        (folder / "arcform.yaml").write_text(
            textwrap.dedent(
                f"""\
                name: a
                steps:
                  - name: maybe
                    only_if: "SELECT true"
                    steps:
                      - name: extract_in_block
                        op: uv@1
                        with:
                          script: scripts/extract.py
                          sha256: {DIGEST}
                """
            ),
            encoding="utf-8",
        )
        result = run(self.root)
        self.assertEqual(result.returncode, EXIT_OK, result.stdout + result.stderr)
        self.assertIn("checked 1 uv@ step(s) across 1 manifest(s); 0 disagreement(s)", result.stdout)

    def test_a_uv_step_in_a_comment_declares_nothing(self) -> None:
        folder = self.root / "a"
        folder.mkdir()
        (folder / "arcform.yaml").write_text(
            "name: a\n# - name: extract\n#   op: uv@1\n#   with: {script: gone.py, sha256: 00}\nsteps:\n  - name: load\n    sql: models/load.sql\n",
            encoding="utf-8",
        )
        result = run(self.root)
        self.assertEqual(result.returncode, EXIT_OK, result.stdout + result.stderr)
        self.assertIn("checked 0 uv@ step(s) across 1 manifest(s)", result.stdout)

    def test_an_empty_tree_is_refused(self) -> None:
        result = run(self.root)
        self.assertEqual(result.returncode, EXIT_ERROR, result.stdout + result.stderr)
        self.assertIn("nothing there was checked", result.stderr)

    def test_a_missing_or_empty_root_beside_a_full_one_is_refused(self) -> None:
        full = self.root / "full"
        write_protocol(full, "a", f"script: scripts/extract.py\nsha256: {DIGEST}\n")
        empty = self.root / "empty"
        empty.mkdir()
        for other in (empty, self.root / "absent"):
            result = run(full, other)
            self.assertEqual(result.returncode, EXIT_ERROR, result.stdout + result.stderr)
            self.assertIn(f"no */arcform.yaml found under {other}", result.stderr)

    def test_the_shipped_manifests_agree(self) -> None:
        result = run()
        self.assertEqual(result.returncode, EXIT_OK, result.stdout + result.stderr)
        match = re.search(r"checked (\d+) uv@ step\(s\) across (\d+) manifest\(s\)", result.stdout)
        assert match is not None, result.stdout
        steps, manifests = map(int, match.groups())
        self.assertGreaterEqual(steps, 1, "no uv@ step found in the shipped manifests; this check reads nothing")
        self.assertGreaterEqual(manifests, 25, "fewer manifests found than are shipped")


if __name__ == "__main__":
    unittest.main(verbosity=2)
