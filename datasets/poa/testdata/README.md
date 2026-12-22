# Test fixtures for `abs/poa_2021` and `abs/seifa_poa_2021`

Cut-down copies of the two ABS workbooks the Protocol fetches, downloaded on 2026-12-22 and cut with `openpyxl`, for the tests in `../tests.yaml`. Each keeps ABS's sheet names, heading rows and cell types (codes as text, figures as numbers); only rows were removed. Cell formatting, merged cells and hyperlinks are not kept, since the load reads values only.

Both keep the same 28 Postal Areas:

| Kept | Why |
|---|---|
| `0800`, `0810`, `0822` | Northern Territory codes, which start with a zero |
| `0872`, `2540`, `2611`, `3644`, `4377`, `4825` | six of the 15 areas that cross a state or territory border, `0872` lying in three and `2540` reaching into the Other Territories |
| `2899`, `6798`, `6799` | the three Other Territories areas, which SEIFA ranks in no state |
| `2308`, `3062`, `6182`, `7139` | four of the 14 areas ABS gave no score in any index (`6182` has a population of 0) |
| `2624`, `5160`, `6106` | the three areas with a score in IEO only |
| `2356`, `2379` | two areas carrying ABS's caution flag |
| `2000`, `2600`, `3000`, `4000`, `5000`, `6000`, `7000` | one ordinary area in each of seven states and territories |

| Fixture | Stands in for | How it was cut |
|---|---|---|
| `POA_2021_AUST.xlsx` | `fetch_allocation`, ABS's `POA_2021_AUST.xlsx` (368,286 Mesh Blocks) | 160 Mesh Blocks, in the sheet's own order: for each of the 28 Postal Areas, the four largest Mesh Blocks in each state it lies in (fewer where it has fewer), and two more in the state that holds most of a cross-border area's Mesh Blocks in the full file, so the state with most Mesh Blocks in the fixture is the one in the full file; and for the special purpose codes `9494`, `9797` and `ZZZZ`, the first Mesh Block of each state, 19 in all, with their blank area cells. A Postal Area's area and Mesh Block count in the tests are therefore the fixture's, not ABS's. `2611` and `4377` keep more Mesh Blocks in the ACT and Queensland and more land in New South Wales, as in the full file, and `0872` keeps four each in Western Australia and South Australia, a tie the larger area breaks |
| `seifa_poa_2021.xlsx` | `fetch_seifa`, ABS's `Postal Area, Indexes, SEIFA 2021.xlsx` | All eight sheets under ABS's names. `Contents` and `Explanatory Notes` are whole. Tables 1 to 5 keep their six heading rows, the rows of the 28 Postal Areas that have one (21 in Tables 2 to 4, 24 in Table 5), the two blank rows and the copyright line. Table 6 keeps the seven of those areas it lists and the two special purpose codes. Columns D and H stay empty, as ABS leaves them. The sheets' unused rows far below the data are dropped |

arc rewrites a one-sheet workbook for a test's `break:`, and cannot rewrite one with several sheets, so each refusal that needs a changed SEIFA workbook is a copy of `seifa_poa_2021.xlsx` with one change:

| Fixture | The change |
|---|---|
| `seifa_header_moved.xlsx` | Table 3's `Decile` heading in row 6 reads `Quintile` |
| `seifa_no_footer.xlsx` | Table 4 has no copyright line |
| `seifa_short_code.xlsx` | Table 2's `0800` is the number 800 |
| `seifa_repeated_code.xlsx` | Table 5 lists `2000` twice |
| `seifa_population_differs.xlsx` | Table 3 gives `2000` one more usual resident than the other tables |
| `seifa_bad_decile.xlsx` | Table 2 gives `3000` a decile of 11 |
| `seifa_bad_score.xlsx` | Table 4 gives `3000` the score `np` |
| `seifa_unknown_state.xlsx` | Table 2 gives `2000` the state `N.S.W.` |
| `seifa_excluded_but_scored.xlsx` | Table 6 lists `2000`, which every index table scores, as having no score |
| `seifa_unlisted_gap.xlsx` | Table 2 has no row for `4000`, which Table 6 does not list |
| `seifa_dashes.xlsx` | Table 2 gives `2899` a dash in place of each `NA`; this one still builds |

The lake fixtures:

- `published/<schema.table>.datapackage.json`: stand in for the lake steps' `out` files, the finished descriptors the stamp steps carry `created` from. The lake holds neither table yet, so each is a placeholder naming its one resource with no `hash` or `created`: `parquet_export` needs a descriptor with a resource there, and one without either carries nothing, so each stamp keeps the `created` that `describe` wrote.
- `lake_descriptors.json`: stands in for `emit_descriptors`' `all`, the bundle of every table the lake holds, which the label check before publish compares this build against. It is the same bundle as `../../../scripts/testdata/lake_descriptors.json`.
- `poa_2021.described.json`, `seifa_poa_2021.described.json`: the descriptors the `describe` steps wrote on 2026-12-22 in a full build from ABS's own files. They stand in for each `describe_<table>`'s output in the test that the check before publish passes, which holds them to the whole lake. The tests that build the tables run each `describe_<table>` on the fixture's rows against `lake_descriptors_none.json`, an empty object: a lake holding no other table, so label agreement compares the build with nothing but itself. Each stamp runs for real in every test. finetype infers a descriptor from the rows it reads, and on the fixture's few rows it could label a column differently from the full table, which the label check would refuse for a reason that is not a defect. They need regenerating when an overrides or nominations file changes.
