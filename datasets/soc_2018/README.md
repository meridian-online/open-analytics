# `bls/soc_2018` — the U.S. Standard Occupational Classification, 2018

The U.S. Bureau of Labor Statistics' 2018 Standard Occupational Classification, the federal statistical standard for classifying workers by occupation, as three tables built from BLS's own workbooks in one Run:

| Table | Address | Job | Rows (2026-11-03) |
|---|---|---|---|
| `soc_2018` | `bls/soc_2018` | code list: every major group, minor group, broad occupation and detailed occupation, with BLS's definitions | 1,447 |
| `soc_2018_titles` | `bls/soc_2018_titles` | job-title index: BLS's direct match titles, each pointing at a detailed occupation | 6,520 |
| `soc_2010_to_2018` | `bls/soc_2010_to_2018` | edition crosswalk: BLS's pairings of 2010 detailed occupations with 2018 ones | 900 |

All three are registered in `../registry.json`. This directory holds their facets:

| File | Facet | Answers |
|---|---|---|
| `arcform.yaml` (+ `models/`) | **Protocol** — how they're made | run `arc run` → produces the three tables |
| `build/<table>.datapackage.json` | **Descriptor** — what each is (built by `arc run`, not committed: the open lake holds the published copies) | schema, finetype labels, the table's contract declaration |
| `<table>.overrides.json`, `<table>.nominations.finetype.json`, `<table>.schema.finetype.json` | the descriptor's inputs | the curated half, the declared finetype labels, the drift contract |

## The Protocol

`arc run` (arcform) executes `arcform.yaml`. One **Run** → one version of each table. The step DAG:

