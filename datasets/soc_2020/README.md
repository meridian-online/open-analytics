# `ons/soc_2020` — the UK Standard Occupational Classification 2020

The UK Office for National Statistics' Standard Occupational Classification 2020, the classification the Labour Force Survey and Census 2021 code occupations to, as three tables built from ONS's own workbooks in one Run:

| Table | Address | Job | Rows (2026-11-03) |
|---|---|---|---|
| `soc_2020` | `ons/soc_2020` | code list: every major, sub-major, minor and unit group, with ONS's descriptions, entry routes, tasks and related job titles | 551 |
| `soc_2020_titles` | `ons/soc_2020_titles` | job-title index: the coded entries of ONS's coding index, each pointing at a unit group | 32,439 |
| `soc_2010_to_2020` | `ons/soc_2010_to_2020` | edition crosswalk: ONS's pairings of 2010 unit groups with 2020 ones, with ONS's shares and base counts | 714 |

All three are registered in `../registry.json`. This directory holds their facets:

| File | Facet | Answers |
|---|---|---|
| `arcform.yaml` (+ `models/`) | **Protocol** — how they're made | run `arc run` → produces the three tables |
| `build/<table>.datapackage.json` | **Descriptor** — what each is (built by `arc run`, not committed: the open lake holds the published copies) | schema, finetype labels, the table's contract declaration |
| `<table>.overrides.json`, `<table>.nominations.finetype.json`, `<table>.schema.finetype.json` | the descriptor's inputs | the curated half, the declared finetype labels, the drift contract |

## The Protocol

`arc run` (arcform) executes `arcform.yaml`. One **Run** → one version of each table. The step DAG:

