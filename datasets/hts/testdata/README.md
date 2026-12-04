# HTS test fixtures

Cut-down copies of USITC's `2026HTSRev22` export for `arc test`:

- `hts.json`: rows from chapters 01, 02, 03, 04, 08, 28, 34, 84, 98 and 99 plus synthetic outline rows (an unnumbered row under chapter 03 and provision 9824.01.01 with 9824.02 lines beneath it).
- `release_before.json`, `release_after.json`: matching `currentRelease` responses (`2026HTSRev22`).
- `lake_descriptors.json`: copy of `scripts/testdata/lake_descriptors.json`.
- `described.json`: the open lake's descriptor for `usitc.hts`.
- `check_before_publish.json`: stand-in report for tests that infer a descriptor from fixture rows.