1. **fetch** — BLS's three workbooks: the definitions, the direct match title file and the 2010 to 2018 crosswalk.
2. **load** (`models/load.sql`) — check each workbook's header row, read its rows into staging tables, and read the releases from the title blocks.
3. **code_list**, **titles**, **crosswalk** (`models/`) — build each table: the code list with each row's parent and ancestors, the title index with each title's code description, the crosswalk as BLS prints it.
4. **export** — write each table's zstd Parquet to `build/stage/`, ordered by its primary key.
5. **describe** — emit each descriptor from its Parquet, typed by finetype with the table's nominations and overrides applied.
6. **stamp** — write each published `build/<table>.parquet` with its finished descriptor in the footer, and `build/<table>.datapackage.json` beside it.
7. **check_code_list_*** (`../../contracts/code_list/*.sql`) — hold the code list to the shared code-list contract (see `docs/code-lists.md`).
8. **check_titles_***, **check_crosswalk_*** — hold the title index and the crosswalk to their contracts (`../../contracts/titles/*.sql`, `../../contracts/crosswalk/*.sql`), each after `check_inputs_code_list` points both at the code list published by the same Run and a `check_inputs_*` model points it at its published table and the level BLS codes to: every title and every 2018 code must be a detailed occupation in that code list.
9. **validate** — gate each published Parquet against its `<table>.schema.finetype.json`.
10. **check before publishing** — the `emit_*` steps (arc's `lake_descriptor@1`) read each published table's descriptor from the open lake to `build/published/`, which the stamp steps read to keep the lake's `created` when they write objects the lake already serves. Each `validate_descriptor_*` step (`frictionless_validate@1`) validates its built descriptor through the Frictionless reference implementation, and shared `check:` steps under `contracts/licence/` enforce the licence rules. Data-to-descriptor checks and overrides enforcement already ran in the `describe_*` steps, and `publish` under `on_descriptor_change: fail` refuses dropping a curated constraint. `check_inputs_label_agreement`, `prepare_label_agreement` and the four `check_label_agreement_*` steps under `contracts/label_agreement/` hold each built per-table descriptor, as a package named by its table, to strict label agreement against the lake's descriptors (`emit_descriptors`' `all`, `build/lake_descriptors.json`) and `datasets/label-agreement.json`. A failing check stops the run before publish.
11. **publish** (`ducklake_write`) — write the three tables into the open lake as one snapshot, each upserted on its key, with each descriptor in the lake's `meta` schema and a readable Parquet copy per table at `bls/<table>.parquet`.

Produces `build/soc_2018.parquet`, `build/soc_2018_titles.parquet` and `build/soc_2010_to_2018.parquet`.

## The sources

BLS publishes the 2018 SOC at <https://www.bls.gov/soc/2018/home.htm>, on behalf of the Office of Management and Budget and the Standard Occupational Classification Policy Committee. The Protocol reads three workbooks from it: `soc_2018_definitions.xlsx`, `soc_2018_direct_match_title_file.xlsx` and `soc_2010_to_2018_crosswalk.xlsx`. Each has a title block above its table; `load` reads every sheet as text from an explicit range and fails the run if a header row is not where it was measured, so a workbook whose layout has moved stops the run instead of staging the wrong cells. BLS's files are U.S. Government works in the public domain.

## Levels, codes and text

Four levels, as BLS names them: `major` (depth 0), `minor` (1), `broad` (2) and `detailed` (3). `code` keeps BLS's hyphen (`11-1011`), the form BLS's own OEWS, O*NET and the Department of Labor's filings carry, so `code_display` is the same. SOC codes are not plain prefixes: the broad occupation `11-3110` sits under the minor group `11-3000`, but `15-1210` sits under `15-1200`, and the detailed occupation `29-1221` sits under the broad occupation `29-1210`. So `parent_code` is the highest code at the level above, at or below the row's own, that shares its leading digits, and `code_list` fails the run if that is not also the group BLS prints last above the row in its sheet. Every row also carries `major_code`, `minor_code` and `broad_code`, the codes of the groups above it, so an occupation rolls up to its major group in one GROUP BY.

`description` is BLS's title and `definition` BLS's definition, which BLS gives for detailed occupations only. `text_source` is `bls` on every row.

The title index has one row per BLS direct match title, keyed `<code>|<title>` because BLS gives its titles no id; `illustrative` carries BLS's mark for a title that is an illustrative example rather than a direct match: BLS marks 2,408 titles, 2,400 with an `x` and 8 with an `X`, both read as true, and `load` fails the run on any other mark. Three detailed occupations have no titles. The crosswalk has one row per pairing BLS publishes, with its titles as BLS prints them, including a `(#)` or `(##)` ending some titles: in BLS's file `(#)` ends exactly the 2010 occupations that pair with more than one 2018 occupation, and `(##)` the 2018 occupations that pair with more than one 2010 occupation, though the workbook does not define the marks. BLS gives no weights.

## The release

BLS's 2018 SOC is a fixed edition, revised in place under the same URLs. The definitions file's title block reads "November 2017 (for reference year January 2018 - Updated April 15, 2020)", and the code list's and title index's `release` is `2018/2020-04-15`, the reference year and the update date; `load` fails the run if the line does not parse, or if the direct match title file gives a different update date. The crosswalk's title block reads "November 2017", and its `release` is `2017-11`. A refresh changes nothing in this directory.

## The code columns

finetype has no type for hyphenated SOC codes, and infers them as Australian bank-state-branch numbers or as dates. Each code column is nominated `representation.identifier.numeric_code`, which `describe` widens for the hyphen, and its overrides declare the `^[0-9]{2}-[0-9]{4}$` shape, which the drift schema enforces.

## Publish

The last step publishes the three tables into the open lake (<https://openlake.meridian.online/>), a DuckLake catalog on R2 that readers attach over https without a credential. With all three of `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY` and `R2_ACCOUNT_ID` set, from a `.env` here (`cp .env.example .env`, fill it in; `.env` and its variants are gitignored) or from the environment, every `arc run` publishes into the live lake. `arc run --publish` only makes a missing credential fail the run instead of falling back. With any of the three unset, a plain `arc run` still succeeds: the step says it published locally, names the missing variables, and writes a lake into `build/lake/open.ducklake` that attaches and reads back offline. For local work, keep `.env` absent and the variables unset. Better still, keep the credential in a file outside the Protocol folder and export it only for the publishing command, in a subshell: `(set -a; . /path/outside/repo/openlake.env; set +a; arc run --publish)`. Readers need DuckDB 2.0 or later. An unchanged rebuild commits nothing. [`docs/publishing.md`](../../docs/publishing.md) says what a publisher needs first (finetype's DuckDB 2.0 extension in `FINETYPE_DUCKDB_EXT`, and a forced local rebuild after an engine move) and how the open lake was cut over to this step. The Run's own steps hold each table to its contract, and `tests.yaml` (`arc test`) holds each table's overrides to the table the models build.

## Run

Needs the `arc` binary, `duckdb` with its `excel` extension, `uv` (for `frictionless_validate@1`), and `finetype` with its DuckDB extension (`FINETYPE_DUCKDB_EXT`): `arc run`. The three workbooks are under half a megabyte together, and the full run takes under a minute.

## The step list

<!-- protocol-steps: generated from arcform.yaml by scripts/check_protocol_readme.py — do not edit this block by hand -->

All 69 steps are `sql:` models, `check:` or `measure:` steps, or typed `op:` operators from the arcform catalog. This Protocol runs no opaque `command:`/shell step.

| # | Step | How it runs |
|---|---|---|
| 1 | `fetch_definitions` | `op: http_fetch@1` |
| 2 | `fetch_titles` | `op: http_fetch@1` |
| 3 | `fetch_crosswalk` | `op: http_fetch@1` |
| 4 | `load` | `sql: models/load.sql` |
| 5 | `code_list` | `sql: models/code_list.sql` |
| 6 | `titles` | `sql: models/titles.sql` |
| 7 | `crosswalk` | `sql: models/crosswalk.sql` |
| 8 | `export_soc_2018` | `op: parquet_export@1` |
| 9 | `export_soc_2018_titles` | `op: parquet_export@1` |
| 10 | `export_soc_2010_to_2018` | `op: parquet_export@1` |
| 11 | `describe_soc_2018` | `op: datapackage_describe@1` |
| 12 | `describe_soc_2018_titles` | `op: datapackage_describe@1` |
| 13 | `describe_soc_2010_to_2018` | `op: datapackage_describe@1` |
| 14 | `emit_descriptors` | `op: lake_descriptor@1` |
| 15 | `emit_soc_2018_titles` | `op: lake_descriptor@1` |
| 16 | `emit_soc_2010_to_2018` | `op: lake_descriptor@1` |
| 17 | `stamp_soc_2018` | `op: parquet_export@1` |
| 18 | `stamp_soc_2018_titles` | `op: parquet_export@1` |
| 19 | `stamp_soc_2010_to_2018` | `op: parquet_export@1` |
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
| 50 | `validate_soc_2018` | `op: finetype_validate@1` |
| 51 | `validate_soc_2018_titles` | `op: finetype_validate@1` |
| 52 | `validate_soc_2010_to_2018` | `op: finetype_validate@1` |
| 53 | `validate_descriptor_soc_2018` | `op: frictionless_validate@1` |
| 54 | `validate_descriptor_soc_2018_titles` | `op: frictionless_validate@1` |
| 55 | `validate_descriptor_soc_2010_to_2018` | `op: frictionless_validate@1` |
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