1. **fetch** — ONS's three workbooks: Volume 1 (structure and descriptions of unit groups), Volume 2's coding index, and the SOC 2010 to SOC 2020 relationship tables, each to a fixed path under `build/ons/`.
2. **load** (`models/load.sql`) — check each workbook's header row, read its rows into staging tables, and read the releases from the `.arcmeta` sidecars `http_fetch` writes beside the workbooks and from the coding index's INFO sheet.
3. **code_list**, **titles**, **crosswalk** (`models/`) — build each table: the code list with each row's parent and ancestors, the coding index's coded entries with each code's description, the relationship table with its shares and base counts.
4. **export** — write each table's zstd Parquet to `build/stage/`, ordered by its primary key.
5. **describe** — emit each descriptor from its Parquet, typed by finetype with the table's nominations and overrides applied.
6. **stamp** — write each published `build/<table>.parquet` with its finished descriptor in the footer, and `build/<table>.datapackage.json` beside it.
7. **check_code_list_*** (`../../contracts/code_list/*.sql`) — hold the code list to the shared code-list contract (see `docs/code-lists.md`).
8. **check_titles_***, **check_crosswalk_*** — hold the title index and the crosswalk to their contracts (`../../contracts/titles/*.sql`, `../../contracts/crosswalk/*.sql`), each after `check_inputs_code_list` points both at the code list published by the same Run and a `check_inputs_*` model points it at its published table and the level ONS codes to: every title and every 2020 code must be a unit group in that code list.
9. **validate** — gate each published Parquet against its `<table>.schema.finetype.json`.
10. **check before publishing** — the `emit_*` steps (arc's `lake_descriptor@1`) read each published table's descriptor from the open lake to `build/published/`, which the stamp steps read to keep the lake's `created` when they write objects the lake already serves. Each `validate_descriptor_*` step (`frictionless_validate@1`) validates its built descriptor through the Frictionless reference implementation, and shared `check:` steps under `contracts/licence/` enforce the licence rules. Data-to-descriptor checks and overrides enforcement already ran in the `describe_*` steps, and `publish` under `on_descriptor_change: fail` refuses dropping a curated constraint. `check_inputs_label_agreement`, `prepare_label_agreement` and the four `check_label_agreement_*` steps under `contracts/label_agreement/` hold each built per-table descriptor, as a package named by its table, to strict label agreement against the lake's descriptors (`emit_descriptors`' `all`, `build/lake_descriptors.json`) and `datasets/label-agreement.json`. A failing check stops the run before publish.
11. **publish** (`ducklake_write`) — write the three tables into the open lake as one snapshot, each upserted on its key, with each descriptor in the lake's `meta` schema and a readable Parquet copy per table at `ons/<table>.parquet`.

Produces `build/soc_2020.parquet`, `build/soc_2020_titles.parquet` and `build/soc_2010_to_2020.parquet`.

## The sources

ONS publishes SOC 2020 at <https://www.ons.gov.uk/methodology/classificationsandstandards/standardoccupationalclassificationsoc/soc2020>. The Protocol reads three workbooks from it: Volume 1 (`soc2020volume1structureanddescriptionofunitgroupsexcel20260827.xlsx`), the coding index from Volume 2 (`soc2020volume2thecodingindexexcel20260827v4.xlsx`, version 14) and the relationship tables (`soc2010soc2020relationshiptablesjuly2021.xlsx`). `load` reads every sheet as text from an explicit range and fails the run if a header row is not the text it was measured as, so a workbook whose layout has moved stops the run instead of staging the wrong cells.

Source: Office for National Statistics licensed under the Open Government Licence v3.0. Each descriptor's `licenses` is `OGL-UK-3.0`, and its description carries that attribution and says that Meridian prepared the table from ONS's files. The licence entry carries the same attribution as `x-attribution` and what Meridian did to the source as `x-changes`; [`docs/licence-notices.md`](../../docs/licence-notices.md) says why and how rule 10 holds them.

## Levels, codes and text

Four levels, as ONS names them: `major` (depth 0, one digit), `sub_major` (1, two digits), `minor` (2, three digits) and `unit` (3, four digits). `code` is ONS's plain digits stored as text (`1111`), the form the Labour Force Survey carries, so `code_display` is the same. Each code is its parent's code with one more digit, so `parent_code` is the code with its last digit dropped, and `code_list` fails the run if that is not a group at the level above. Every row also carries `major_code`, `sub_major_code` and `minor_code`, the codes of the groups above it, so a unit group rolls up to its major group in one GROUP BY.

`description` is ONS's title as Volume 1's descriptions sheet writes it, and `group_description` ONS's description of the group, on every row. Unit groups also carry `entry_routes`, and `tasks` and `related_job_titles` as lists of strings split from ONS's `~ `-bulleted cells. `text_source` is `ons` on every row.

The title index has one row per coded entry of ONS's coding index, keyed by ONS's `UNIQUE ID`. ONS codes many titles by a qualifier, so `additional_qualifier` and `industry_qualifier` are columns, and `corpus` holds the title with both. ONS's own coding fields follow: `default_flag` (the index's `D` column, whose values the field description gives from the index's file specification), the extended SOC sub-unit group and its title, the codes in SOC 2010, SOC 2000, SOC 90 and ISCO-08, and the versions that added or amended the entry. The index's 231 cross-references, which say "see" another title or ONS's notes instead of giving a code, are left out, and `load` fails the run on any other entry without a code: 32,439 of the 32,670 entries are kept.

The crosswalk has one row per pairing in the unit group sheet of the relationship tables. ONS built them from jobs coded to both editions in the Labour Force Survey (January 2014 to September 2016) and the 2011 Census's 1% sample of the economically active in England and Wales, and gives each pairing four shares, men and women in each source. Each 2010 group's "Total sample" row gives its four base counts; those 369 rows become the `*_base` columns on each of the group's pairings, not rows. The shares are fractions from 0 to 1; ONS leaves out pairings with only a few cases, so a group's shares can add up to a little less than 1.

## The release

ONS issues each revision of a workbook under a new URL, and the URL carries its date. `load` reads each release from the `url:` line of the `.arcmeta` sidecar `http_fetch` writes beside the workbook, so it is the release of the file actually fetched: the code list's is `2020/2026-08-27` (the edition and Volume 1's date), the index's `v14/2026-08-27/v4` (its version, from the INFO sheet, its date and its revision) and the crosswalk's `2021-07`. `load` fails the run if any of them does not parse. ONS has reissued the coding index under the same date twice: as `…excel20260827v3.xlsx`, correcting ten entries, and as `…excel20260827v4.xlsx`, which renumbers 76 entries' `RECNO` (a column the index does not publish) and changes nothing else. So the index's release also carries the file name's revision suffix as a third part, `v14/2026-08-27/v4`; a file name with no suffix gives the two-part form. Without it, each reissue would be published under the release of the one before. A refresh changes the URL in `arcform.yaml`, that workbook's source entry in the overrides, any field or table description that quotes today's release or counts, and in `tests.yaml` the expected release strings and the fixture `.arcmeta` sidecars under `testdata/`.

## The code columns

finetype infers the code list's codes as numeric codes, but the one-digit `major_code` and the title index's SOC 2010, SOC 2000, SOC 90 and ISCO-08 codes as integers, and the extended sub-unit group (`1171/02`) as unknown. Those columns are nominated `representation.identifier.numeric_code`, which `describe` widens for the slash in the sub-unit group, and their overrides declare each code's shape, which the drift schema enforces.

## Publish

The last step publishes the three tables into the open lake (<https://openlake.meridian.online/>), a DuckLake catalog on R2 that readers attach over https without a credential. With all three of `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY` and `R2_ACCOUNT_ID` set, from a `.env` here (`cp .env.example .env`, fill it in; `.env` and its variants are gitignored) or from the environment, every `arc run` publishes into the live lake. `arc run --publish` only makes a missing credential fail the run instead of falling back. With any of the three unset, a plain `arc run` still succeeds: the step says it published locally, names the missing variables, and writes a lake into `build/lake/open.ducklake` that attaches and reads back offline. For local work, keep `.env` absent and the variables unset. Better still, keep the credential in a file outside the Protocol folder and export it only for the publishing command, in a subshell: `(set -a; . /path/outside/repo/openlake.env; set +a; arc run --publish)`. Readers need DuckDB 2.0 or later. An unchanged rebuild commits nothing. [`docs/publishing.md`](../../docs/publishing.md) says what a publisher needs first (finetype's DuckDB 2.0 extension in `FINETYPE_DUCKDB_EXT`, and a forced local rebuild after an engine move) and how the open lake was cut over to this step. The Run's own steps hold each table to its contract, and `tests.yaml` (`arc test`) holds each table's overrides to the table the models build.

## Run

Needs the `arc` binary, `duckdb` with its `excel` extension, `uv` (for `frictionless_validate@1`), and `finetype` with its DuckDB extension (`FINETYPE_DUCKDB_EXT`): `arc run`. The coding index is 3.5 MB of the 3.9 MB fetched, and the full run takes under a minute.

## The step list

<!-- protocol-steps: generated from arcform.yaml by scripts/check_protocol_readme.py — do not edit this block by hand -->

All 69 steps are `sql:` models, `check:` or `measure:` steps, or typed `op:` operators from the arcform catalog. This Protocol runs no opaque `command:`/shell step.

| # | Step | How it runs |
|---|---|---|
| 1 | `fetch_volume1` | `op: http_fetch@1` |
| 2 | `fetch_coding_index` | `op: http_fetch@1` |
| 3 | `fetch_relationship` | `op: http_fetch@1` |
| 4 | `load` | `sql: models/load.sql` |
| 5 | `code_list` | `sql: models/code_list.sql` |
| 6 | `titles` | `sql: models/titles.sql` |
| 7 | `crosswalk` | `sql: models/crosswalk.sql` |
| 8 | `export_soc_2020` | `op: parquet_export@1` |
| 9 | `export_soc_2020_titles` | `op: parquet_export@1` |
| 10 | `export_soc_2010_to_2020` | `op: parquet_export@1` |
| 11 | `describe_soc_2020` | `op: datapackage_describe@1` |
| 12 | `describe_soc_2020_titles` | `op: datapackage_describe@1` |
| 13 | `describe_soc_2010_to_2020` | `op: datapackage_describe@1` |
| 14 | `emit_descriptors` | `op: lake_descriptor@1` |
| 15 | `emit_soc_2020_titles` | `op: lake_descriptor@1` |
| 16 | `emit_soc_2010_to_2020` | `op: lake_descriptor@1` |
| 17 | `stamp_soc_2020` | `op: parquet_export@1` |
| 18 | `stamp_soc_2020_titles` | `op: parquet_export@1` |
| 19 | `stamp_soc_2010_to_2020` | `op: parquet_export@1` |
| 20 | `check_inputs_code_list` | `sql: models/check_inputs_code_list.sql` |
| 21 | `check_code_list_core_columns` | `check: ../../contracts/code_list/core_columns.sql` |
| 22 | `check_code_list_non_empty` | `check: ../../contracts/code_list/non_empty.sql` |
| 23 | `check_code_list_code_unique` | `check: ../../contracts/code_list/code_unique.sql` |
| 24 | `check_code_list_required_not_null` | `check: ../../contracts/code_list/required_not_null.sql` |
| 25 | `check_code_list_parent_present` | `check: ../../contracts/code_list/parent_present.sql` |
| 26 | `check_code_list_parent_null_below_top` | `check: ../../contracts/code_list/parent_null_below_top.sql` |
| 27 | `check_code_list_depth_step` | `check: ../../contracts/code_list/depth_step.sql` |
| 28 | `check_code_list_level_set` | `check: ../../contracts/code_list/level_set.sql` |
| 29 | `check_code_list_level_depth` | `check: ../../contracts/code_list/level_depth.sql` |
| 30 | `check_code_list_single_release` | `check: ../../contracts/code_list/single_release.sql` |
| 31 | `check_inputs_titles` | `sql: models/check_inputs_titles.sql` |
| 32 | `check_titles_core_columns` | `check: ../../contracts/titles/core_columns.sql` |
| 33 | `check_titles_non_empty` | `check: ../../contracts/titles/non_empty.sql` |
| 34 | `check_titles_level_config` | `check: ../../contracts/titles/level_config.sql` |
| 35 | `check_titles_entry_id_unique` | `check: ../../contracts/titles/entry_id_unique.sql` |
| 36 | `check_titles_required_not_null` | `check: ../../contracts/titles/required_not_null.sql` |
| 37 | `check_titles_code_in_list` | `check: ../../contracts/titles/code_in_list.sql` |
| 38 | `check_titles_code_level` | `check: ../../contracts/titles/code_level.sql` |
| 39 | `check_titles_single_release` | `check: ../../contracts/titles/single_release.sql` |
| 40 | `check_inputs_crosswalk` | `sql: models/check_inputs_crosswalk.sql` |
| 41 | `check_crosswalk_core_columns` | `check: ../../contracts/crosswalk/core_columns.sql` |
| 42 | `check_crosswalk_non_empty` | `check: ../../contracts/crosswalk/non_empty.sql` |
| 43 | `check_crosswalk_shape_config` | `check: ../../contracts/crosswalk/shape_config.sql` |
| 44 | `check_crosswalk_pair_unique` | `check: ../../contracts/crosswalk/pair_unique.sql` |
| 45 | `check_crosswalk_required_not_null` | `check: ../../contracts/crosswalk/required_not_null.sql` |
| 46 | `check_crosswalk_to_code_in_list` | `check: ../../contracts/crosswalk/to_code_in_list.sql` |
| 47 | `check_crosswalk_to_code_level` | `check: ../../contracts/crosswalk/to_code_level.sql` |
| 48 | `check_crosswalk_from_code_shape` | `check: ../../contracts/crosswalk/from_code_shape.sql` |
| 49 | `check_crosswalk_single_release` | `check: ../../contracts/crosswalk/single_release.sql` |
| 50 | `validate_soc_2020` | `op: finetype_validate@1` |
| 51 | `validate_soc_2020_titles` | `op: finetype_validate@1` |
| 52 | `validate_soc_2010_to_2020` | `op: finetype_validate@1` |
| 53 | `validate_descriptor_soc_2020` | `op: frictionless_validate@1` |
| 54 | `validate_descriptor_soc_2020_titles` | `op: frictionless_validate@1` |
| 55 | `validate_descriptor_soc_2010_to_2020` | `op: frictionless_validate@1` |
| 56 | `check_inputs_licence` | `sql: models/check_inputs_licence.sql` |
| 57 | `check_licence_identifier` | `check: ../../contracts/licence/identifier.sql` |
| 58 | `check_licence_noncommercial_restriction` | `check: ../../contracts/licence/noncommercial_restriction.sql` |
| 59 | `check_licence_notices_table` | `check: ../../contracts/licence/notices_table.sql` |
| 60 | `check_licence_notice` | `check: ../../contracts/licence/notice.sql` |
| 61 | `check_inputs_label_agreement` | `sql: models/check_inputs_label_agreement.sql` |
| 62 | `prepare_label_agreement` | `sql: ../../contracts/label_agreement/prepare.sql` |
| 63 | `check_label_agreement_inputs_valid` | `check: ../../contracts/label_agreement/inputs_valid.sql` |
| 64 | `check_label_agreement_open_differences` | `check: ../../contracts/label_agreement/open_differences.sql` |
| 65 | `check_label_agreement_stale_reasons` | `check: ../../contracts/label_agreement/stale_reasons.sql` |
| 66 | `check_label_agreement_corrections` | `check: ../../contracts/label_agreement/corrections.sql` |
| 67 | `measure_published_rows` | `measure: measures/published_rows.sql` |
| 68 | `check_row_count_bound` | `check: ../../contracts/row_count/within_bound.sql` |
| 69 | `publish` | `op: ducklake_write@1` |

<!-- /protocol-steps -->
