# `census/schedule_b` — Schedule B, U.S. export classification codes

Schedule B, the U.S. Census Bureau's classification of exported goods: every ten-digit commodity Census publishes, with a row for each chapter, heading and subheading its codes imply, so a ten-digit export code rolls up to its chapter without a second source. Each commodity carries Census's units of quantity and its SITC, end-use, agricultural, NAICS and high-technology codes. Heading and subheading text comes from the U.S. International Trade Commission's HTS, which Schedule B shares down to six digits. This directory holds the dataset's three orthogonal facets:

| File | Facet | Answers |
|---|---|---|
| `arcform.yaml` (+ `models/`, `scripts/`) | **Protocol** — how it's made | run `arc run` → produces the Dataset |
| `build/datapackage.json` | **Descriptor** — what it is (built by `arc run`, not committed: the open lake holds the published copy) | schema, finetype labels, the code-list declaration, the NAICS join |
| `../registry.json` (this dataset's entry) | **Address** — how it's found | stable `uid`, `census/schedule_b`, catalogue pointer |

## The Protocol

`arc run` (arcform) executes `arcform.yaml`. One **Run** → one Dataset version. The step DAG:

1. **fetch and extract** — Census's bulk file `sbsdf.zip` for the year, extracting `econcord.txt` and recording its zip-recorded local date (`build/econcord_date.json`) via `archive_extract@1`'s `dates` option.
2. **fetch the index** — the year's `index.html`, which holds the chapter titles and sections.
3. **fetch USITC** — `currentRelease`, the whole HTS as one JSON export, and `currentRelease` again, as the HTS Protocol does, so `load` can fail a run whose revision changed mid-download.
4. **outline** (`run_protocol@1` of `../hts/outline`) and **read_outline** (`models/outline.sql`) — the HTS Protocol's own model, in a small Protocol of its own that takes USITC's export as its `hts_json` input and hands back `hts_outline` and `hts_levels` as Parquet: USITC's rows as an outline, with the text for every 2, 4, 6, 8 and 10-digit prefix.
5. **load** (`models/load.sql`) — read `econcord.txt` by fixed positions, the chapter titles and sections from the index, and build the ladder, its text and `description_full`. It holds the edition guard (below).
6. **package** (`models/package.sql`) — add the search `corpus`, hand off the terminal table.
7. **export** — write the unstamped zstd Parquet to `build/stage/`, ordered by `code`.
8. **describe** — emit the staged descriptor from the Parquet, typed by finetype with `nominations.finetype.json` and `descriptor.overrides.json` applied.
9. **stamp_descriptor** — write the finished descriptor into the Parquet's footer, and write the published `build/schedule_b.parquet` and `build/datapackage.json`. It is the only writer of both.
10. **measure_naics_join** / **check_naics_join** — measure the NAICS join against the fetched `census/naics_2022` snapshot (recorded in the Run record alongside the input asset hashes) and fail the Run if no commodity line matches.
11. **check_code_list_*** (`../../contracts/code_list/*.sql`) — hold the published Parquet to the shared code-list contract: the core columns, a parent one level up for every row, `depth` as the level's position.
12. **validate** — gate the published Parquet against `schema.finetype.json`.
13. **check before publishing** — `emit_descriptors` (arc's `lake_descriptor@1`) reads the open lake: every published table's descriptor to `build/lake_descriptors.json`, and this Protocol's own to `build/published/`, which the stamp reads to keep the lake's `created` when it writes the object the lake already serves. `validate_descriptor` (`frictionless_validate@1`) validates the built descriptor through the Frictionless reference implementation, and shared `check:` steps under `contracts/licence/` and `contracts/label_agreement/` enforce the licence rules and strict label agreement against the lake bundle. Data-to-descriptor checks and overrides enforcement already ran in `describe`, and `publish` under `on_descriptor_change: fail` refuses dropping a curated constraint. A failing check stops the run before publish.
14. **publish** — upsert `census.schedule_b` into the open lake on `code`, with its descriptor in the lake's `meta` schema and the readable copy at `census/schedule_b.parquet` (see *Publish*).

Produces `build/schedule_b.parquet`.

## The year

Census publishes each year's schedule in its own folder (`/schedules/b/2026/`). The Protocol's `year` param (default `2026`) is what `load` stamps into `release` and checks against USITC's revision. arc does not substitute a param into an operator's `with:`, so the year is written in four places, and a new January folder changes all four: the param's default, `fetch_schedule_b`'s URL, `fetch_index`'s URL, and the year's index source in `descriptor.overrides.json` (its path and title). `tests.yaml` fails when they disagree, and `load` fails a run whose index page title ("Schedule B 2026 - Browse Chapters") names another year than the param, so `arc run --param year=2027` with the URLs left on 2026 stops rather than labelling 2026 data as 2027's.

## Levels and text

`chapter` (2 digits), `heading` (4), `subheading` (6) and `commodity` (10, the Schedule B number). Schedule B has no eight-digit level. `text_source` says whose text a row's `description` is:

- `census` — a commodity's long description (the short one is in `description_short`), or a chapter title from Census's index page.
- `usitc` — USITC's HTS text for the heading or subheading, from the revision in `hts_release`.
- `census_derived` — a heading or subheading with exactly one Census line under it, taking that line's text. This covers chapter 98, where USITC's provisions are import ones and Schedule B's are export ones, and any prefix USITC gives no text.
- `meridian_label` — such a level with several Census lines under it, labelled by its level and code ("Heading 9802"), since no one line's text stands for the others.

## The edition guard

USITC serves only its current HTS revision, so around a new HS edition (the next on 1 January 2027) the Schedule B year and the USITC revision can belong to different editions. `load` fails the run when the revision's year is not the Schedule B year, or when USITC names fewer than 99% of the headings, or of the subheadings, Schedule B implies outside chapter 98. A failed run publishes nothing; rerun once both issuers are on the same edition.

## The release

`release` is the year folder and the date `sbsdf.zip` records for `econcord.txt`, such as `2026/2026-07-27`. A zip records a member's date as a local date and time with no zone; the date is taken as recorded. On 2026-11-01 Census's file records 2026-07-27 12:38, and 16:38 UTC in its extended timestamp, so the two agree on the day. A tool that shows the extended timestamp in local time far enough east, such as `unzip -l` in Australia, shows 2026-07-28.

## The NAICS join

`naics` is declared as a join to `census/naics_2022`'s `code` in the descriptor's `x-joins`, on commodity rows, not as a `schema.foreignKeys` entry: some of Census's codes are not 2022 NAICS codes. Some end in X (`33641X`), which Census's layout does not define and which reads, from the codes' shape, as digits left unspecified; Census also uses its own `910000`, `930000` and `990000` on lines such as waste and scrap, used goods and chapter 98's provisions. `measure_naics_join` (`measures/naics_join.sql`) measures commodity rows and matched rows against the fetched `census/naics_2022` Parquet and records them in the Run record alongside the input asset hashes, and `check_naics_join` (`checks/naics_join.sql`) fails the Run if no commodity line matches. The joins check in the lake workflow (`.github/workflows/lake.yml`, through `scripts/lake_check.py`) also runs `../edgar_gleif/scripts/crosswalk_join.py` against the published objects after a merge, weekly and on demand. On 2026-11-01, 9,464 of 9,779 commodity lines match.

## The agricultural flag

Census's layout calls the field "Agriculture or non-agriculture product code" and prints `0` or `1` without saying which is which. `agricultural` is true for `0`. The reading is from the data: every line of chapters 1, 2 and 4 is `0`, and every line of chapter 3, fish, which USDA's definition of agricultural products leaves out, is `1`. `load` fails the run on any third value.

## The code column

`code` and `code_display` are nominated as finetype's `geography.transportation.hs_code`; inferred from the values they are `unknown`. In finetype 0.6.69, which CI pins, the label's canonical pattern, `^\d{4}\.?\d{2}(\.?\d{2}){0,2}$`, admits the 6 and 10-digit forms, dotted or not, but not the 2-digit chapter or 4-digit heading; `describe` widens it with `|^[0-9]{2}$|^[0-9]{4}$` (pattern-fit `widened`), and `schema.finetype.json` does the same, as on `usitc/hts`. On `code` itself, `descriptor.overrides.json` then declares the shape the column holds, digits only at 2, 4, 6 or 10 digits and bounded 2 to 10; `code_display`, which is dotted, keeps the widened pattern. The line codes carry the fixed shapes the drift contract enforces, declared in the same file: `naics` four digits then two digits or X, `sitc` three digits then two digits or X, `end_use` five digits, `hitech` two digits, and `unit_1` and `unit_2` one to three uppercase letters or digits. `nominations.finetype.json` gives the reason for each nomination.

## Licence and credit

Census's works are in the public domain. The data is credited to the U.S. Census Bureau; Census's bulk file carries no endorsement notice.

## Publish

The last step publishes `census.schedule_b` into the open lake (<https://openlake.meridian.online/>), a DuckLake catalog on R2 that readers attach over https without a credential, and writes its readable copy, one Parquet file at <https://openlake.meridian.online/census/schedule_b.parquet>. Each publish upserts the table on `code`: codes Census adds are inserted, changed codes updated, and codes it no longer lists deleted, all in one snapshot a reader can time-travel back through. With all three of `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY` and `R2_ACCOUNT_ID` set, from a `.env` here (`cp .env.example .env`, fill it in; `.env` and its variants are gitignored) or from the environment, every `arc run` publishes into the live lake. `arc run --publish` only makes a missing credential fail the run instead of falling back. With any of the three unset, a plain `arc run` still succeeds: the step says it published locally, names the missing variables, and writes a lake into `build/lake/open.ducklake` that attaches and reads back offline. For local work, keep `.env` absent and the variables unset. Better still, keep the credential in a file outside the Protocol folder and export it only for the publishing command, in a subshell: `(set -a; . /path/outside/repo/openlake.env; set +a; arc run --publish)`. Readers need DuckDB 2.0 or later. An unchanged rebuild commits nothing.

`census.schedule_b` is already in the lake, so `publish` refuses a rebuild that dropped, retyped or reordered one of the live table's columns, and `check_row_count_bound` refuses a row count more than 10% from the last successful run's in this checkout ([`contracts/README.md`](../../contracts/README.md) says what it compares with, and when it has nothing to compare). [`docs/publishing.md`](../../docs/publishing.md) says what else a publisher needs first.

## Run

Needs `arc` built from arcform's `main` at the `ARC_REV` in `.github/workflows/descriptors.yml`, since the `outline` step uses `run_protocol@1`, which arc 0.3.0 does not have; `duckdb`, `uv` (for `frictionless_validate@1`) and `finetype` with its DuckDB extension (`FINETYPE_DUCKDB_EXT`): `arc run`. A cold run, with USITC's 12.6 MB export, takes about a minute.

## The step list

<!-- protocol-steps: generated from arcform.yaml by scripts/check_protocol_readme.py — do not edit this block by hand -->

All 44 steps are `sql:` models, `check:` or `measure:` steps, or typed `op:` operators from the arcform catalog. This Protocol runs no opaque `command:`/shell step.

| # | Step | How it runs |
|---|---|---|
| 1 | `fetch_schedule_b` | `op: http_fetch@1` |
| 2 | `extract_schedule_b` | `op: archive_extract@1` |
| 3 | `fetch_index` | `op: http_fetch@1` |
| 4 | `fetch_release_before` | `op: http_fetch@1` |
| 5 | `fetch_hts` | `op: http_fetch@1` |
| 6 | `fetch_release_after` | `op: http_fetch@1` |
| 7 | `fetch_naics` | `op: http_fetch@1` |
| 8 | `outline` | `op: run_protocol@1` |
| 9 | `read_outline` | `sql: models/outline.sql` |
| 10 | `load` | `sql: models/load.sql` |
| 11 | `package` | `sql: models/package.sql` |
| 12 | `export_schedule_b` | `op: parquet_export@1` |
| 13 | `describe` | `op: datapackage_describe@1` |
| 14 | `emit_descriptors` | `op: lake_descriptor@1` |
| 15 | `stamp_descriptor` | `op: parquet_export@1` |
| 16 | `measure_naics_join` | `measure: measures/naics_join.sql` |
| 17 | `check_naics_join` | `check: checks/naics_join.sql` |
| 18 | `check_inputs_code_list` | `sql: models/check_inputs_code_list.sql` |
| 19 | `check_code_list_core_columns` | `check: ../../contracts/code_list/core_columns.sql` |
| 20 | `check_code_list_non_empty` | `check: ../../contracts/code_list/non_empty.sql` |
| 21 | `check_code_list_code_unique` | `check: ../../contracts/code_list/code_unique.sql` |
| 22 | `check_code_list_required_not_null` | `check: ../../contracts/code_list/required_not_null.sql` |
| 23 | `check_code_list_parent_present` | `check: ../../contracts/code_list/parent_present.sql` |
| 24 | `check_code_list_parent_null_below_top` | `check: ../../contracts/code_list/parent_null_below_top.sql` |
| 25 | `check_code_list_depth_step` | `check: ../../contracts/code_list/depth_step.sql` |
| 26 | `check_code_list_level_set` | `check: ../../contracts/code_list/level_set.sql` |
| 27 | `check_code_list_level_depth` | `check: ../../contracts/code_list/level_depth.sql` |
| 28 | `check_code_list_single_release` | `check: ../../contracts/code_list/single_release.sql` |
| 29 | `validate` | `op: finetype_validate@1` |
| 30 | `validate_descriptor` | `op: frictionless_validate@1` |
| 31 | `check_inputs_licence` | `sql: models/check_inputs_licence.sql` |
| 32 | `check_licence_identifier` | `check: ../../contracts/licence/identifier.sql` |
| 33 | `check_licence_noncommercial_restriction` | `check: ../../contracts/licence/noncommercial_restriction.sql` |
| 34 | `check_licence_notices_table` | `check: ../../contracts/licence/notices_table.sql` |
| 35 | `check_licence_notice` | `check: ../../contracts/licence/notice.sql` |
| 36 | `check_inputs_label_agreement` | `sql: models/check_inputs_label_agreement.sql` |
| 37 | `prepare_label_agreement` | `sql: ../../contracts/label_agreement/prepare.sql` |
| 38 | `check_label_agreement_inputs_valid` | `check: ../../contracts/label_agreement/inputs_valid.sql` |
| 39 | `check_label_agreement_open_differences` | `check: ../../contracts/label_agreement/open_differences.sql` |
| 40 | `check_label_agreement_stale_reasons` | `check: ../../contracts/label_agreement/stale_reasons.sql` |
| 41 | `check_label_agreement_corrections` | `check: ../../contracts/label_agreement/corrections.sql` |
| 42 | `measure_published_rows` | `measure: measures/published_rows.sql` |
| 43 | `check_row_count_bound` | `check: ../../contracts/row_count/within_bound.sql` |
| 44 | `publish` | `op: ducklake_write@1` |

<!-- /protocol-steps -->
