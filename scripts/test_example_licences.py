#!/usr/bin/env python3
"""Hold every shipped example's descriptor to the licence rule, by the contracts' own SQL.

The examples publish nothing, so neither a publish nor the lake check reads the descriptors
committed beside them. This runs two of the shared rules over each
`examples/*/datapackage.json`: `contracts/licence/identifier.sql` (it names its licence, or
records `notspecified`) and `contracts/licence/noncommercial_restriction.sql` (a NonCommercial
licence's restriction is stated in the description). The notice rule is not run: it is about
what Meridian publishes. `contracts/tests.yaml` tests each rule; the cases here show that a
broken example is refused.
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parent.parent
RULES = ("identifier", "noncommercial_restriction")


def violations(descriptors: dict[str, str]) -> list[tuple[str, str, str]]:
    """(package, field, detail) for each rule a descriptor breaks, by package name."""
    con = duckdb.connect()
    con.execute("CREATE TABLE contract_licence_descriptors (package VARCHAR, raw VARCHAR)")
    for package, raw in descriptors.items():
        con.execute("INSERT INTO contract_licence_descriptors VALUES (?, ?)", [package, raw])
    found = []
    for rule in RULES:
        found += con.execute((ROOT / "contracts" / "licence" / f"{rule}.sql").read_text(encoding="utf-8")).fetchall()
    return found


class ExampleLicences(unittest.TestCase):
    def setUp(self) -> None:
        paths = sorted((ROOT / "examples").glob("*/datapackage.json"))
        self.examples = {path.parent.name: path.read_text(encoding="utf-8") for path in paths}

    def test_every_shipped_example_keeps_the_rule(self) -> None:
        self.assertTrue(self.examples, "no examples/*/datapackage.json was read")
        self.assertEqual(violations(self.examples), [])
        print(f"licence rule held over {len(self.examples)} examples: {', '.join(self.examples)}")

    def test_an_example_with_no_licence_is_refused(self) -> None:
        document = json.loads(self.examples["movies"])
        del document["licenses"]
        self.assertEqual([v[:2] for v in violations({"movies": json.dumps(document)})], [("movies", "licenses")])

    def test_a_noncommercial_example_that_does_not_state_it_is_refused(self) -> None:
        document = json.loads(self.examples["scienceqa"])
        document["description"] = "Licensed CC BY-NC-SA 4.0 (Attribution-NonCommercial-ShareAlike)."
        self.assertEqual([v[:2] for v in violations({"scienceqa": json.dumps(document)})], [("scienceqa", "description")])


if __name__ == "__main__":
    unittest.main()
