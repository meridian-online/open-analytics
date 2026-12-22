# Test fixtures for `mhclg/imd_england`

A cut-down copy of the one file the Protocol fetches, File 7 of the English Indices of Deprivation 2025, downloaded on 2026-12-22, for the tests in `../tests.yaml`.

| Fixture | Stands in for | Kept |
|---|---|---|
| `File_7_IoD2025_All_Ranks_Scores_Deciles_Population_Denominators.csv` | `fetch_file_7`, MHCLG's file of the same name | The header line and 44 of the 33,755 data lines, in the file's order |

The lines are MHCLG's bytes: UTF-8 with no byte order mark, comma-separated, CRLF line ends, and a field quoted only where it holds a comma. Only lines were removed. Two of the file's quirks are kept because the load depends on them: the name of column 37 is cut short in MHCLG's file (`Children and Young People Sub-domain Decile (where 1 is most deprived 10% of LSO`), and a district whose name holds a comma is quoted (`"Kingston upon Hull, City of"`).

The 44 lines are:

- the file's first three (`E01000001` to `E01000003`, City of London);
- the most deprived LSOA on the Index of Multiple Deprivation (`E01021988`, Tendring 018A, rank 1) and the least deprived (`E01023700`, St Albans 003B, rank 33,755);
- the two LSOAs whose IDACI score is 1 (`E01007532` and `E01026383`);
- the first two lines with a quoted district name (`E01012756` and `E01012757`, Kingston upon Hull);
- the first pair of LSOAs tied on the Income rank (`E01016633` and `E01016643`, both 33,456);
- every 1,000th data line (the 1,000th, the 2,000th and so on to the 33,000th), for a spread of districts and deciles.

To cut it again, split the file on CRLF, keep the header and those lines unchanged, and join them with CRLF, ending with one.

`arc test` rewrites the fixture through DuckDB for a `break:`, and for the rerun without the break, so those runs read LF line ends and DuckDB's quoting; the pass cases read the file as it is here.

## The lake fixtures

| Fixture | Stands in for | Kept |
|---|---|---|
| `lake_descriptors.json` | `emit_descriptors`' `all`, the bundle of every published table's descriptor | A copy of `../../fips/testdata/lake_descriptors.json` as it stood on 2026-12-22. The lake does not hold `mhclg.imd_england` yet, so the bundle has no entry for it |
| `published/mhclg.imd_england.datapackage.json` | `emit_descriptors`' `out`, the table's descriptor as the lake holds it, which the stamp carries `created` from | A placeholder that names the one resource, with no `hash` or `created`, since the lake holds no copy. A real run writes no file here on a first publish; `arc test` needs every output of a fixtured step. Replace it with the lake's copy after the first publish |
| `lake_descriptors_none.json` | `emit_descriptors`' `all`, in the first pass case, which lets `describe` run on the fixture's rows | An empty object: a lake holding no other table, so label agreement compares the build with nothing but itself |
| `described.json` | `describe`, in the last pass case | The descriptor `describe` wrote for the full table (33,755 rows) in a run against MHCLG's file on 2026-12-22, copied from `build/stage/described.json`. finetype infers a descriptor from the rows it reads, so on 44 rows it labels some columns differently from the full table, and the label check would refuse that descriptor for a reason that is not a defect. Copy it again after a change to `descriptor.overrides.json` or `nominations.finetype.json` and a full run |
