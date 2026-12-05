# HTS test fixtures

Cut-down copies of USITC's `2026HTSRev22` export for `arc test`:

- `hts.json`: rows from chapters 01, 02, 03, 04, 08, 28, 34, 84, 98 and 99 plus synthetic outline rows (an unnumbered row under chapter 03 and provision 9824.01.01 with 9824.02 lines beneath it).
- `release_before.json`, `release_after.json`: matching `currentRelease` responses (`2026HTSRev22`).
- `lake_descriptors.json`: copy of `scripts/testdata/lake_descriptors.json`.
- `described.json`: the open lake's descriptor for `usitc.hts`.
- `check_before_publish.json`: stand-in report for tests that infer a descriptor from fixture rows.

- `published/<schema.table>.datapackage.json`: stands in for `emit_descriptors`' `out`, the table's finished descriptor as the lake holds it, which the stamp step carries `created` from. It is that table's entry in `lake_descriptors.json`, copied out. Its `hash` is the published file's, which a build of the fixture's rows never matches, so the stamp keeps the `created` that `describe` wrote.
