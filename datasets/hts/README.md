# `usitc/hts` — Harmonized Tariff Schedule of the United States

The Harmonized Tariff Schedule of the United States, issued by the U.S. International Trade Commission (USITC): every chapter, heading, subheading, tariff line and statistical line as a row with its parent, so a ten-digit import code rolls up to its chapter without a second source. Each line carries its duty rates, units and footnotes as USITC prints them, and each snapshot records USITC's revision. This directory holds the dataset's three orthogonal facets:

| File | Facet | Answers |
|---|---|---|
| `arcform.yaml` (+ `models/`) | **Protocol** — how it's made | run `arc run` → produces the Dataset |
| `build/datapackage.json` | **Descriptor** — what it is (built by `arc run`, not committed: the open lake holds the published copy) | schema, finetype labels, the code-list declaration |
| `../registry.json` (this dataset's entry) | **Address** — how it's found | stable `uid`, `usitc/hts`, catalogue pointer |

## The Protocol

`arc run` (arcform) executes `arcform.yaml`. One **Run** → one Dataset version. The step DAG:

1. **fetch** — three downloads from USITC: `currentRelease` (the revision's name), the whole schedule as one JSON export, and `currentRelease` again. The export serves only the current revision, so naming the revision on both sides of the download brackets it: `load` fails the run if the two names differ, and a schedule that changed mid-fetch is never published under one revision's name.
2. **outline** (`outline/models/outline.sql`) — read the export as an outline: one row per USITC row in file order, with its indent chain, and for every 2, 4, 6, 8 and 10-digit prefix of a numbered code the row that names it and its text. The file is shared: it is the model of `outline/`, a small Protocol in this folder that takes the export as its `hts_json` input and hands back the two tables as Parquet, and the Schedule B Protocol runs that Protocol as a step (`run_protocol@1`).
3. **load** (`models/load.sql`) — build the ladder (every numbered code plus the prefixes USITC prints only through longer codes, with a parent one level up for each), the text and `description_full`, the rates, and the revision. Chapter and section titles come from `chapters.csv`. A printed line that prints none of the three rates takes all three from its nearest printed ancestor that prints a general rate, and `rate_from_code` names it; on 2026HTSRev22 only statistical lines do.
4. **package** (`models/package.sql`) — add the search `corpus`, hand off the terminal table.
5. **export** - write the zstd Parquet to `build/stage/`, ordered by `code`.
6. **describe** - emit the staged descriptor (`build/stage/described.json`) from the Parquet, typed by finetype with `nominations.finetype.json` and `descriptor.overrides.json` applied.
7. **stamp_descriptor** - write the published `build/hts.parquet` with the finished descriptor in its footer, and `build/datapackage.json` beside it.
8. **check_code_list_*** — hold the published Parquet to the shared code-list contract (`../../contracts/code_list/*.sql`): the core columns, a parent one level up for every row, `depth` as the level's position.
9. **validate** — gate the published Parquet against `schema.finetype.json`.
10. **check before publishing** — `emit_descriptors` (arc's `lake_descriptor@1`) reads the open lake: every published table's descriptor to `build/lake_descriptors.json`, and this Protocol's own to `build/published/`, which the stamp reads to keep the lake's `created` when it writes the object the lake already serves. `validate_descriptor` (`frictionless_validate@1`) validates the built descriptor through the Frictionless reference implementation, and shared `check:` steps under `contracts/licence/` and `contracts/label_agreement/` enforce the licence rules and strict label agreement against the lake bundle. Data-to-descriptor checks and overrides enforcement already ran in `describe`, and `publish` under `on_descriptor_change: fail` refuses dropping a curated constraint. A failing check stops the run before publish.
11. **publish** — upsert `usitc.hts` into the open lake on `code`, with its descriptor in the lake's `meta` schema and the readable copy at `usitc/hts.parquet` (see *Publish*).

Produces `build/hts.parquet`.

## Levels and text

`chapter` (2 digits), `heading` (4), `subheading` (6), `tariff_line` (8) and `statistical_line` (10). `text_source` says whose text a row's `description` is: `usitc` (USITC prints the code), `usitc_derived` (a level USITC prints only through longer codes, taking the text of its node in USITC's outline), `meridian_label` (USITC gives the level no text, as for heading 9903, so it is labelled by level and code), or `usitc_toc` (a chapter title from USITC's table of contents).

## Chapter titles

USITC's export has no chapter rows, and its chapter and section titles live only in its site's table of contents. `chapters.csv` carries them: 99 rows, copied on 2026-11-01 from https://hts.usitc.gov/main.05b4b9b929111922.js, the script that https://hts.usitc.gov/ loads. The run fails if a chapter in the data has no title in the file. HS chapter titles change at HS editions; the next takes effect on 1 January 2027, and the file is to be recopied from the site then.

## The code column

`code` is nominated as finetype's `geography.transportation.hs_code`. Inferred from the values it is `unknown` at 0.49 confidence, since a two-digit chapter and a ten-digit line share no shape. In finetype 0.6.69, which CI pins, the label's canonical pattern, `^\d{4}\.?\d{2}(\.?\d{2}){0,2}$`, admits digits-only codes of 6, 8 and 10 digits but not the 2-digit chapter or 4-digit heading forms, which this dataset holds; `describe` widens it with `|^[0-9]{2}$|^[0-9]{4}$` (pattern-fit `widened` in the descriptor), and `schema.finetype.json` does the same. On `code` itself, `descriptor.overrides.json` then declares the shape the column holds, digits only at 2, 4, 6, 8 or 10 digits and bounded 2 to 10, so the published pattern refuses dotted forms and lengths no level has; `code_display`, which is dotted, keeps the widened pattern. `rate_from_code` is declared as 6, 8 or 10 digits, since only a subheading, tariff line or statistical line prints rates. finetype 0.6.70 added the chapter and heading forms, so the widening can go once CI's pin moves. `nominations.finetype.json` gives the reason for each nomination.

## Publish

The last step publishes `usitc.hts` into the open lake (<https://openlake.meridian.online/>), a DuckLake catalog on R2 that readers attach over https without a credential, and writes its readable copy, one Parquet file at <https://openlake.meridian.online/usitc/hts.parquet>. Each publish upserts the table on `code`: codes USITC adds are inserted, changed codes updated, and codes it no longer lists deleted, all in one snapshot a reader can time-travel back through. With all three of `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY` and `R2_ACCOUNT_ID` set, from a `.env` here (`cp .env.example .env`, fill it in; `.env` and its variants are gitignored) or from the environment, every `arc run` publishes into the live lake. `arc run --publish` only makes a missing credential fail the run instead of falling back. With any of the three unset, a plain `arc run` still succeeds: the step says it published locally, names the missing variables, and writes a lake into `build/lake/open.ducklake` that attaches and reads back offline. For local work, keep `.env` absent and the variables unset. Better still, keep the credential in a file outside the Protocol folder and export it only for the publishing command, in a subshell: `(set -a; . /path/outside/repo/openlake.env; set +a; arc run --publish)`. Readers need DuckDB 2.0 or later. An unchanged rebuild commits nothing.

`usitc.hts` is already in the lake, so `publish` refuses a rebuild that dropped, retyped or reordered one of the live table's columns, and `check_row_count_bound` refuses a row count more than 10% from the last successful run's in this checkout ([`contracts/README.md`](../../contracts/README.md) says what it compares with, and when it has nothing to compare). [`docs/publishing.md`](../../docs/publishing.md) says what else a publisher needs first.

## Run

Needs the `arc` binary, `duckdb`, `uv` (for `frictionless_validate@1`), and `finetype` with its DuckDB extension (`FINETYPE_DUCKDB_EXT`): `arc run`. The full run over USITC's 12.6 MB export takes about 30 seconds in DuckDB.

## The step list

<!-- protocol-steps: generated from arcform.yaml by scripts/check_protocol_readme.py — do not edit this block by hand -->

All 37 steps are `sql:` models, `check:` or `measure:` steps, or typed `op:` operators from the arcform catalog. This Protocol runs no opaque `command:`/shell step.

| # | Step | How it runs |
|---|---|---|
| 1 | `fetch_release_before` | `op: http_fetch@1` |
| 2 | `fetch_hts` | `op: http_fetch@1` |
| 3 | `fetch_release_after` | `op: http_fetch@1` |
| 4 | `outline` | `sql: outline/models/outline.sql` |
| 5 | `load` | `sql: models/load.sql` |
| 6 | `package` | `sql: models/package.sql` |
| 7 | `export_hts` | `op: parquet_export@1` |
| 8 | `describe` | `op: datapackage_describe@1` |
| 9 | `emit_descriptors` | `op: lake_descriptor@1` |
| 10 | `stamp_descriptor` | `op: parquet_export@1` |
| 11 | `check_inputs_code_list` | `sql: models/check_inputs_code_list.sql` |
| 12 | `check_code_list_core_columns` | `check: ../../contracts/code_list/core_columns.sql` |
| 13 | `check_code_list_non_empty` | `check: ../../contracts/code_list/non_empty.sql` |
| 14 | `check_code_list_code_unique` | `check: ../../contracts/code_list/code_unique.sql` |
| 15 | `check_code_list_required_not_null` | `check: ../../contracts/code_list/required_not_null.sql` |
| 16 | `check_code_list_parent_present` | `check: ../../contracts/code_list/parent_present.sql` |
| 17 | `check_code_list_parent_null_below_top` | `check: ../../contracts/code_list/parent_null_below_top.sql` |
| 18 | `check_code_list_depth_step` | `check: ../../contracts/code_list/depth_step.sql` |
| 19 | `check_code_list_level_set` | `check: ../../contracts/code_list/level_set.sql` |
| 20 | `check_code_list_level_depth` | `check: ../../contracts/code_list/level_depth.sql` |
| 21 | `check_code_list_single_release` | `check: ../../contracts/code_list/single_release.sql` |
| 22 | `validate` | `op: finetype_validate@1` |
| 23 | `validate_descriptor` | `op: frictionless_validate@1` |
| 24 | `check_inputs_licence` | `sql: models/check_inputs_licence.sql` |
| 25 | `check_licence_identifier` | `check: ../../contracts/licence/identifier.sql` |
| 26 | `check_licence_noncommercial_restriction` | `check: ../../contracts/licence/noncommercial_restriction.sql` |
| 27 | `check_licence_notices_table` | `check: ../../contracts/licence/notices_table.sql` |
| 28 | `check_licence_notice` | `check: ../../contracts/licence/notice.sql` |
| 29 | `check_inputs_label_agreement` | `sql: models/check_inputs_label_agreement.sql` |
| 30 | `prepare_label_agreement` | `sql: ../../contracts/label_agreement/prepare.sql` |
| 31 | `check_label_agreement_inputs_valid` | `check: ../../contracts/label_agreement/inputs_valid.sql` |
| 32 | `check_label_agreement_open_differences` | `check: ../../contracts/label_agreement/open_differences.sql` |
| 33 | `check_label_agreement_stale_reasons` | `check: ../../contracts/label_agreement/stale_reasons.sql` |
| 34 | `check_label_agreement_corrections` | `check: ../../contracts/label_agreement/corrections.sql` |
| 35 | `measure_published_rows` | `measure: measures/published_rows.sql` |
| 36 | `check_row_count_bound` | `check: ../../contracts/row_count/within_bound.sql` |
| 37 | `publish` | `op: ducklake_write@1` |

<!-- /protocol-steps -->
