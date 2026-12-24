# `cdc/icd_10_cm` — ICD-10-CM

ICD-10-CM, the diagnosis codes used in the United States, from the release files of CDC's National Center for Health Statistics (NCHS): one row per code, with every category and subdivision heading above the billable codes and a parent for each row below a category. The fiscal year 2027 release has 98,403 rows, of which 74,879 are codes valid on a claim.

**Source: CDC, National Center for Health Statistics, ICD-10-CM fiscal year 2027 release (in effect from 1 October 2026).**

**Hosting the list here does not imply endorsement by CDC, the Department of Health and Human Services (HHS) or the US Government.**

ICD-10-CM is free from CDC at <https://www.cdc.gov/nchs/icd/icd-10-cm/files.html>.

Codes and descriptions are exactly as NCHS publishes them. Meridian added the code with its dot, the hierarchy (`level`, `depth`, `parent_code`, `category_code` and `description_full`), the chapter and block beside each code, `release`, `text_source` and `corpus`; these are not official ICD-10-CM.

This directory holds the dataset's three orthogonal facets:

| File | Facet | Answers |
|---|---|---|
| `arcform.yaml` (+ `models/`) | **Protocol** — how it's made | run `arc run` → produces the Dataset |
| `build/datapackage.json` | **Descriptor** — what it is (built by `arc run`, not committed: the open lake holds the published copy) | schema, finetype labels, the code-list declaration |
| `../registry.json` (this dataset's entry) | **Address** — how it's found | stable `uid`, `cdc/icd_10_cm`, catalogue pointer |

## The Protocol

`arc run` (arcform) executes `arcform.yaml`. One **Run** → one Dataset version. The step DAG:

1. **fetch** — NCHS's code descriptions zip and its table and index zip for the fiscal year, from NCHS's own server.
2. **extract** — the order file and the codes file from the first, with their zip-recorded dates (`build/nchs_dates.json`), and the tabular list's XML from the second.
3. **load** (`models/load.sql`) — read the order file by NCHS's layout into one row per code, give each its parent, its place in the ladder and its chapter and block, and stamp `release`. It refuses files that disagree (see *What stops a run*).
4. **package** (`models/package.sql`) — add the search `corpus`, hand off the terminal table.
5. **export** — write the zstd Parquet to `build/stage/`, ordered by `code`.
6. **describe** — emit the descriptor from the Parquet, typed by finetype with `nominations.finetype.json` and `descriptor.overrides.json` applied.
7. **emit_descriptors** — read every published table's descriptor from the open lake.
8. **stamp_descriptor** — write the published `build/icd_10_cm.parquet` with the finished descriptor in its footer, and `build/datapackage.json` beside it.
9. **check_code_list_*** (`../../contracts/code_list/*.sql`) — hold the published Parquet to the shared code-list contract (see `docs/code-lists.md`).
10. **validate** — gate the published Parquet against `schema.finetype.json`.
11. **check before publishing** — Frictionless, the licence rules, label agreement with the lake's other tables, and the row count against the last successful run's.
12. **publish** — upsert `cdc.icd_10_cm` into the open lake on `code`, with its descriptor in the lake's `meta` schema and the readable copy at `cdc/icd_10_cm.parquet` (see *Publish*).

Produces `build/icd_10_cm.parquet`.

## Using it

- **Codes for a claim:** `WHERE billable`. The other rows are headings.
- **Joining:** `code` has no dot, as claims carry it (`S0000XA`). Data that keeps the dot joins on `code_display` (`S00.00XA`).
- **Rolling up:** `category_code`, `block` and `chapter` are on every row, so each is one `GROUP BY`.
- **Reading a range of codes:** NCHS reads a range such as C43 to C449 in tabular order, so compare `order_number`, not the codes' text.

## The ladder

A row's parent is the longest code in the file that begins it. NCHS's tabular list nests 47,025 of the codes itself, and the rule gives the same parent as that nesting on every one (checked on 2026-12-23 against the fiscal year 2027 files).

A level is a position in the ladder, not a code length. NCHS pads a short code with X so that a seventh character stays seventh (`T07XXXA`), and lists no row for `T07X`, so `T07XXXA` sits directly under `T07`, one level down. Hence the names: `category`, then `subdivision_1` to `subdivision_4`.

| level | rows | billable |
|---|---|---|
| `category` | 1,921 | 215 |
| `subdivision_1` | 10,301 | 5,589 |
| `subdivision_2` | 18,069 | 10,617 |
| `subdivision_3` | 27,678 | 18,024 |
| `subdivision_4` | 40,434 | 40,434 |

Chapters and blocks are columns, not rows: a block such as `A00-A09` is not a code other data carries. They come from NCHS's tabular list, which puts every category in one chapter and one block (22 chapters and 285 blocks). It also prints twelve headings that group blocks and hold no category of their own, such as `C00-C96`; those are not carried.

A code's second character is a digit in all but two categories, `QA0`, which NCHS added for fiscal year 2026, and `QA1`, added for fiscal year 2027. A check elsewhere that expects a digit there will refuse them.

## The release

`release` is the fiscal year and the date NCHS's zip records for the order file: `2027/2026-06-03`. The year is read from the file's name. The date is the zip's own local date, which a tool that shows the extended timestamp in another time zone can print as the next day.

NCHS puts each fiscal year in a folder of its own, and arc does not substitute a param into an operator's `with:`, so a new year changes `arcform.yaml` (the two URLs, the three members and `load`'s `depends_on`) and `descriptor.overrides.json` (the two sources, and the release in the credit). `tests.yaml` fails when they disagree. This README's credit and counts change too.

