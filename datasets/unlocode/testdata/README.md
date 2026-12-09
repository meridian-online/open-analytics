# Test fixtures for `unece/unlocode`

UNECE's files the Protocol fetches, cut down, downloaded on 2026-12-09, for the tests in `../tests.yaml`. UN/LOCODE is © United Nations Economic Commission for Europe, licensed under CC BY 4.0; these fixtures are excerpts of release 2025-1, every kept line copied byte for byte unless a row below says otherwise.

| Fixture | Stands in for | Kept |
|---|---|---|
| `unlocode.zip` | `fetch_unlocode`'s ZIP, UNECE's release 2025-1 | The four members `extract_unlocode` reads, at the same paths (`release/csv/UNLOCODE CodeListPart1.csv` to `Part3.csv` and `release/csv/SubdivisionCodes.csv`). The code list keeps every line of eight countries (AD, AF, BE, FI, GT, MA, SA and XZ) and, for four more, the heading and a few locations: AR `BAS` (coordinates with 60 minutes) and `BUE`; DE `9B0` (a code with a 0) and `HAM`; GB `RBC` (subdivision `-`) and `LON`; US `NYC`, `TRI` (four lines, three tied), `BGM`, `CEA` (marked `!`), `LEB` and `PHF`. 3,183 lines in UNECE's order, split into three parts; 12 countries and 3,064 locations once read. The subdivision list keeps the 512 lines of those twelve countries. Enough coordinates are kept that UNECE's two unreadable ones stay under the 1% guard |
| `unlocode_ambiguous.zip` | `fetch_unlocode`, in the test that lines of one code which differ in more than their names are refused | `unlocode.zip` with the function of US TRI's second line changed to `--34----` |
| `unlocode_bad_status.zip` | the same, for an unknown status | `unlocode.zip` with US NYC's status changed to `ZZ` |
| `unlocode_bad_function.zip` | the same, for a malformed function | `unlocode.zip` with US NYC's function changed to `12345--X` |
| `unlocode_bad_code.zip` | the same, for a malformed location code | `unlocode.zip` with US NYC's location code changed to `NY` |
| `unlocode_no_heading.zip` | the same, for a location whose country has no heading | `unlocode.zip` without Saudi Arabia's heading line |
| `unlocode_bad_coordinates.zip` | the same, for a change in the coordinates' format | `unlocode.zip` with the minutes of latitude of every Belgian coordinate set to `99` |
| `unlocode.arcmeta` | the `.arcmeta` sidecar `fetch_unlocode` writes, whose `url:` line names the release | The `url:` line of the 2025-1 fetch |
| `unlocode_2024_2.arcmeta` | the same, in the test that a release of another year than the files is refused | A `url:` line naming release `2024-2` |
| `unlocode_latest.arcmeta` | the same, in the test that the pre-release is refused | A `url:` line naming UNECE's pre-release ZIP, `/downloads/unlocode-latest.zip` |

The variant ZIPs exist because UNECE's CSV files have no header row, so a test cannot rewrite them with a `break:` as a table.

The lake fixtures, before this table's first publish (the two descriptors were written by the branch build on 2026-12-09):

| Fixture | Stands in for | Kept |
|---|---|---|
| `lake_descriptors.json` | `emit_descriptors`' `all`, every published table's descriptor | A byte-for-byte copy of `scripts/testdata/lake_descriptors.json`, as every Protocol keeps (the lake does not hold this table yet). The label check before publish compares the build against it. `scripts/test_emit_descriptor.py` fails if the copies differ, so it is regenerated with all of them |
| `published/unece.unlocode.datapackage.json` | `emit_descriptors`' `out`, the table's descriptor as the lake holds it | The descriptor the branch built, since the lake holds none yet. Its `hash` is the full table's, which no fixture build matches, so the stamp keeps the `created` that `describe` wrote. Replace it with the lake's copy after the first publish |
| `unlocode.described.json` | `describe`, in every test, and the descriptor `scripts/test_check_label_agreement.py` lays out for this table until the lake holds it | The descriptor `describe` wrote over the full 2025-1 table. finetype's reading of the fixture's rows could label a column differently, and the pre-publish checks are meant to hold the full table's descriptor |
