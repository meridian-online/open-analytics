#!/usr/bin/env python3
# /// script
# requires-python = "==3.12.*"
# dependencies = ["pyyaml==6.0.3"]
# ///
"""A Protocol that can reach a fixed point declares each file it writes once.

arcform marks a step stale when a file the step produced no longer hashes to what the
step wrote. When two steps declare the same path, the later one rewrites the earlier
one's output on every run, the earlier step reads as stale on the next, and so does
everything downstream of it: the run re-does work that nothing asked it to redo and a
publish is never a no-op. `edgar_gleif` did exactly this — `stamp_descriptor` rewrote
the Parquet `export_edgar_gleif` wrote, and `describe`, `derive_join_coverage` and
`stamp_descriptor` all wrote `datapackage.json` — until each file was given one writer.

The paths a step writes are read from the manifest as a document: a step's
`produces:` list, the `produces:` list inside an operator's `with:` block (where `uv@1`
keeps it), the `dest:`, `out:`, `descriptor_out:`, `all:` and `dates:` of that block, and the
destinations of a `run_protocol@1` step's `outputs:` mapping (the parent paths the child's
files are handed back to). A manifest that lists a path in a comment declares nothing.

Every dataset Protocol is held to this: since each stamps with a second
`parquet_export@1` to the published path, none rewrites the file its export wrote. So is
every child Protocol one folder inside one, which exports each file once and stamps none.

Nothing here touches the network, and the shipped manifests are only read.
"""

from __future__ import annotations

import textwrap
import unittest
from pathlib import Path
from typing import Any

import yaml

from protocol_steps import every_step, is_block

DATASETS = Path(__file__).resolve().parent.parent / "datasets"

# Every dataset Protocol, and every child Protocol in a subfolder of one (`naics/code_list`):
# each file it writes has one writer. A child's run workspace under build/ holds copies.
ONE_WRITER = tuple(
    sorted(
        p.parent.relative_to(DATASETS).as_posix()
        for pattern in ("*/arcform.yaml", "*/*/arcform.yaml")
        for p in DATASETS.glob(pattern)
        if "build" not in p.relative_to(DATASETS).parts
    )
)

# The `with:` keys that name a file an operator writes.
WRITTEN_BY_OPERATOR = ("dest", "out", "descriptor_out", "all", "dates")


def _declared_writer_entries(manifest: dict[str, Any]) -> dict[str, list[tuple[str, int | None]]]:
    """path -> (step_name, conditional_block_id_or_None) for each writer, in run order."""
    writers: dict[str, list[tuple[str, int | None]]] = {}
    block_id = 0
    current_cond_block: int | None = None
    for step, block_name in every_step(manifest):
        if block_name is None:
            current_cond_block = None
            if is_block(step):
                block_id += 1
                only_if = step.get("only_if")
                if isinstance(only_if, str) and only_if.strip():
                    current_cond_block = block_id
                continue
        name = str(step.get("name"))
        cond_block = current_cond_block if block_name is not None else None
        with_block = step.get("with") or {}
        # `produces:` sits on the step for `sql:` and `command:` steps, and inside `with:`
        # for `uv@1` — the stamp step's own declaration is the second kind.
        paths = [str(path) for path in step.get("produces") or []]
        paths += [str(path) for path in with_block.get("produces") or []]
        for key in WRITTEN_BY_OPERATOR:
            if isinstance(with_block.get(key), str):
                paths.append(with_block[key])
        # `run_protocol@1` maps each child output to the parent path it is handed back to.
        outputs = with_block.get("outputs")
        if isinstance(outputs, dict):
            paths += [str(dest) for dest in outputs.values()]
        for path in dict.fromkeys(paths):
            writers.setdefault(path, []).append((name, cond_block))
    return writers


def declared_writers(manifest: dict[str, Any]) -> dict[str, list[str]]:
    """path -> the steps that declare they write it, in run order."""
    return {
        path: [name for name, _ in entries]
        for path, entries in _declared_writer_entries(manifest).items()
    }


