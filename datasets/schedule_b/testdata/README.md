# Schedule B test fixtures

Fixtures for `arc test`:

- `sbsdf.zip`: zip carrying `econcord.txt` (member date `2026-07-28`, CRLF fixed-width) with eight lines from Census's 2026 file plus chapters 70 and 71 padding so USITC names 200 of 202 headings (99.0%) and 397 of 400 subheadings (99.25%) outside chapter 98.
- `hts.json`: USITC `2026HTSRev22` fixture padded to match chapters 70 and 71 plus `9801.00.10`.
- `release_before.json`, `release_after.json`: matching `currentRelease` responses (`2026HTSRev22`).
- `index.html`, `index_2027.html`, `index_no_year.html`: reduced Census index pages for 2026, 2027 (edition mismatch) and no-year refusal tests.
- `naics_2022.parquet`: cut-down `census/naics_2022` codes for the NAICS join measure and check.
- `lake_descriptors.json`, `described.json`: lake bundle and described descriptor fixtures.
- `lake_descriptors_none.json`: a lake holding no other table, an empty object, for the tests that let `describe` run on the fixture's rows, so label agreement compares the build with nothing but itself.

- `published/<schema.table>.datapackage.json`: stands in for `emit_descriptors`' `out`, the table's finished descriptor as the lake holds it, which the stamp step carries `created` from. It is that table's entry in `lake_descriptors.json`, copied out. Its `hash` is the published file's, which a build of the fixture's rows never matches, so the stamp keeps the `created` that `describe` wrote.
