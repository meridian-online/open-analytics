#!/usr/bin/env python3
"""Self-test for crosswalk_join.py — proves the runner can fail, and on what.

Every case builds a scratch dataset tree (real Parquet files and real
`datapackage.json` descriptors beside them), runs the runner as a subprocess, and
asserts BOTH the exit status AND the message. Status alone cannot tell a refusal
apart from a crash, which is why the runner distinguishes 1 (the data disagrees
with the declaration) from 2 (the declaration could not be run) and why every case
below pins the number it expects.

The two shapes worth reddening are a coverage figure that has drifted from the data
and a declaration the runner does not implement. Both are covered here, along with
both branches of `compareAs` over a column holding two schemes at once — a case the
fixtures reach deliberately, because the shipped declarations do not.

`--write` mode is covered separately, below the CHECK-mode cases: it is the same
runner measuring the same joins, but writing what it measures into the descriptor
instead of comparing it to one. The case worth reddening there is a written figure
that does not match a fresh, independent measurement of the fixture — see
`test_write_computes_and_persists_coverage_when_absent`.

`cardinality`'s first sentence is covered from both sides, at the bottom: `--write`
must replace it with the one the measured coverage states and keep the explanation
after it, and CHECK must report a first sentence its declared coverage does not state
— and fail on it only under `--strict`.

Not covered, named rather than implied: the multi-field arity mismatch, the
ambiguous-resource branch, and the missing-`x-joins` branch each behave correctly in
the shipped runner but no case here reddens when they are deleted.

No case touches the network: every fixture resource is a relative path next to its
descriptor, so this runs offline and cannot be flaky for a reason that has nothing
to do with the runner. The one download case serves its object from a loopback
server this test starts.
"""

from __future__ import annotations

import hashlib
import http.server
import json
import re
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from typing import Any

RUNNER = Path(__file__).with_name("crosswalk_join.py")

EXIT_OK = 0
EXIT_VIOLATIONS = 1
EXIT_ERROR = 2


def write_parquet(target: Path, select_sql: str) -> None:
    import duckdb

    target.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()
    con.execute(f"COPY ({select_sql}) TO '{target}' (FORMAT parquet)")
    con.close()


def write_package(
    root: Path,
    slug: str,
    *,
    select_sql: str,
    fields: list[dict[str, Any]],
    joins: list[dict[str, Any]] | None = None,
) -> Path:
    """Lay down datasets/<slug>/{<slug>.parquet, datapackage.json} and return the descriptor."""
    package_dir = root / slug
    parquet = package_dir / f"{slug}.parquet"
    write_parquet(parquet, select_sql)

    descriptor: dict[str, Any] = {
        "name": slug,
        "title": slug,
        "resources": [
            {
                "name": slug,
                "format": "parquet",
                "path": parquet.name,
                "schema": {"fields": fields},
            }
        ],
    }
    if joins is not None:
        descriptor["x-joins"] = {"joins": joins}

    path = package_dir / "datapackage.json"
    path.write_text(json.dumps(descriptor, indent=2) + "\n", encoding="utf-8")
    return path


def run_join(datasets_dir: Path, *extra: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(RUNNER), "--datasets-dir", str(datasets_dir), *extra],
        capture_output=True,
        text=True,
        check=False,
    )


# The fixture the cases vary: a text key column holding two schemes, joined to an
# integer column in a sibling package. Two of the three numeric-typed rows have a
# partner; the prefixed row can never have one.
LEFT_SQL = """
SELECT * FROM (VALUES
    ('num', '101'), ('num', '102'), ('num', '999'), ('pre', 'S000000001')
) t(key_type, key)
"""
RIGHT_SQL = "SELECT * FROM (VALUES (101), (102), (777)) t(id)"

LEFT_FIELDS = [
    {"name": "key_type", "type": "string"},
    {"name": "key", "type": "string"},
]
RIGHT_FIELDS = [{"name": "id", "type": "integer"}]


def join_declaration(*, include_coverage: bool = True, **overrides: Any) -> dict[str, Any]:
    declaration: dict[str, Any] = {
        "name": "right",
        "fields": ["key"],
        "reference": {"resource": "right", "fields": ["id"]},
        "compareAs": "text",
        "where": {"field": "key_type", "equals": "num"},
    }
    if include_coverage:
        declaration["coverage"] = {"rows": 3, "matched": 2}
    declaration.update(overrides)
    return declaration


class CrosswalkJoinSelfTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="crosswalk-join-")
        self.addCleanup(self._tmp.cleanup)
        self.datasets = Path(self._tmp.name) / "datasets"
        self.datasets.mkdir(parents=True)
        write_package(self.datasets, "right", select_sql=RIGHT_SQL, fields=RIGHT_FIELDS)

    def lay_left(self, *, include_coverage: bool = True, **overrides: Any) -> None:
        write_package(
            self.datasets,
            "left",
            select_sql=LEFT_SQL,
            fields=LEFT_FIELDS,
            joins=[join_declaration(include_coverage=include_coverage, **overrides)],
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

    # ---------------------------------------------------------------- baseline

    def test_true_declaration_runs_and_passes(self) -> None:
        """A text-to-integer join, filtered by the discriminator, with exact coverage."""
        self.lay_left()
        self.assertOutcome(
            run_join(self.datasets),
            EXIT_OK,
            "left.key (string) = right.id (integer)",
            "declared  rows 3  matched 2",
            "measured  rows 3  matched 2",
            "1 declared join(s) ran",
        )

    # ------------------------------------------------------- the data disagrees

    def test_overstated_match_count_reddens(self) -> None:
        """The defect this exists to catch: a coverage figure better than the data."""
        self.lay_left(coverage={"rows": 3, "matched": 3})
        self.assertOutcome(
            run_join(self.datasets),
            EXIT_VIOLATIONS,
            "declares 3 matched row(s); the join finds 2",
            "FAILED",
        )

    def test_understated_match_count_reddens(self) -> None:
        """Drift in either direction is drift; a stale low figure is not 'safe'."""
        self.lay_left(coverage={"rows": 3, "matched": 1})
        self.assertOutcome(
            run_join(self.datasets),
            EXIT_VIOLATIONS,
            "declares 1 matched row(s); the join finds 2",
        )

    def test_wrong_row_count_reddens(self) -> None:
        self.lay_left(coverage={"rows": 4, "matched": 2})
        self.assertOutcome(
            run_join(self.datasets),
            EXIT_VIOLATIONS,
            "declares 4 row(s) in scope; the published data has 3",
        )

    def test_dropping_the_filter_reddens(self) -> None:
        """Without `where`, the prefixed row is in scope and the declared rows are wrong."""
        self.lay_left(where=None)
        self.assertOutcome(
            run_join(self.datasets),
            EXIT_VIOLATIONS,
            "declares 3 row(s) in scope; the published data has 4",
        )

    def test_text_rendering_spans_a_polymorphic_column(self) -> None:
        """Rendered as text, the whole column joins — the prefixed row simply misses."""
        self.lay_left(where=None, coverage={"rows": 4, "matched": 2})
        self.assertOutcome(
            run_join(self.datasets),
            EXIT_OK,
            "every row; compared as text",
            "measured  rows 4  matched 2",
        )

    def test_exact_comparison_cannot_span_a_polymorphic_column(self) -> None:
        """The pair above and this one are where `compareAs` decides the outcome.

        Same rows, same columns, same coverage — only the declared comparison
        differs. `exact` leaves the engine to reconcile a text column with an
        integer one, which it does by casting the text, and the prefixed value has
        no integer to cast to. The join does not return a wrong answer; it does not
        run at all.

        That separation only appears when a value with no numeric reading reaches
        the comparison. It does NOT appear in the shipped edgar declaration, which
        filters to `key_type = 'cik'` first: flipping that one to `exact` returns
        the same two figures, so `compareAs` is exercised on both branches here
        without being load-bearing as currently declared. It becomes load-bearing
        the moment the filter is dropped or a second scheme reaches the comparison,
        which is why the keyword is declared rather than inferred.
        """
        self.lay_left(where=None, compareAs="exact", coverage={"rows": 4, "matched": 2})
        self.assertOutcome(
            run_join(self.datasets),
            EXIT_ERROR,
            "the join would not execute",
        )

    # ------------------------------------------------- the declaration cannot run

    def test_unimplemented_comparison_refuses_rather_than_passing(self) -> None:
        self.lay_left(compareAs="fuzzy")
        self.assertOutcome(
            run_join(self.datasets),
            EXIT_ERROR,
            "compareAs 'fuzzy' is not a comparison this script performs",
            "refusing to report the join as running",
        )

    def test_unimplemented_where_shape_refuses_rather_than_passing(self) -> None:
        self.lay_left(where={"field": "key_type", "startsWith": "n"})
        self.assertOutcome(
            run_join(self.datasets),
            EXIT_ERROR,
            "`where` must name exactly ['equals', 'field']",
        )

    def test_missing_coverage_refuses(self) -> None:
        """A partial `coverage` dict is malformed and must still refuse."""
        self.lay_left(coverage={"rows": 3})
        self.assertOutcome(
            run_join(self.datasets),
            EXIT_ERROR,
            "`coverage` must declare exactly ['matched', 'rows']",
        )

    def test_absent_coverage_checks_join_runs_and_matches(self) -> None:
        """When `coverage` is absent (measured in the Run's `measure:` step instead),
        CHECK mode still executes the join and passes when rows match."""
        self.lay_left(include_coverage=False, cardinality="partial — measured at build.")
        self.assertOutcome(
            run_join(self.datasets, "--strict"),
            EXIT_OK,
            "measured  rows 3  matched 2",
        )

    def test_absent_coverage_refuses_zero_matches(self) -> None:
        """Without pinned `coverage`, a join that matches zero rows must still fail."""
        self.lay_left(include_coverage=False, where={"field": "key_type", "equals": "pre"})
        self.assertOutcome(
            run_join(self.datasets),
            EXIT_VIOLATIONS,
            "join matched 0 of 1 row(s)",
        )

    def test_absent_coverage_refuses_empty_scope(self) -> None:
        """Without pinned `coverage`, a join with no rows in scope must still fail."""
        self.lay_left(include_coverage=False, where={"field": "key_type", "equals": "missing"})
        self.assertOutcome(
            run_join(self.datasets),
            EXIT_VIOLATIONS,
            "join has no rows in scope",
        )

    def test_impossible_coverage_refuses(self) -> None:
        self.lay_left(coverage={"rows": 3, "matched": 9})
        self.assertOutcome(
            run_join(self.datasets),
            EXIT_ERROR,
            "declares more matched rows (9) than rows (3)",
        )

    def test_unresolvable_reference_refuses(self) -> None:
        self.lay_left(reference={"resource": "nowhere", "fields": ["id"]})
        self.assertOutcome(
            run_join(self.datasets),
            EXIT_ERROR,
            "references resource 'nowhere', which no package declares",
        )

    def test_reference_to_undeclared_field_refuses(self) -> None:
        self.lay_left(reference={"resource": "right", "fields": ["missing"]})
        self.assertOutcome(
            run_join(self.datasets),
            EXIT_ERROR,
            "references right.missing, which that package does not declare",
        )

    def test_local_field_no_resource_declares_refuses(self) -> None:
        self.lay_left(fields=["absent"])
        self.assertOutcome(
            run_join(self.datasets),
            EXIT_ERROR,
            "no resource in this package declares all of ['absent', 'key_type']",
        )

    def test_no_dataset_declares_joins_refuses(self) -> None:
        """Silence is not a pass: a run that asserted nothing must not exit 0."""
        write_package(self.datasets, "left", select_sql=LEFT_SQL, fields=LEFT_FIELDS)
        self.assertOutcome(run_join(self.datasets), EXIT_ERROR, "no dataset declares `x-joins`")

    # -------------------------------------------------------------- write mode

    def read_left_coverage(self) -> dict[str, Any]:
        descriptor = json.loads((self.datasets / "left" / "datapackage.json").read_text(encoding="utf-8"))
        return descriptor["x-joins"]["joins"][0]["coverage"]

    def test_write_computes_and_persists_coverage_when_absent(self) -> None:
        """No `coverage` at all — the shape overrides.json now ships — is legal input.

        The runner still has to measure the fixture correctly: rows=3, matched=2 is
        the same figure `test_true_declaration_runs_and_passes` pins for CHECK mode,
        computed independently here by reading the written file back. A --write that
        wrote the wrong numbers would pass every CHECK-mode case above (nothing
        there exercises --write) and only this assertion would catch it.
        """
        self.lay_left(include_coverage=False)
        self.assertOutcome(
            run_join(self.datasets, "--write"),
            EXIT_OK,
            "coverage written: rows 3  matched 2",
            "wrote measured coverage for 1 declared join(s) into 1 descriptor(s)",
        )
        self.assertEqual(self.read_left_coverage(), {"rows": 3, "matched": 2})

    def test_write_overwrites_a_stale_declared_value(self) -> None:
        """--write does not validate what was there; it replaces it, right or wrong."""
        self.lay_left(coverage={"rows": 999, "matched": 999})
        self.assertOutcome(run_join(self.datasets, "--write"), EXIT_OK, "coverage written: rows 3  matched 2")
        self.assertEqual(self.read_left_coverage(), {"rows": 3, "matched": 2})

    def test_write_still_refuses_an_unimplemented_declaration(self) -> None:
        """Coverage becomes optional in --write; the rest of the declaration is not."""
        self.lay_left(include_coverage=False, compareAs="fuzzy")
        self.assertOutcome(
            run_join(self.datasets, "--write"),
            EXIT_ERROR,
            "compareAs 'fuzzy' is not a comparison this script performs",
        )

    def test_write_reads_a_local_override_instead_of_the_declared_path(self) -> None:
        """The point of `--local`: a package's own `path` still names the OLD object.

        `right`'s declared `path` is the package built in setUp (2 of 3 rows match).
        `--local right=<alt>` points the SAME declaration at a second copy with a
        fourth id (777 -> 778, so the miss becomes a hit) — the written coverage
        must reflect the override, not the declared path, or `--local` does nothing.
        """
        self.lay_left(include_coverage=False)
        alt = self.datasets / "right_alt.parquet"
        write_parquet(alt, "SELECT * FROM (VALUES (101), (102), (999)) t(id)")
        self.assertOutcome(
            run_join(self.datasets, "--write", "--local", f"right={alt}"),
            EXIT_OK,
            "coverage written: rows 3  matched 3",
        )
        self.assertEqual(self.read_left_coverage(), {"rows": 3, "matched": 3})

    def test_malformed_local_override_refuses(self) -> None:
        self.lay_left(include_coverage=False)
        self.assertOutcome(
            run_join(self.datasets, "--write", "--local", "right-no-equals-sign"),
            EXIT_ERROR,
            "--local expects NAME=PATH",
        )

    # ------------------------------------------- measuring beside the file it read

    def stage_left(self, **changes: Any) -> Path:
        """A copy of the left descriptor somewhere other than where it is published."""
        document = json.loads((self.datasets / "left" / "datapackage.json").read_text(encoding="utf-8"))
        document.update(changes)
        staged = self.datasets.parent / "stage" / "described.json"
        staged.parent.mkdir(parents=True, exist_ok=True)
        staged.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
        return staged

    def test_write_with_out_leaves_the_descriptor_it_read_untouched(self) -> None:
        """A measuring step that writes back into its input makes the step that produced
        that input stale on every run, which is the re-run this option exists to end."""
        self.lay_left(include_coverage=False)
        published = self.datasets / "left" / "datapackage.json"
        before = published.read_bytes()
        measured = self.datasets.parent / "stage" / "measured.json"
        measured.parent.mkdir(parents=True)
        self.assertOutcome(
            run_join(self.datasets, "--write", "--package", "left", "--out", str(measured)),
            EXIT_OK,
            "coverage written: rows 3  matched 2",
            f"wrote {measured}",
        )
        self.assertEqual(published.read_bytes(), before, "--out still rewrote the descriptor it read")
        written = json.loads(measured.read_text(encoding="utf-8"))
        self.assertEqual(written["x-joins"]["joins"][0]["coverage"], {"rows": 3, "matched": 2})

    def test_write_reads_the_staged_descriptor_in_place_of_the_published_one(self) -> None:
        self.lay_left(coverage={"rows": 999, "matched": 999})
        staged = self.stage_left(title="staged")
        measured = self.datasets.parent / "stage" / "measured.json"
        left_parquet = self.datasets / "left" / "left.parquet"
        self.assertOutcome(
            run_join(
                self.datasets,
                "--write",
                "--package",
                "left",
                "--descriptor",
                f"left={staged}",
                "--local",
                f"left={left_parquet}",
                "--out",
                str(measured),
            ),
            EXIT_OK,
            "coverage written: rows 3  matched 2",
        )
        written = json.loads(measured.read_text(encoding="utf-8"))
        self.assertEqual(written["title"], "staged", "the published descriptor was read, not the staged one")
        self.assertEqual(written["x-joins"]["joins"][0]["coverage"], {"rows": 3, "matched": 2})
        self.assertEqual(self.read_left_coverage(), {"rows": 999, "matched": 999})

    def test_out_refuses_when_more_than_one_descriptor_would_be_written(self) -> None:
        self.lay_left(include_coverage=False)
        write_package(
            self.datasets,
            "left2",
            select_sql=LEFT_SQL,
            fields=LEFT_FIELDS,
            joins=[join_declaration(include_coverage=False)],
        )
        self.assertOutcome(
            run_join(self.datasets, "--write", "--out", str(self.datasets.parent / "measured.json")),
            EXIT_ERROR,
            "--out names one file but more than one descriptor declares joins",
        )

    def test_out_without_write_refuses(self) -> None:
        self.lay_left()
        self.assertOutcome(
            run_join(self.datasets, "--out", str(self.datasets.parent / "measured.json")),
            EXIT_ERROR,
            "--out only means something with --write",
        )

    def test_descriptor_override_naming_no_dataset_refuses(self) -> None:
        self.lay_left()
        self.assertOutcome(
            run_join(self.datasets, "--write", "--descriptor", "absent=/nowhere.json"),
            EXIT_ERROR,
            "--descriptor names no dataset 'absent'",
        )

    # ----------------------------------------------------- the cardinality clause

    def read_left_cardinality(self) -> str:
        descriptor = json.loads((self.datasets / "left" / "datapackage.json").read_text(encoding="utf-8"))
        return descriptor["x-joins"]["joins"][0]["cardinality"]

    def test_write_replaces_a_stale_clause_and_keeps_the_explanation(self) -> None:
        """The shipped defect, inverted: prose says complete, the fixture measures 2 of 3.

        The first sentence names a file, so the full stop inside `left.parquet` must not
        be read as the end of it — or half of the stale sentence survives the rewrite.
        """
        self.lay_left(
            include_coverage=False,
            cardinality="complete — every row of `left.parquet` matches. The key is rendered as text. Kept.",
        )
        self.assertOutcome(
            run_join(self.datasets, "--write"),
            EXIT_OK,
            "cardinality written: partial — 2 of 3 rows match.",
        )
        self.assertEqual(
            self.read_left_cardinality(),
            "partial — 2 of 3 rows match. The key is rendered as text. Kept.",
        )

    def test_write_states_complete_coverage_over_a_partial_clause(self) -> None:
        """The gleif shape: prose says a remainder misses, and every row matches.

        The clause after the semicolon is part of the first sentence, so it goes with
        it — keeping it would leave "the remainder" beside a coverage with none.
        """
        self.lay_left(
            include_coverage=False,
            cardinality="partial — most rows match; the remainder carry a key the right side lacks. Kept.",
        )
        alt = self.datasets / "right_alt.parquet"
        write_parquet(alt, "SELECT * FROM (VALUES (101), (102), (999)) t(id)")
        self.assertOutcome(run_join(self.datasets, "--write", "--local", f"right={alt}"), EXIT_OK)
        self.assertEqual(self.read_left_cardinality(), "complete — all 3 rows match. Kept.")

    def test_write_adds_a_clause_where_none_was_declared(self) -> None:
        self.lay_left(include_coverage=False)
        self.assertOutcome(run_join(self.datasets, "--write"), EXIT_OK)
        self.assertEqual(self.read_left_cardinality(), "partial — 2 of 3 rows match.")

    def test_write_states_a_join_with_no_rows_in_scope_as_empty(self) -> None:
        """0 of 0 is not "complete — all 0 rows match"."""
        self.lay_left(include_coverage=False, where={"field": "key_type", "equals": "absent"})
        self.assertOutcome(run_join(self.datasets, "--write"), EXIT_OK)
        self.assertEqual(self.read_left_cardinality(), "empty — the join applies to no rows.")

    def test_write_states_a_single_matched_row_in_the_singular(self) -> None:
        self.lay_left(include_coverage=False, where={"field": "key", "equals": "101"})
        self.assertOutcome(run_join(self.datasets, "--write"), EXIT_OK)
        self.assertEqual(self.read_left_cardinality(), "complete — the one row matches.")

    def test_what_write_produces_passes_check_under_strict(self) -> None:
        """--write then CHECK --strict over the same bytes: the writer satisfies its own check."""
        self.lay_left(include_coverage=False, cardinality="partial — most rows match. Kept.")
        self.assertOutcome(run_join(self.datasets, "--write"), EXIT_OK)
        result = run_join(self.datasets, "--strict")
        self.assertOutcome(result, EXIT_OK, "1 declared join(s) ran")
        self.assertNotIn("does not open with", result.stdout)

    def test_check_reports_a_clause_its_coverage_does_not_state(self) -> None:
        """Coverage agrees with the data; the prose beside it does not agree with the coverage."""
        self.lay_left(cardinality="complete — all 3 rows match. Kept.")
        result = run_join(self.datasets)
        self.assertOutcome(
            result,
            EXIT_OK,
            "1 join(s) whose cardinality does not open with the sentence its coverage states",
            "right: cardinality opens 'complete — all 3 rows match.'; its coverage of 2 of 3 row(s) "
            "states 'partial — 2 of 3 rows match.'",
            "not failed without --strict",
        )
        self.assertIn("right: cardinality opens", result.stdout)

    def test_strict_fails_on_a_clause_its_coverage_does_not_state(self) -> None:
        self.lay_left(cardinality="complete — all 3 rows match. Kept.")
        self.assertOutcome(
            run_join(self.datasets, "--strict"),
            EXIT_VIOLATIONS,
            "right: cardinality opens 'complete — all 3 rows match.'",
            "FAILED under --strict — 1 cardinality clause(s) do not open with the sentence their coverage states",
        )

    def test_strict_passes_a_clause_its_coverage_states(self) -> None:
        """A check that reported every clause would pass the two cases above; not this one."""
        self.lay_left(cardinality="partial — 2 of 3 rows match. Kept.")
        result = run_join(self.datasets, "--strict")
        self.assertOutcome(result, EXIT_OK, "cardinality opens  partial — 2 of 3 rows match.")
        self.assertNotIn("does not open with", result.stdout)

    def test_strict_passes_a_join_that_declares_no_clause(self) -> None:
        """No `cardinality` claims nothing, so there is nothing for it to disagree with."""
        self.lay_left()
        result = run_join(self.datasets, "--strict")
        self.assertOutcome(result, EXIT_OK, "1 declared join(s) ran")
        self.assertNotIn("does not open with", result.stdout)

    def test_non_string_cardinality_refuses(self) -> None:
        self.lay_left(cardinality=["partial"])
        self.assertOutcome(run_join(self.datasets), EXIT_ERROR, "`cardinality` must be a string; got list")


    # ------------------------------------------- what coverage was measured on

    def right_hash(self) -> str:
        return "sha256:" + hashlib.sha256((self.datasets / "right" / "right.parquet").read_bytes()).hexdigest()

    def declare_right_hash(self, value: str) -> None:
        path = self.datasets / "right" / "datapackage.json"
        descriptor = json.loads(path.read_text(encoding="utf-8"))
        descriptor["resources"][0]["hash"] = value
        path.write_text(json.dumps(descriptor, indent=2) + "\n", encoding="utf-8")

    def test_write_records_the_hash_of_the_referenced_bytes(self) -> None:
        """The hash is of the file measured, computed independently here."""
        self.lay_left(include_coverage=False)
        self.assertOutcome(run_join(self.datasets, "--write"), EXIT_OK, f"measured against right {self.right_hash()}")
        descriptor = json.loads((self.datasets / "left" / "datapackage.json").read_text(encoding="utf-8"))
        self.assertEqual(descriptor["x-joins"]["joins"][0]["measuredAgainst"], self.right_hash())

    def test_coverage_measured_on_the_served_object_is_still_held_to_it(self) -> None:
        """Pinned and unchanged: the referenced object is the one measured, so drift fails."""
        self.declare_right_hash(self.right_hash())
        self.lay_left(coverage={"rows": 3, "matched": 3}, measuredAgainst=self.right_hash())
        self.assertOutcome(run_join(self.datasets), EXIT_VIOLATIONS, "declares 3 matched row(s); the join finds 2")

    def test_coverage_measured_on_a_republished_object_is_due_not_failed(self) -> None:
        """The referenced package now declares another object: report, do not measure."""
        older = "sha256:" + "0" * 64
        self.declare_right_hash(self.right_hash())
        self.lay_left(coverage={"rows": 3, "matched": 3}, measuredAgainst=older)
        result = run_join(self.datasets)
        self.assertOutcome(
            result,
            EXIT_OK,
            "1 join(s) due a rebuild",
            f"right: measured against right {older}; right has since been republished as {self.right_hash()}",
            "0 declared join(s) ran against the published bytes and covered what they claim; 1 due a rebuild",
        )
        self.assertNotIn("measured  rows", result.stdout)

    def test_a_republished_object_still_reports_a_misstated_clause(self) -> None:
        """Not measuring the join does not excuse a clause its own coverage contradicts."""
        self.declare_right_hash(self.right_hash())
        self.lay_left(measuredAgainst="sha256:" + "0" * 64, cardinality="complete — all 3 rows match.")
        self.assertOutcome(run_join(self.datasets, "--strict"), EXIT_VIOLATIONS, "cardinality opens 'complete")

    def test_without_a_referenced_hash_the_join_is_measured(self) -> None:
        """No declared hash to compare against: fall back to measuring what is served."""
        self.lay_left(coverage={"rows": 3, "matched": 3}, measuredAgainst="sha256:" + "0" * 64)
        self.assertOutcome(run_join(self.datasets), EXIT_VIOLATIONS, "declares 3 matched row(s); the join finds 2")

    def test_write_refuses_to_download_a_scheme_it_cannot_fetch(self) -> None:
        """Refused before any read, so this case touches no network."""
        path = self.datasets / "right" / "datapackage.json"
        descriptor = json.loads(path.read_text(encoding="utf-8"))
        descriptor["resources"][0]["path"] = "s3://bucket/right.parquet"
        path.write_text(json.dumps(descriptor, indent=2) + "\n", encoding="utf-8")
        self.lay_left(include_coverage=False)
        self.assertOutcome(
            run_join(self.datasets, "--write"),
            EXIT_ERROR,
            "cannot download s3://bucket/right.parquet to hash it: only http(s) objects are downloaded",
        )

    def test_write_downloads_with_the_meridian_user_agent(self) -> None:
        """openlake refuses Python's default User-Agent with 403, so WRITE must send its own."""
        body = (self.datasets / "right" / "right.parquet").read_bytes()
        agents: list[str] = []

        class Lake(http.server.BaseHTTPRequestHandler):
            def do_GET(self) -> None:  # noqa: N802 - the name http.server dispatches on
                agent = self.headers.get("User-Agent", "")
                agents.append(agent)
                if not agent.startswith("Meridian Protocol"):
                    self.send_error(403)
                    return
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args: Any) -> None:
                pass

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Lake)
        self.addCleanup(server.server_close)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)

        path = self.datasets / "right" / "datapackage.json"
        descriptor = json.loads(path.read_text(encoding="utf-8"))
        descriptor["resources"][0]["path"] = f"http://127.0.0.1:{server.server_port}/right.parquet"
        path.write_text(json.dumps(descriptor, indent=2) + "\n", encoding="utf-8")
        self.lay_left(include_coverage=False)
        self.assertOutcome(
            run_join(self.datasets, "--write"), EXIT_OK, "coverage written: rows 3  matched 2", self.right_hash()
        )
        self.assertEqual(agents, ["Meridian Protocol (open-analytics; research@meridian.online)"])

    def test_malformed_measured_against_refuses(self) -> None:
        self.lay_left(measuredAgainst="3dc65776711ebb9a")
        self.assertOutcome(run_join(self.datasets), EXIT_ERROR, "`measuredAgainst` must be 'sha256:'")

    # ------------------------------------------------- descriptors from the lake

    def lake_bundle(self, *slugs: str, **changes: Any) -> Path:
        """A lake bundle (table name to descriptor) holding each slug's descriptor, with an
        absolute resource path, as the lake's are; the committed copies are then removed."""
        bundle: dict[str, Any] = {}
        for slug in slugs:
            path = self.datasets / slug / "datapackage.json"
            document = json.loads(path.read_text(encoding="utf-8"))
            resource = document["resources"][0]
            resource["path"] = str((path.parent / resource["path"]).resolve())
            document.update(changes.get(slug, {}))
            bundle[f"lake.{slug}"] = document
        for slug in slugs:
            (self.datasets / slug / "datapackage.json").unlink()
        out = self.datasets.parent / "lake_descriptors.json"
        out.write_text(json.dumps(bundle, indent=2) + "\n", encoding="utf-8")
        return out

    def test_lake_bundle_resolves_siblings_with_no_descriptor_committed(self) -> None:
        """No `datapackage.json` under --datasets-dir at all: the reference resolves through
        the bundle, and this package's own descriptor is the staged one."""
        self.lay_left(include_coverage=False)
        staged = self.stage_left()
        bundle = self.lake_bundle("right", "left")
        self.assertEqual(sorted(self.datasets.glob("*/datapackage.json")), [])
        measured = self.datasets.parent / "stage" / "measured.json"
        self.assertOutcome(
            run_join(
                self.datasets,
                "--lake-bundle",
                str(bundle),
                "--write",
                "--package",
                "left",
                "--descriptor",
                f"left={staged}",
                "--local",
                f"left={self.datasets / 'left' / 'left.parquet'}",
                "--out",
                str(measured),
            ),
            EXIT_OK,
            "coverage written: rows 3  matched 2",
        )
        written = json.loads(measured.read_text(encoding="utf-8"))
        self.assertEqual(written["x-joins"]["joins"][0]["coverage"], {"rows": 3, "matched": 2})

    def test_lake_bundle_accepts_the_measured_packages_own_slug_on_its_first_publish(self) -> None:
        """The bundle holds only the referenced table: the staged descriptor is the only one
        of `left`, because the lake does not hold it yet."""
        self.lay_left(include_coverage=False)
        staged = self.stage_left()
        bundle = self.lake_bundle("right")
        (self.datasets / "left" / "datapackage.json").unlink()
        measured = self.datasets.parent / "stage" / "measured.json"
        self.assertOutcome(
            run_join(
                self.datasets, "--lake-bundle", str(bundle), "--write", "--package", "left",
                "--descriptor", f"left={staged}",
                "--local", f"left={self.datasets / 'left' / 'left.parquet'}",
                "--out", str(measured),
            ),
            EXIT_OK,
            "coverage written: rows 3  matched 2",
        )
        written = json.loads(measured.read_text(encoding="utf-8"))
        self.assertEqual(written["x-joins"]["joins"][0]["coverage"], {"rows": 3, "matched": 2})

    def test_lake_bundle_refuses_an_unknown_slug_that_package_does_not_name(self) -> None:
        """First-publish leniency is for the measured package only, not any slug."""
        self.lay_left(include_coverage=False)
        staged = self.stage_left()
        bundle = self.lake_bundle("right")
        self.assertOutcome(
            run_join(
                self.datasets, "--lake-bundle", str(bundle), "--write", "--package", "right",
                "--descriptor", f"left={staged}",
            ),
            EXIT_ERROR,
            "--descriptor names no dataset 'left'",
        )

    def test_lake_bundle_refuses_a_descriptor_slug_it_does_not_hold(self) -> None:
        """A misspelt slug must not leave `--package` measuring the lake's copy."""
        self.lay_left(include_coverage=False)
        staged = self.stage_left()
        bundle = self.lake_bundle("right", "left")
        self.assertOutcome(
            run_join(
                self.datasets, "--lake-bundle", str(bundle), "--write", "--package", "left",
                "--descriptor", f"lfet={staged}",
            ),
            EXIT_ERROR,
            "--descriptor names no dataset 'lfet'",
        )

    def test_lake_bundle_staged_descriptor_replaces_the_lake_copy(self) -> None:
        self.lay_left(coverage={"rows": 999, "matched": 999})
        staged = self.stage_left(title="staged")
        bundle = self.lake_bundle("right", "left", left={"title": "lake"})
        measured = self.datasets.parent / "stage" / "measured.json"
        self.assertOutcome(
            run_join(
                self.datasets,
                "--lake-bundle",
                str(bundle),
                "--write",
                "--package",
                "left",
                "--descriptor",
                f"left={staged}",
                "--local",
                f"left={self.datasets / 'left' / 'left.parquet'}",
                "--out",
                str(measured),
            ),
            EXIT_OK,
            "coverage written: rows 3  matched 2",
        )
        written = json.loads(measured.read_text(encoding="utf-8"))
        self.assertEqual(written["title"], "staged", "the lake's copy was read, not the staged one")

    def test_lake_bundle_checks_against_the_lake_copies(self) -> None:
        """CHECK mode over a bundle alone: the same verdict as over committed descriptors."""
        self.lay_left(coverage={"rows": 3, "matched": 1})
        bundle = self.lake_bundle("right", "left")
        self.assertOutcome(
            run_join(self.datasets, "--lake-bundle", str(bundle)),
            EXIT_VIOLATIONS,
            "descriptor declares 1 matched row(s); the join finds 2",
        )

    def test_lake_bundle_refuses_a_descriptor_with_no_package_name(self) -> None:
        bundle = self.lake_bundle("right", right={"name": ""})
        self.assertOutcome(
            run_join(self.datasets, "--lake-bundle", str(bundle)),
            EXIT_ERROR,
            "lake.right's descriptor declares no usable package `name`",
        )

    def test_lake_bundle_refuses_two_descriptors_of_one_package(self) -> None:
        self.lay_left()
        bundle = self.lake_bundle("right", "left", left={"name": "right"})
        self.assertOutcome(
            run_join(self.datasets, "--lake-bundle", str(bundle)),
            EXIT_ERROR,
            "more than one descriptor declares package 'right'",
        )


