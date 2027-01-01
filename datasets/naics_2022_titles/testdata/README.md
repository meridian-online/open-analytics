# Test fixtures for `census/naics_2022_titles`

Cut-down copies of the two Census workbooks the Protocol fetches, downloaded on 2026-11-17 and cut with `openpyxl`, for the tests in `../tests.yaml`. Each keeps Census's sheet name, its header row and its rows exactly as Census stores them, codes as numbers and text with its spaces; only rows were removed.

| Fixture | Stands in for | Kept |
|---|---|---|
| `naics_index.xlsx` | `fetch_index`, Census's `2022_NAICS_Index_File.xlsx` | 19 entries: 111110 (1), 111120 (all 8), 221114 (all 3, one of them ending in spaces), 621399 (4, among them one with a curly apostrophe and one with a double space), 813410 (3, among them `Veterans'  membership organizations`); and three of Census's 25 `******` cross-references |
| `naics_descriptions.xlsx` | `fetch_naics`, Census's `2022_NAICS_Descriptions.xlsx` | 28 rows: those five national industries and every code above them, the sector range 31-33, and 541120 with its ancestors, a national industry with no index entries |

The lake fixtures are from the open lake as it stood on 2026-12-24, emitted with `arc lake descriptor --all --catalog https://openlake.meridian.online/catalog/open.ducklake --out <file>`, and need regenerating when a table they hold is republished with different declarations:

| Fixture | Stands in for | Kept |
|---|---|---|
| `lake_descriptors.json` | `emit_descriptors`, the bundle of every published table's descriptor | Every table the lake holds, which the label check before publish compares as packages named by their tables. None can go: `datasets/label-agreement.json` pins values from every one of them, and a pinned value that goes missing is a stale reason, which fails the check |
| `published/<schema.table>.datapackage.json` | `emit_descriptors`' `out`, the table's finished descriptor as the lake holds it, which the stamp step carries `created` from | That table's entry in `lake_descriptors.json`, copied out. Its `hash` is the published file's, which a build of the fixture's rows never matches, so the stamp keeps the `created` that `describe` wrote |
| `described.json` | `describe`, in the test that runs the check before publish for real | The lake's descriptor of `census.naics_2022_titles`, as it is in `lake_descriptors.json`. finetype infers a descriptor from the rows it reads, so on the fixture's rows it labels some columns differently from the full table, and the label check would refuse that descriptor for a reason that is not a defect |
| `lake_descriptors_none.json` | `emit_descriptors`' `all`, in the tests that let `describe` run on the fixture's rows | An empty object: a lake holding no other table, so label agreement compares the build with nothing but itself |
