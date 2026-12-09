# Test fixtures for `census/schedule_b_2021_to_2022`

Census's files the Protocol fetches, whole or cut down, downloaded on 2026-12-09, for the tests in `../tests.yaml`. Census's files are U.S. Government works in the public domain.

| Fixture | Stands in for | Kept |
|---|---|---|
| `jan_obsoletetonew.pdf` | `fetch_table`, Census's `schedules/b/2022/jan_obsoletetonew.pdf` | The whole file, 37 pages, byte for byte, so the pass case runs the extract script over every page |
| `jan_obsoletetonew_2026.pdf` | `fetch_table`, in the test that the January 2026 layout is read and refused | Census's `schedules/b/2026/jan_obsoletetonew.pdf`, whole: five pages, `OBSOLETE B` / `NEW B` / `UOM 1` column headers, a two-footnote legend, and the table repeated with short descriptions on pages 4 and 5 |
| `sbsdf.zip` | `fetch_schedule_b`, Census's `schedules/b/2022/sbsdf.zip` | One member, `econcord.txt`, holding the 812 lines of Census's 2022 `econcord.txt` whose codes the 2022 table prints as new, byte for byte with their CRLF ends. 2844400020 is not among them, as it is not in Census's file |
| `sbsdf_bad_line.zip` | `fetch_schedule_b`, in the test that a malformed schedule line is refused | `sbsdf.zip`'s lines with the sixth line's code changed to `03091X0000` |
| `sbsdf_repeated.zip` | `fetch_schedule_b`, in the test that a repeated code is refused | `sbsdf.zip`'s lines with the first line repeated at the end |
| `sbsdf_listed.zip` | `fetch_schedule_b`, in the test that the dropped pairing is refused once the schedule lists its new code | `sbsdf.zip`'s lines with a line for `2844400020` added at the end |
| `obsoletetonew.csv` | `extract`, the script's CSV, in the tests that break it | The script's output for pages 1 to 5 of the 2022 PDF: the headings, disclaimers, legend and column headers, and table lines 1 to 152 (groups 1 to 45, among them 2844400020's two, 41 and 42) |

The lake fixtures, before this table's first publish (the two descriptors were written by the branch build on 2026-12-09):

| Fixture | Stands in for | Kept |
|---|---|---|
| `lake_descriptors.json` | `emit_descriptors`' `all`, every published table's descriptor | A byte-for-byte copy of `scripts/testdata/lake_descriptors.json`, as every Protocol keeps (the lake does not hold this table yet). The label check before publish compares the build against it. `scripts/test_emit_descriptor.py` fails if the copies differ, so it is regenerated with all of them |
| `published/census.schedule_b_2021_to_2022.datapackage.json` | `emit_descriptors`' `out`, the table's descriptor as the lake holds it | The descriptor the branch built, since the lake holds none yet. Its `hash` is the full table's, which no fixture build matches, so the stamp keeps the `created` that `describe` wrote. Replace it with the lake's copy after the first publish |
| `schedule_b_2021_to_2022.described.json` | `describe`, in the test that a new code missing from the 2022 schedule is refused, and the descriptor `scripts/test_check_label_agreement.py` lays out for this table until the lake holds it | The descriptor `describe` wrote over the full table. arc's describe step refuses a descriptor that does not hold over the rows it reads, and finetype's reading of the fixture's few rows may not, so the run would stop at `describe` before the check the test is about |
