#!/usr/bin/env python3
"""Every Protocol's `testdata/lake_descriptors.json` is the same bundle.

Each Protocol keeps its own copy of the lake's descriptors, so it runs from its folder alone,
and its tests hold its tables to every other table's declarations. A copy regenerated on its
own would test that Protocol against a different lake from the rest.
"""

from __future__ import annotations

import hashlib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class LakeFixtures(unittest.TestCase):
    def test_every_copy_is_the_same(self) -> None:
        copies = sorted((ROOT / "datasets").glob("*/testdata/lake_descriptors.json"))
        self.assertGreater(len(copies), 1, "no two Protocols carry a lake bundle fixture")
        by_digest: dict[str, list[str]] = {}
        for copy in copies:
            digest = hashlib.sha256(copy.read_bytes()).hexdigest()
            by_digest.setdefault(digest, []).append(copy.relative_to(ROOT).as_posix())
        self.assertEqual(len(by_digest), 1, f"regenerate every copy together: {by_digest}")


if __name__ == "__main__":
    unittest.main()