- **When to publish a year.** NCHS posts a year's files in June and they take effect on 1 October. Publish on or after that day. Nothing in the Protocol checks the date.
- **April updates.** In some years NCHS changes codes on 1 April, in a folder of its own (`2026-update`, with files named for the date). `load` reads only files named as the October release's are (`icd10cm-order-2027.txt`), so it refuses an April update until a person decides how `release` should name one.
- **April 2027.** An update to fiscal year 2027 takes effect on 1 April 2027, and this table does not have it. It adds two billable codes, `L30.81` (Chronic dermatitis following topical steroid use) and `L30.89` (Other specified dermatitis), and makes `L30.8` a heading, so from that day the table lacks both codes and still marks `L30.8` as billable. On 2026-12-24 the code files were on [CMS's ICD-10 page](https://www.cms.gov/medicare/coding-billing/icd-10-codes), named `icd10cm_order_2027.txt` and `icd10cm_codes_2027.txt`, and NCHS had posted no folder for them.

## What stops a run

`load` fails the run on: a missing or second copy of a file; files of different years; no date in the zip; a line that does not hold NCHS's layout; order numbers that do not run from 1 to the line count; a repeated code; a billable code or description that the order file and the codes file do not share; a code with no three-character category, or deeper than five levels; a billable code with codes under it, or a heading with none; a category the tabular list does not put in exactly one block; and a chapter or block title that is empty or holds an undecoded XML entity.

## The code column

`code` is nominated `identity.medical.icd10`. That label's own pattern admits only dotted codes, no `U` code and no letter as the second character, so `descriptor.overrides.json` declares the shapes the columns hold and `schema.finetype.json` enforces the same.

## Tests

`arc test` in this folder runs `tests.yaml` over the cut-down NCHS files in `testdata/`, with no network and no publish.

## Publish

The last step publishes `cdc.icd_10_cm` into the open lake (<https://openlake.meridian.online/>), a DuckLake catalog on R2 that readers attach over https without a credential, and writes its readable copy, one Parquet file at <https://openlake.meridian.online/cdc/icd_10_cm.parquet>. Each publish upserts the table on `code`: codes NCHS adds are inserted, changed codes updated, and codes it no longer lists deleted, all in one snapshot a reader can time-travel back through. With all three of `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY` and `R2_ACCOUNT_ID` set, from a `.env` here (`cp .env.example .env`, fill it in; `.env` and its variants are gitignored) or from the environment, every `arc run` publishes into the live lake. `arc run --publish` only makes a missing credential fail the run instead of falling back. With any of the three unset, a plain `arc run` still succeeds: the step says it published locally, names the missing variables, and writes a lake into `build/lake/open.ducklake` that attaches and reads back offline. For local work, keep `.env` absent and the variables unset. Better still, keep the credential in a file outside the Protocol folder and export it only for the publishing command, in a subshell: `(set -a; . /path/outside/repo/openlake.env; set +a; arc run --publish)`. Readers need DuckDB 2.0 or later. An unchanged rebuild commits nothing.

After its first publish, `publish` refuses a rebuild that dropped, retyped or reordered one of the live table's columns, and `check_row_count_bound` refuses a row count more than 10% from the last successful run's in this checkout ([`contracts/README.md`](../../contracts/README.md) says what it compares with, and when it has nothing to compare). [`docs/publishing.md`](../../docs/publishing.md) says what else a publisher needs first.

## Run

Needs the `arc` binary, `duckdb`, `uv` (for `frictionless_validate@1`), and `finetype` with its DuckDB extension (`FINETYPE_DUCKDB_EXT`): `arc run`. It downloads 22 MB from NCHS and takes about two minutes, most of it reading the lake's descriptors and validating the rows.

## The step list

<!-- protocol-steps: generated from arcform.yaml by scripts/check_protocol_readme.py — do not edit this block by hand -->

All 37 steps are `sql:` models, `check:` or `measure:` steps, or typed `op:` operators from the arcform catalog. This Protocol runs no opaque `command:`/shell step.

| # | Step | How it runs |
|---|---|---|
| 1 | `fetch_codes` | `op: http_fetch@1` |
| 2 | `fetch_tabular` | `op: http_fetch@1` |
| 3 | `extract_codes` | `op: archive_extract@1` |
| 4 | `extract_tabular` | `op: archive_extract@1` |
| 5 | `load` | `sql: models/load.sql` |
| 6 | `package` | `sql: models/package.sql` |
| 7 | `export_icd_10_cm` | `op: parquet_export@1` |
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