def shared_paths(manifest: dict[str, Any]) -> dict[str, list[str]]:
    """Paths written by more than one step that can both run in one run.

    Two blocks with `only_if:` conditions may write one file (arc refuses at run time
    if both say yes), provided every writer of that path sits in a distinct conditional
    block. Any other second writer is flagged.
    """
    found: dict[str, list[str]] = {}
    for path, entries in _declared_writer_entries(manifest).items():
        if len(entries) <= 1:
            continue
        blocks = [cond_block for _, cond_block in entries]
        if all(b is not None for b in blocks) and len(set(blocks)) == len(blocks):
            continue
        found[path] = [name for name, _ in entries]
    return found


class OneWriterPerFile(unittest.TestCase):
    def test_the_restructured_manifests_declare_each_file_once(self) -> None:
        # A glob that found nothing would pass the loop below without reading a manifest.
        self.assertGreaterEqual(len(ONE_WRITER), 15, "fewer dataset Protocols found than are published")
        for slug in ONE_WRITER:
            manifest = yaml.safe_load((DATASETS / slug / "arcform.yaml").read_text(encoding="utf-8"))
            self.assertEqual(
                shared_paths(manifest),
                {},
                f"{slug}: a path declared by more than one step makes the earlier writer stale on every run",
            )

    def test_the_manifests_are_read_not_skimmed(self) -> None:
        """Both ends of the publish are declared, once each, by the step that ends it."""
        manifest = yaml.safe_load((DATASETS / "edgar_gleif" / "arcform.yaml").read_text(encoding="utf-8"))
        writers = declared_writers(manifest)
        self.assertEqual(writers["build/edgar_gleif.parquet"], ["stamp_descriptor"])
        self.assertEqual(writers["build/datapackage.json"], ["stamp_descriptor"])

    # ------------------------------------------------- the check can fail, and on what

    def scratch(self, body: str) -> dict[str, Any]:
        return yaml.safe_load(textwrap.dedent(body))

    def test_a_step_rewriting_an_earlier_steps_operator_output_is_named(self) -> None:
        manifest = self.scratch(
            """
            steps:
              - name: export
                op: parquet_export@1
                with: {dest: build/x.parquet}
              - name: stamp
                op: uv@1
                with: {produces: [build/x.parquet]}
            """
        )
        self.assertEqual(shared_paths(manifest), {"build/x.parquet": ["export", "stamp"]})

    def test_a_child_protocols_output_handed_back_onto_another_steps_file_is_named(self) -> None:
        manifest = self.scratch(
            """
            steps:
              - name: fetch
                op: http_fetch@1
                with: {url: https://example.org/x.parquet, out: build/x.parquet}
              - name: child
                op: run_protocol@1
                with:
                  protocol: ../other/child
                  outputs: {build/out.parquet: build/x.parquet}
            """
        )
        self.assertEqual(shared_paths(manifest), {"build/x.parquet": ["fetch", "child"]})

    def test_the_child_protocols_are_read(self) -> None:
        """The glob reaches the child Protocols, and a caller's hand-back is declared."""
        self.assertIn("naics/code_list", ONE_WRITER)
        self.assertIn("hts/outline", ONE_WRITER)
        manifest = yaml.safe_load((DATASETS / "schedule_b" / "arcform.yaml").read_text(encoding="utf-8"))
        writers = declared_writers(manifest)
        self.assertEqual(writers["build/hts_levels.parquet"], ["outline"])

    def test_two_steps_producing_one_file_are_named(self) -> None:
        manifest = self.scratch(
            """
            steps:
              - name: describe
                op: datapackage_describe@1
                with: {out: datapackage.json}
              - name: derive
                op: uv@1
                with: {produces: [datapackage.json]}
              - name: stamp
                op: uv@1
                with: {produces: [datapackage.json]}
            """
        )
        self.assertEqual(shared_paths(manifest), {"datapackage.json": ["describe", "derive", "stamp"]})

    def test_a_path_that_appears_only_in_a_comment_declares_nothing(self) -> None:
        manifest = self.scratch(
            """
            steps:
              - name: export
                op: parquet_export@1
                with: {dest: build/x.parquet}
              # - name: stamp
              #   produces: [build/x.parquet]
            """
        )
        self.assertEqual(shared_paths(manifest), {})

    def test_the_manifest_as_it_was_before_the_restructure_is_refused(self) -> None:
        """The defect, as it was: the stamp declared the export's file and describe's file."""
        manifest = self.scratch(
            """
            steps:
              - name: export_edgar_gleif
                op: parquet_export@1
                with: {dest: build/edgar_gleif.parquet}
              - name: describe
                op: datapackage_describe@1
                with: {parquet: build/edgar_gleif.parquet, out: datapackage.json}
              - name: derive_join_coverage
                op: uv@1
                with: {produces: [datapackage.json]}
              - name: stamp_descriptor
                op: uv@1
                with: {produces: [build/edgar_gleif.parquet, datapackage.json]}
            """
        )
        self.assertEqual(
            shared_paths(manifest),
            {
                "build/edgar_gleif.parquet": ["export_edgar_gleif", "stamp_descriptor"],
                "datapackage.json": ["describe", "derive_join_coverage", "stamp_descriptor"],
            },
        )

    def test_a_step_inside_a_block_colliding_with_a_top_level_step_is_named(self) -> None:
        manifest = self.scratch(
            """
            steps:
              - name: fetch
                op: http_fetch@1
                with: {url: https://example.org/x.csv, out: build/x.csv}
              - name: maybe_fetch
                only_if: "SELECT true"
                steps:
                  - name: inner_fetch
                    op: http_fetch@1
                    with: {url: https://example.org/x.csv, out: build/x.csv}
            """
        )
        self.assertEqual(shared_paths(manifest), {"build/x.csv": ["fetch", "inner_fetch"]})

    def test_two_steps_inside_the_same_conditional_block_writing_one_file_are_named(self) -> None:
        manifest = self.scratch(
            """
            steps:
              - name: maybe
                only_if: "SELECT true"
                steps:
                  - name: export
                    op: parquet_export@1
                    with: {dest: build/x.parquet}
                  - name: stamp
                    op: uv@1
                    with: {produces: [build/x.parquet]}
            """
        )
        self.assertEqual(shared_paths(manifest), {"build/x.parquet": ["export", "stamp"]})

    def test_two_blocks_with_opposite_conditions_may_write_one_file(self) -> None:
        manifest = self.scratch(
            """
            steps:
              - name: from_api
                only_if: "SELECT use_api"
                steps:
                  - name: fetch_api
                    op: http_fetch@1
                    with: {url: https://example.org/x.csv, out: build/x.csv}
              - name: from_archive
                only_if: "SELECT NOT use_api"
                steps:
                  - name: fetch_archive
                    op: http_fetch@1
                    with: {url: https://example.org/archive.csv, out: build/x.csv}
            """
        )
        self.assertEqual(declared_writers(manifest), {"build/x.csv": ["fetch_api", "fetch_archive"]})
        self.assertEqual(shared_paths(manifest), {})

    def test_two_unconditional_blocks_writing_one_file_are_named(self) -> None:
        manifest = self.scratch(
            """
            steps:
              - name: first_list
                for_each: {values: [a], key: k}
                steps:
                  - name: write_a
                    op: uv@1
                    with: {produces: [build/x.csv]}
              - name: second_list
                for_each: {values: [b], key: k}
                steps:
                  - name: write_b
                    op: uv@1
                    with: {produces: [build/x.csv]}
            """
        )
        self.assertEqual(shared_paths(manifest), {"build/x.csv": ["write_a", "write_b"]})

    def test_a_conditional_and_unconditional_block_writing_one_file_are_named(self) -> None:
        manifest = self.scratch(
            """
            steps:
              - name: maybe
                only_if: "SELECT true"
                steps:
                  - name: write_a
                    op: uv@1
                    with: {produces: [build/x.csv]}
              - name: loop
                for_each: {values: [b], key: k}
                steps:
                  - name: write_b
                    op: uv@1
                    with: {produces: [build/x.csv]}
            """
        )
        self.assertEqual(shared_paths(manifest), {"build/x.csv": ["write_a", "write_b"]})


if __name__ == "__main__":
    unittest.main(verbosity=2)
