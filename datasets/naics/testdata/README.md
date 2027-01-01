# Test fixtures for `census/naics_2022`

A cut-down copy of the Census workbook the Protocol fetches, downloaded on 2026-11-18 and cut with `openpyxl` by deleting rows from Census's own file, for the tests in `../tests.yaml`. It keeps Census's sheet name, its header row and its rows exactly as Census stores them, codes as numbers, titles with their trilateral `T` and paragraphs with their line breaks; only rows were removed.

| Fixture | Stands in for | Kept |
|---|---|---|
| `naics_descriptions.xlsx` | `fetch_naics`, Census's `2022_NAICS_Descriptions.xlsx` | 37 rows: the 28 of `../../naics_2022_titles/testdata/naics_descriptions.xlsx` (five national industries with index entries, 541120, every code above them, and the sector range 31-33), and the chains 311 to 311111 under 31-33 and 441 to 441110 under 44-45, with the range 44-45 itself. Two industry groups, 3111 and 8134, have no paragraph of their own |

The lake fixtures are emitted from the open lake with `arc lake descriptor --all --catalog https://openlake.meridian.online/catalog/open.ducklake --out <file>`, and need regenerating when a table they hold is republished with different declarations:

| Fixture | Stands in for | Kept |
|---|---|---|
| `lake_descriptors.json` | `emit_descriptors`, the bundle of every published table's descriptor | Every table the lake holds, the same bundle as `../../naics_2022_titles/testdata/lake_descriptors.json`. None can go: `datasets/label-agreement.json` pins values from every one of them, and a pinned value that goes missing is a stale reason |
| `published/<schema.table>.datapackage.json` | `emit_descriptors`' `out`, the table's finished descriptor as the lake holds it, which the stamp step carries `created` from | That table's entry in `lake_descriptors.json`, copied out. Its `hash` is the published file's, which a build of the fixture's rows never matches, so the stamp keeps the `created` that `describe` wrote |
| `described.json` | `describe`, in the test that runs the check before publish for real | The descriptor of `census.naics_2022`, as it is in `lake_descriptors.json`. finetype infers a descriptor from the rows it reads, so on the fixture's rows it can label columns differently from the full table, and the label check would refuse that descriptor for a reason that is not a defect |
| `lake_descriptors_none.json` | `emit_descriptors`' `all`, in the tests that let `describe` run on the fixture's rows | An empty object: a lake holding no other table, so label agreement compares the build with nothing but itself |
