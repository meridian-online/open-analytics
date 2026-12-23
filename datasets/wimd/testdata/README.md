# Test fixtures for `welsh_government/wimd`

Cut-down copies of the three files the Protocol fetches from StatsWales, downloaded on 2026-12-23, for the tests in `../tests.yaml`.

| Fixture | Stands in for | Kept |
|---|---|---|
| `ranks.csv` | `fetch_ranks` | The header and 1,458 of the 86,463 data lines, in the file's order: the 45 lines of each of 28 LSOAs, and the nine lines of each of the 22 local authorities |
| `sub_domain_ranks.csv` | `fetch_sub_domain_ranks` | The header and 400 of the 15,512 data lines: the eight lines of each of the same 28 LSOAs, and of each local authority |
| `areas.json` | `fetch_areas` | All four of the first dataset's variables, with only those 28 LSOAs in the two that list areas. Seven local authorities are left with no LSOA under them |

The CSV lines are StatsWales' bytes: UTF-8 with no byte order mark, comma-separated, LF line ends with none after the last line, and a field quoted only where it holds a comma. Only lines were removed. `areas.json` is written again with no spaces between its parts, with only areas removed.

The 28 LSOAs are:

- the first three by code (`W01000003` to `W01000005`, Isle of Anglesey);
- the most deprived on the index (`W01000240`, Rhyl West 2, rank 1) and the least deprived (`W01001585`, St Kingsmark 1, rank 1,917);
- a pair tied on the Income rank (`W01001173` and `W01001974`, both 267);
- one whose name holds a comma and is quoted (`W01000050`), and one whose name StatsWales gives with a space after it (`W01001976`, `Llanfoist Fawr 1 `);
- every 100th by code, for a spread of local authorities and deciles.

`arc test` rewrites a fixture through DuckDB for a `break:`, and for the rerun without the break, so those runs read DuckDB's own quoting; the pass cases read the files as they are here.

## The lake fixtures

| Fixture | Stands in for | Kept |
|---|---|---|
| `lake_descriptors.json` | `emit_descriptors`' `all`, the bundle of every published table's descriptor | The same bundle as `../../../scripts/testdata/lake_descriptors.json`. The lake does not hold `welsh_government.wimd` yet, so the bundle has no entry for it |
| `published/welsh_government.wimd.datapackage.json` | `emit_descriptors`' `out`, the table's descriptor as the lake holds it, which the stamp carries `created` from | A placeholder that names the one resource, with no `hash` or `created`, since the lake holds no copy. A real run writes no file here on a first publish; `arc test` needs every output of a fixtured step. Replace it with the lake's copy after the first publish |
| `lake_descriptors_none.json` | `emit_descriptors`' `all`, in the first pass case, which lets `describe` run on the fixture's rows | An empty object: a lake holding no other table, so label agreement compares the build with nothing but itself |
| `described.json` | `describe`, in the last pass case | The descriptor `describe` wrote for the full table (1,917 rows) in a run against StatsWales' files on 2026-12-23, copied from `build/stage/described.json`. Copy it again after a change to `descriptor.overrides.json` or `nominations.finetype.json` and a full run |