class ShippedJoinLinks(unittest.TestCase):
    """Each shipped join's `package` link is the address the site serves the referenced
    table's descriptor at, and names the table the join's `reference.resource` resolves
    to. The repository commits no descriptor, so a link into it would 404."""

    LINK = re.compile(r"^https://meridian\.online/datasets/([a-z0-9_]+)/([a-z0-9_]+)/datapackage\.json$")

    def test_every_shipped_join_links_the_site_address_of_the_table_it_references(self) -> None:
        datasets = RUNNER.resolve().parents[2]
        # table name -> the slug of the Protocol whose publish step names it
        owner = {
            table: manifest.parent.name
            for manifest in datasets.glob("*/arcform.yaml")
            for table in re.findall(r"^\s+- table: (\S+)\s*$", manifest.read_text(encoding="utf-8"), re.M)
        }
        self.assertIn("census.naics_2022", owner, "the manifests were not read")
        seen = 0
        for overrides in sorted(datasets.glob("*/descriptor.overrides.json")):
            joins = (json.loads(overrides.read_text(encoding="utf-8")).get("x-joins") or {}).get("joins") or []
            for join in joins:
                seen += 1
                label = f"{overrides.parent.name} join {join.get('name')!r}"
                match = self.LINK.match(join.get("package", ""))
                self.assertIsNotNone(match, f"{label}: package {join.get('package')!r} is not a site descriptor address")
                table = f"{match.group(1)}.{match.group(2)}"
                self.assertIn(table, owner, f"{label}: no Protocol publishes {table}")
                self.assertEqual(
                    owner[table], join["reference"]["resource"],
                    f"{label}: links {table} but references resource {join['reference']['resource']!r}",
                )
        self.assertEqual(
            seen, 6,
            "the shipped joins are edgar_gleif's two, submissions' two, schedule_b's one and naics_2017_to_2022's one",
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
