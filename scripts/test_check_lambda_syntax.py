#!/usr/bin/env python3
"""Self-test for check_lambda_syntax.py: proves the check can fail, and on what.

Every case builds a scratch tree of `.sql` files, runs the checker as a subprocess and
asserts both the exit status and the message. The planted case copies a real shipped
model and adds the statement `datasets/edgar_gleif/models/load.sql` once carried, so
the red result is on the shape a regression would take, not on a toy file.

A rule this suite does not cover: make `findings()` return `[]`, rerun
`test_the_planted_statement_reddens`, and it fails.
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

CHECKER = Path(__file__).with_name("check_lambda_syntax.py")
REPO = CHECKER.resolve().parent.parent
SHIPPED_MODEL = REPO / "datasets" / "edgar_gleif" / "models" / "load.sql"
PLANTED = "SET lambda_syntax='ENABLE_SINGLE_ARROW';"

EXIT_OK = 0
EXIT_FOUND = 1
EXIT_ERROR = 2


def run_check(*roots: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(CHECKER), *map(str, roots)],
        capture_output=True,
        text=True,
        check=False,
    )


class CheckLambdaSyntax(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.models = self.root / "datasets" / "some_protocol" / "models"
        self.models.mkdir(parents=True)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def write(self, name: str, sql: str) -> Path:
        path = self.models / name
        path.write_text(sql, encoding="utf-8")
        return path

    def assertOutcome(
        self, result: subprocess.CompletedProcess[str], status: int, needle: str
    ) -> None:
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, status, output)
        self.assertIn(needle, output)

    def test_the_shipped_tree_is_clean(self) -> None:
        result = run_check()
        self.assertOutcome(result, EXIT_OK, "no SQL file sets lambda_syntax")
        read = int(result.stdout.split()[1])
        self.assertGreater(read, 100, "the default roots read far fewer SQL files than ship")

    def test_the_shipped_model_passes_unplanted(self) -> None:
        self.write("load.sql", SHIPPED_MODEL.read_text(encoding="utf-8"))
        self.assertOutcome(run_check(self.root), EXIT_OK, "read 1 SQL file")

    def test_the_planted_statement_reddens(self) -> None:
        shipped = SHIPPED_MODEL.read_text(encoding="utf-8")
        path = self.write("load.sql", f"{PLANTED}\n{shipped}")
        result = run_check(self.root)
        self.assertOutcome(result, EXIT_FOUND, f"{path}:1: {PLANTED}")

    def test_each_spelling_of_the_statement_reddens(self) -> None:
        spellings = [
            ("set lambda_syntax = 'ENABLE_SINGLE_ARROW';", 1),
            ("SET GLOBAL lambda_syntax TO 'ENABLE_SINGLE_ARROW';", 1),
            ("SET SESSION \"lambda_syntax\" = 'DEFAULT';", 1),
            ("RESET lambda_syntax;", 1),
            ("PRAGMA lambda_syntax = 'ENABLE_SINGLE_ARROW';", 1),
            ("SELECT 1;\n  SET\n    lambda_syntax='ENABLE_SINGLE_ARROW';", 2),
        ]
        for spelling, line in spellings:
            with self.subTest(spelling=spelling):
                path = self.write("load.sql", spelling)
                self.assertOutcome(run_check(self.root), EXIT_FOUND, f"{path}:{line}:")

    def test_a_nested_protocol_is_read(self) -> None:
        nested = self.root / "datasets" / "some_protocol" / "outline" / "models"
        nested.mkdir(parents=True)
        self.write("load.sql", "SELECT 1;")
        path = nested / "outline.sql"
        path.write_text(PLANTED, encoding="utf-8")
        self.assertOutcome(run_check(self.root), EXIT_FOUND, f"{path}:1:")

    def test_comments_and_strings_are_not_findings(self) -> None:
        self.write(
            "load.sql",
            "-- this model once ran SET lambda_syntax='ENABLE_SINGLE_ARROW';\n"
            "/* SET lambda_syntax = 'ENABLE_SINGLE_ARROW'; */\n"
            "SELECT 'SET lambda_syntax=''x''' AS note, \"a\" FROM t;\n"
            "SELECT list_transform([1, 2], lambda x: x + 1);\n",
        )
        self.assertOutcome(run_check(self.root), EXIT_OK, "no SQL file sets lambda_syntax")

    def test_a_statement_after_an_escaped_or_dollar_quoted_string_reddens(self) -> None:
        for prefix in ("SELECT E'don\\'t';", "SELECT $$don't$$;", "SELECT $q$it's$q$;"):
            with self.subTest(prefix=prefix):
                path = self.write("load.sql", f"{prefix}\n{PLANTED}\n")
                self.assertOutcome(run_check(self.root), EXIT_FOUND, f"{path}:2:")

    def test_a_mention_in_a_dollar_string_or_nested_comment_is_not_a_finding(self) -> None:
        self.write(
            "load.sql",
            "SELECT $$SET lambda_syntax='x'$$;\n"
            "/* outer /* inner */ SET lambda_syntax='x'; */\n"
            "SELECT 1;\n",
        )
        self.assertOutcome(run_check(self.root), EXIT_OK, "no SQL file sets lambda_syntax")

    def test_a_build_folder_is_skipped(self) -> None:
        self.write("load.sql", "SELECT 1;")
        build = self.root / "datasets" / "some_protocol" / "build" / "models"
        build.mkdir(parents=True)
        (build / "load.sql").write_text(PLANTED, encoding="utf-8")
        self.assertOutcome(run_check(self.root), EXIT_OK, "read 1 SQL file")

    def test_other_settings_are_not_findings(self) -> None:
        self.write("load.sql", "SET threads = 4;\nSET lambda_syntax_note = 1;\n")
        self.assertOutcome(run_check(self.root), EXIT_OK, "no SQL file sets lambda_syntax")

    def test_a_root_with_no_sql_is_refused(self) -> None:
        empty = self.root / "empty"
        empty.mkdir()
        self.assertOutcome(run_check(empty), EXIT_ERROR, "holds no .sql file")

    def test_a_missing_root_is_refused(self) -> None:
        self.assertOutcome(run_check(self.root / "absent"), EXIT_ERROR, "is not a directory")


if __name__ == "__main__":
    unittest.main(verbosity=2)
