# `census/schedule_b_2021_to_2022` — Schedule B 2021 to 2022 obsolete-to-new table

The U.S. Census Bureau's table relating the Schedule B export codes it retired on 1 January 2022, when the 2022 edition of the Harmonized System took effect, to the codes that replaced them, as an edition crosswalk. An analyst holding export data coded to the 2021 schedule moves it onto the 2022 schedule by joining on `from_code`. Census calls the table "not an official publication of the U.S. Census Bureau", only its Economic Indicators Division's opinion of how the new codes relate to the retired ones, "intended to be used only as a guide for trade data users", and the descriptor says so. Census's files are U.S. Government works in the public domain. This directory holds the dataset's three orthogonal facets:

| File | Facet | Answers |
|---|---|---|
| `arcform.yaml` (+ `models/`, `scripts/`) | **Protocol** — how it's made | run `arc run` → produces the Dataset |
| `build/datapackage.json` | **Descriptor** — what it is (built by `arc run`, not committed: the open lake holds the published copy) | schema, finetype labels, the crosswalk declaration |
| `../registry.json` (this dataset's entry) | **Address** — how it's found | stable `uid`, `census/schedule_b_2021_to_2022`, catalogue pointer |

The Protocol is built and checked on its branch with no credential, and is published from `main` after it merges, by `arc run --publish` (see [`docs/publishing.md`](../../docs/publishing.md)).

## The Protocol

`arc run` (arcform) executes `arcform.yaml`. One **Run** → one Dataset version. The step DAG:

1. **fetch** — Census's table for the January 2022 changes, `jan_obsoletetonew.pdf`, and the 2022 Schedule B bulk file, `sbsdf.zip`, from which `econcord.txt` is extracted.
2. **extract** (`scripts/obsolete_to_new.py`, through `uv@1`) — read the PDF's printed lines into `build/census/obsoletetonew.csv` (see *Reading a PDF*).
3. **code_list** (`models/code_list.sql`) — Census's 2022 schedule, the ten-digit codes the crosswalk's new codes are held to (see *The code list*).
4. **load** (`models/load.sql`) — check every page's heading, the disclaimer, the footnote legend and the column headers, read every table line, refuse one it cannot account for, and number Census's groups.
5. **crosswalk** (`models/crosswalk.sql`) — pair each group's retired codes with its new codes, in the edition crosswalk contract's columns and Census's after them.
6. **export** — write the zstd Parquet to `build/stage/`, ordered by `from_code, to_code`.
7. **describe** — emit the descriptor from the Parquet, typed by finetype with `nominations.finetype.json` and `descriptor.overrides.json` applied.
8. **stamp_descriptor** — write the published `build/schedule_b_2021_to_2022.parquet` with the finished descriptor in its footer, and `build/datapackage.json` beside it.
9. **check_inputs_code_list**, **check_inputs_crosswalk**, **check_crosswalk_*** — hold the published crosswalk to the shared edition crosswalk contract (`../../contracts/crosswalk/*.sql`, see `docs/code-lists.md`): every new code a ten-digit code of Census's 2022 schedule, every retired code ten digits, every pair present once, one release.
10. **validate** — gate the published Parquet against `schema.finetype.json`.
11. **check before publishing** — `emit_descriptors`, `validate_descriptor`, and the shared licence and label-agreement `check:` steps, as in `../naics_2017_to_2022`.
12. **publish** — write `census.schedule_b_2021_to_2022` into the open lake, with the readable copy at `census/schedule_b_2021_to_2022.parquet`.

Produces `build/schedule_b_2021_to_2022.parquet`.

<!-- protocol-steps: generated from arcform.yaml by scripts/check_protocol_readme.py — do not edit this block by hand -->

All 38 steps are `sql:` models, `check:` or `measure:` steps, or typed `op:` operators from the arcform catalog. This Protocol runs no opaque `command:`/shell step.

| # | Step | How it runs |
|---|---|---|
| 1 | `fetch_table` | `op: http_fetch@1` |
| 2 | `fetch_schedule_b` | `op: http_fetch@1` |
| 3 | `extract_schedule_b` | `op: archive_extract@1` |
| 4 | `extract` | `op: uv@1` |
| 5 | `code_list` | `sql: models/code_list.sql` |
| 6 | `load` | `sql: models/load.sql` |
| 7 | `crosswalk` | `sql: models/crosswalk.sql` |
| 8 | `export_schedule_b_2021_to_2022` | `op: parquet_export@1` |
| 9 | `describe` | `op: datapackage_describe@1` |
| 10 | `emit_descriptors` | `op: lake_descriptor@1` |
| 11 | `stamp_descriptor` | `op: parquet_export@1` |
| 12 | `check_inputs_code_list` | `sql: models/check_inputs_code_list.sql` |
| 13 | `check_inputs_crosswalk` | `sql: models/check_inputs_crosswalk.sql` |
| 14 | `check_crosswalk_core_columns` | `check: ../../contracts/crosswalk/core_columns.sql` |
| 15 | `check_crosswalk_non_empty` | `check: ../../contracts/crosswalk/non_empty.sql` |
| 16 | `check_crosswalk_shape_config` | `check: ../../contracts/crosswalk/shape_config.sql` |
| 17 | `check_crosswalk_pair_unique` | `check: ../../contracts/crosswalk/pair_unique.sql` |
| 18 | `check_crosswalk_required_not_null` | `check: ../../contracts/crosswalk/required_not_null.sql` |
| 19 | `check_crosswalk_to_code_in_list` | `check: ../../contracts/crosswalk/to_code_in_list.sql` |
| 20 | `check_crosswalk_to_code_level` | `check: ../../contracts/crosswalk/to_code_level.sql` |
| 21 | `check_crosswalk_from_code_shape` | `check: ../../contracts/crosswalk/from_code_shape.sql` |
| 22 | `check_crosswalk_single_release` | `check: ../../contracts/crosswalk/single_release.sql` |
| 23 | `validate` | `op: finetype_validate@1` |
| 24 | `validate_descriptor` | `op: frictionless_validate@1` |
| 25 | `check_inputs_licence` | `sql: models/check_inputs_licence.sql` |
| 26 | `check_licence_identifier` | `check: ../../contracts/licence/identifier.sql` |
| 27 | `check_licence_noncommercial_restriction` | `check: ../../contracts/licence/noncommercial_restriction.sql` |
| 28 | `check_licence_notices_table` | `check: ../../contracts/licence/notices_table.sql` |
| 29 | `check_licence_notice` | `check: ../../contracts/licence/notice.sql` |
| 30 | `check_inputs_label_agreement` | `sql: models/check_inputs_label_agreement.sql` |
| 31 | `prepare_label_agreement` | `sql: ../../contracts/label_agreement/prepare.sql` |
| 32 | `check_label_agreement_inputs_valid` | `check: ../../contracts/label_agreement/inputs_valid.sql` |
| 33 | `check_label_agreement_open_differences` | `check: ../../contracts/label_agreement/open_differences.sql` |
| 34 | `check_label_agreement_stale_reasons` | `check: ../../contracts/label_agreement/stale_reasons.sql` |
| 35 | `check_label_agreement_corrections` | `check: ../../contracts/label_agreement/corrections.sql` |
| 36 | `measure_published_rows` | `measure: measures/published_rows.sql` |
| 37 | `check_row_count_bound` | `check: ../../contracts/row_count/within_bound.sql` |
| 38 | `publish` | `op: ducklake_write@1` |

<!-- /protocol-steps -->

## The table

The seven columns of the edition crosswalk contract, then Census's own. `(from_code, to_code)` is the key.

- `from_code` is a retired ten-digit code of the 2021 schedule, `to_code` a ten-digit code of the 2022 schedule, both as text.
- `from_description` and `to_description` are Census's descriptions as the table prints them, which Census cuts at 150 characters.
- `from_edition` is `2021`, `to_edition` `2022`, and `release` `2022-01/2022-03-01` (see *The release*).
- `group_number` is the group of Census's table the pairing comes from (see *Groups*).
- `from_footnote` and `to_footnote` are the footnote Census prints on each side's line, in the words of the table's legend, NULL where there is none.
- `from_unit_1`, `from_unit_2`, `to_unit_1` and `to_unit_2` are Census's units of quantity for each side, as printed.

On Census's table of 2026-12-09 the crosswalk has 3,043 pairings, from 534 retired codes to 812 new codes, in 400 groups.

### Groups

Census lists codes in groups: a run of retired codes followed by the run of new codes Census relates them to, with no blank line between groups in the 2022 table. A group starts at a retired code printed after a new code. Census does not say which new code in a group takes which part of a retired one, so the table pairs every retired code of a group with every new code of it, and `group_number` keeps the group. Of the 401 groups, 225 are one retired code and one new code. The largest is 33 retired codes and 44 new codes, which gives 1,452 rows: an analyst apportioning trade across such a group needs weights Census does not give.

### Footnotes

The 2022 legend has five footnotes: description change only, a 484(f) statistical breakout, a one-to-one renumber with little to no change in coverage, a 484(f) unit of quantity change, and a parent code not renumbered that remains valid. Census footnotes the lines of a whole group alike, except one group where two of the retired codes stay valid, which carry the fifth footnote on both sides while the other codes of the group carry none. So each side keeps its own footnote. Footnote numbers mean different things from one table to the next (2026's footnote 1 is 2022's footnote 3), so the table carries the legend's words, never the number.

### What is left out

Census prints `2844400020` as a new code (its unit of quantity changing) and, in the next group, as a retired code split into `2844420000` and `2844430020`. Census's 2022 schedule does not list it. The crosswalk keeps the split and leaves out the pairing of `2844400020` with itself, since its new side is not a 2022 code, so group 41, which holds only that pairing, has no rows. `crosswalk.sql` names the code, and the run fails if the code is ever in the 2022 schedule or no longer printed, so the exception cannot outlive its reason.

## Reading a PDF

Census publishes the table only as a PDF, and no arcform operator reads one, so the `extract` step runs `scripts/obsolete_to_new.py` through `uv@1`, which pins the script by its SHA-256 (`scripts/check_uv_digests.py` fails CI when the script's bytes and the pin disagree) and runs it with every requirement pinned (`pdfplumber==0.11.9`, `pdfminer.six==20251230` and their dependencies). The script does layout only. It groups each page's words into printed lines and writes one record per line: the page heading, the disclaimer and legend lines, the column header, and each table line with its words placed in the footnote, retired-code, new-code, description and unit columns by where that page's own column header puts them. It makes no decision about what a line means. `load.sql` makes every decision, and refuses a line whose cells do not account for every word printed on it, so a line the script misreads stops the run rather than publishing.

On the 2022 table the script reads 1,348 table lines, the same lines, by code, as `pdftotext -layout` gives. It also reads Census's January 2023 and January 2026 tables, whose column headers differ (`OBSOLETE B`, `NEW B`, `UOM 1`), and 2026's repeat of the table with short descriptions and concordance codes, which `load.sql` does not read.

## What `load` refuses

The run fails on any of these, each with an `error()` naming what it found:

- a page heading that is not Census's (`DATE PRINTED: …  EXPORT SCHEDULE B CHANGES EFFECTIVE …`), pages that disagree on the date printed or the change, or a table for any change but January 2022;
- no disclaimer saying the table is not an official publication of the U.S. Census Bureau;
- a footnote number the legend gives twice, or a line's footnote the legend does not give;
- a column header that is neither the long-description table nor 2026's short-description repeat;
- a table line with no code, or whose footnote, code, description and units do not account for every word printed on it (a third unit, a wrapped description), or a unit that is not one to three capitals or digits;
- a table that starts with a new code, or a group with no new code.

`code_list` fails on a 2022 schedule line that does not start with ten digits, a code listed twice, or an empty file. `crosswalk` fails if the dropped pairing's reason no longer holds. The contract check then fails the run on a new code that is not in the 2022 schedule and on a repeated pair.

## The code list

The contract holds every new code to the code list built in the same Run. `census/schedule_b` publishes the current year's schedule, in which many 2022 codes have since been retired, so this Protocol reads Census's own 2022 schedule: `econcord.txt` in the 2022 folder's `sbsdf.zip`, dated 2022-03-10, after the January changes took effect. The same zip still holds an `exp-code.txt` dated 2021-07-30, the 2021 schedule left in place, which is not read. Every new code but `2844400020` is in it.

The 2021 edition is not hosted. Its codes are checked by their shape, ten digits, as the other crosswalks check their earlier edition. Six retired codes (the `3603` fuses and detonators) are not in Census's 2021 `exp-code.txt` either, so a check against that file would fail on Census's own table; it is not made.

## The release

The table's own: the month its changes take effect and the date Census printed it, from the heading on every page, `2022-01/2022-03-01`. Census's January 2022 table is final and will not change, so a refresh changes nothing in the Protocol.

## The next edition

The 2028 edition of the Harmonized System takes effect on 1 January 2028, and Census posts its obsolete-to-new table for each January change at `schedules/b/<year>/jan_obsoletetonew.pdf`, the 2022 one printed on 1 March 2022. The 2027 to 2028 crosswalk is a new table, `census/schedule_b_2027_to_2028`, built by a new Protocol beside this one. Once Census posts the table:

1. Copy this directory to `datasets/schedule_b_2027_to_2028/` and rename the table throughout (manifest, overrides, nominations, schema, tests).
2. Point `fetch_table` at `https://www.census.gov/foreign-trade/schedules/b/2028/jan_obsoletetonew.pdf` and `fetch_schedule_b` at the 2028 folder's `sbsdf.zip`, after checking that its `econcord.txt` is dated after the January change.
3. Keep the copied script and models in the new Protocol's own folder, and do not run them from this directory by relative path. A Protocol runs from its own folder and reads nothing outside it but Meridian's policy inputs (see "What a Protocol reads from outside its folder" in `docs/publishing.md`), and `protocol-tests` fails a step that reaches into a sibling. A step can run another Protocol (`run_protocol@1`, as Schedule B runs `../hts/outline`), so the shared parser can become a small Protocol the two tables both run. Then change the copies: `load.sql`'s edition guard and `crosswalk.sql`'s editions and dropped pairing must give the second table's values.
4. Replace the overrides' counts, footnote legend and release, and cut new fixtures from the 2028 PDF.

The parser already reads the 2026 layout (see *Reading a PDF*), and `tests.yaml` keeps a test that it does, so the 2028 table, if it keeps that layout, needs only the steps above.

The import side is not covered. Census publishes no import (HTS) counterpart of this table that we found; the U.S. International Trade Commission's concordance for the 2028 HTS changes, eight-digit and in PDF appendices to its report, is the source for that side.

## Tests

`tests.yaml` holds the Protocol's tests, which `arc test` runs from this folder against the fixtures in `testdata/` (see `testdata/README.md`): each test runs the real steps in a copy of the Protocol, with the fixtures in place of the fetches and the publish left out. One case runs the extract script over Census's whole 2022 PDF and holds the table to inline checks (the line, group and pairing counts, a one-to-one group and a nine-by-ten one, footnotes on each side, descriptions and units as printed, the dropped pairing, the editions and release, every new code in the 2022 schedule). One runs the script over Census's 2026 PDF and shows the edition guard refuses it. Thirteen rewrite the extract step's CSV with SQL and show `load` or `crosswalk` refuses it with its own message, one shows `crosswalk` refuses the dropped pairing once the schedule lists its new code, one shows the contract check refuses a new code the 2022 schedule lacks, and two show `code_list` refuses a malformed schedule. CI runs them in the `protocol-tests` job.

## Publish

The last step publishes `census.schedule_b_2021_to_2022` into the open lake (<https://openlake.meridian.online/>), as `../naics_2017_to_2022/README.md` describes. With all three of `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY` and `R2_ACCOUNT_ID` set, every `arc run` publishes into the live lake; with any unset, a plain `arc run` publishes into `build/lake/open.ducklake`. Keep the credential in a file outside the Protocol folder and export it only for the publishing command, in a subshell: `(set -a; . /path/outside/repo/openlake.env; set +a; arc run --publish)`.

## Run

Needs the `arc` binary at the `ARC_REV` in `.github/workflows/descriptors.yml`, `duckdb`, `uv` (for the extract step and `frictionless_validate@1`), and `finetype` with its DuckDB extension (`FINETYPE_DUCKDB_EXT`): `arc run`, and `arc test` for the tests. The full run takes under a minute once uv has cached the script's requirements.
