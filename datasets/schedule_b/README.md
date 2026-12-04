# `census/schedule_b` — Schedule B, U.S. export classification codes

Schedule B, the U.S. Census Bureau's classification of exported goods: every ten-digit commodity Census publishes, with a row for each chapter, heading and subheading its codes imply, so a ten-digit export code rolls up to its chapter without a second source. Each commodity carries Census's units of quantity and its SITC, end-use, agricultural, NAICS and high-technology codes. Heading and subheading text comes from the U.S. International Trade Commission's HTS, which Schedule B shares down to six digits. This directory holds the dataset's three orthogonal facets:

| File | Facet | Answers |
|---|---|---|
| `arcform.yaml` (+ `models/`, `scripts/`) | **Protocol** — how it's made | run `arc run` → produces the Dataset |
| `build/datapackage.json` | **Descriptor** — what it is (built by `arc run`, not committed: the open lake holds the published copy) | schema, finetype labels, the code-list declaration, the NAICS join |
| `../registry.json` (this dataset's entry) | **Address** — how it's found | stable `uid`, `census/schedule_b`, manifest pointer |

## The Protocol

`arc run` (arcform) executes `arcform.yaml`. One **Run** → one Dataset version. The step DAG:

1. **fetch and extract** — Census's bulk file `sbsdf.zip` for the year, and `econcord.txt`, the export codes, out of it.
2. **date** (`../../scripts/member_date.py`, shared with `../hcpcs`) — the date the zip records for `econcord.txt`, written to `build/econcord_date.json`. `archive_extract` does not set a member's date on the file it writes, so the date is read from the zip's own directory.
3. **fetch the index** — the year's `index.html`, which holds the chapter titles and sections.
4. **fetch USITC** — `currentRelease`, the whole HTS as one JSON export, and `currentRelease` again, as the HTS Protocol does, so `load` can fail a run whose revision changed mid-download.
5. **outline** (`../hts/models/outline.sql`) — the HTS Protocol's own file: USITC's rows as an outline, with the text for every 2, 4, 6, 8 and 10-digit prefix.
6. **load** (`models/load.sql`) — read `econcord.txt` by fixed positions, the chapter titles and sections from the index, and build the ladder, its text and `description_full`. It holds the edition guard (below).
7. **package** (`models/package.sql`) — add the search `corpus`, hand off the terminal table.
8. **export** — write the unstamped zstd Parquet to `build/stage/`, ordered by `code`.
9. **describe** — emit the staged descriptor from the Parquet, typed by finetype with `nominations.finetype.json` and `descriptor.overrides.json` applied.
10. **derive_join_coverage** — measure the NAICS join against the published `census/naics_2022` object (below). Join coverage is re-measured on every run, because the lake descriptors it resolves the join through are re-read each time.
11. **check_code_list** — hold the Parquet to the shared code-list contract (`scripts/check_code_list.py`): the core columns, a parent one level up for every row, `depth` as the level's position.
12. **validate** — gate the Parquet against `schema.finetype.json`.
13. **stamp_descriptor** — write the finished descriptor into the Parquet's footer, and write the published `build/schedule_b.parquet` and `build/datapackage.json`. It is the only writer of both.
14. **check before publishing** — `emit_descriptors` writes every published table's descriptor, as the open lake holds it, to `build/lake_descriptors.json`. It runs before the coverage step, which resolves the tables this one joins to from the same bundle, and before the stamp, which keeps the lake's `created` when it writes the object the lake already serves. `check_before_publish` then holds the built descriptor to label agreement with them, to the frictionless reference implementation, and to `scripts/check_descriptors.py`'s rules read against the local Parquet. A failing check stops the run before publish.
15. **publish** — upsert `census.schedule_b` into the open lake on `code`, with its descriptor in the lake's `meta` schema and the readable copy at `census/schedule_b.parquet` (see *Publish*).

Produces `build/schedule_b.parquet`.

## The year

Census publishes each year's schedule in its own folder (`/schedules/b/2026/`). The Protocol's `year` param (default `2026`) is what `load` stamps into `release` and checks against USITC's revision. arc does not substitute a param into an operator's `with:`, so the year is written in four places, and a new January folder changes all four: the param's default, `fetch_schedule_b`'s URL, `fetch_index`'s URL, and the year's index source in `descriptor.overrides.json` (its path and title). `scripts/test_protocol_year.py` fails when they disagree, and `load` fails a run whose index page title ("Schedule B 2026 - Browse Chapters") names another year than the param, so `arc run --param year=2027` with the URLs left on 2026 stops rather than labelling 2026 data as 2027's.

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

`naics` is declared as a join to `census/naics_2022`'s `code` in the descriptor's `x-joins`, on commodity rows, not as a `schema.foreignKeys` entry: some of Census's codes are not 2022 NAICS codes. Some end in X (`33641X`), which Census's layout does not define and which reads, from the codes' shape, as digits left unspecified; Census also uses its own `910000`, `930000` and `990000` on lines such as waste and scrap, used goods and chapter 98's provisions. `derive_join_coverage` runs `../edgar_gleif/scripts/crosswalk_join.py --write` over the staged build and the published NAICS object, which the script downloads once and both hashes and measures, and writes `coverage` (commodity rows, and how many match), `measuredAgainst` (the NAICS object's SHA-256) and the first sentence of `cardinality` into the descriptor. The joins check in the lake workflow (`.github/workflows/lake.yml`, through `scripts/lake_check.py`) runs the same script without `--write` against the published objects after a merge, weekly and on demand. On 2026-11-01, 9,464 of 9,779 commodity lines match.

## The agricultural flag

Census's layout calls the field "Agriculture or non-agriculture product code" and prints `0` or `1` without saying which is which. `agricultural` is true for `0`. The reading is from the data: every line of chapters 1, 2 and 4 is `0`, and every line of chapter 3, fish, which USDA's definition of agricultural products leaves out, is `1`. `load` fails the run on any third value.

## The code column

`code` and `code_display` are nominated as finetype's `geography.transportation.hs_code`; inferred from the values they are `unknown`. The label's canonical pattern, `^\d{4}\.?\d{2}(\.?\d{2}){0,2}$`, admits the 6 and 10-digit forms, dotted or not, but not the 2-digit chapter or 4-digit heading; `describe` widens it with `|^[0-9]{2}$|^[0-9]{4}$` (pattern-fit `widened`), and `schema.finetype.json` does the same, as on `usitc/hts`. On `code` itself, `descriptor.overrides.json` then declares the shape the column holds, digits only at 2, 4, 6 or 10 digits and bounded 2 to 10; `code_display`, which is dotted, keeps the widened pattern. The line codes carry the fixed shapes the drift contract enforces, declared in the same file: `naics` four digits then two digits or X, `sitc` three digits then two digits or X, `end_use` five digits, `hitech` two digits, and `unit_1` and `unit_2` one to three uppercase letters or digits. `nominations.finetype.json` gives the reason for each nomination.

## Licence and credit

Census's works are in the public domain. The data is credited to the U.S. Census Bureau; Census's bulk file carries no endorsement notice.

## Publish

The last step publishes `census.schedule_b` into the open lake (<https://openlake.meridian.online/>), a DuckLake catalog on R2 that readers attach over https without a credential, and writes its readable copy, one Parquet file at <https://openlake.meridian.online/census/schedule_b.parquet>. Each publish upserts the table on `code`: codes Census adds are inserted, changed codes updated, and codes it no longer lists deleted, all in one snapshot a reader can time-travel back through. With all three of `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY` and `R2_ACCOUNT_ID` set, from a `.env` here (`cp .env.example .env`, fill it in; `.env` and its variants are gitignored) or from the environment, every `arc run` publishes into the live lake. `arc run --publish` only makes a missing credential fail the run instead of falling back. With any of the three unset, a plain `arc run` still succeeds: the step says it published locally, names the missing variables, and writes a lake into `build/lake/open.ducklake` that attaches and reads back offline. For local work, keep `.env` absent and the variables unset. Better still, keep the credential in a file outside the Protocol folder and export it only for the publishing command, in a subshell: `(set -a; . /path/outside/repo/openlake.env; set +a; arc run --publish)`. Readers need DuckDB 2.0 or later. An unchanged rebuild commits nothing.

`census.schedule_b` is already in the lake, so before a live publish check that the rebuilt table still has the live table's shape: `python scripts/check_lake_shape.py --catalog https://openlake.meridian.online/catalog/open.ducklake --table census.schedule_b --parquet datasets/schedule_b/build/schedule_b.parquet` from the repository root must print `shape ok`. [`docs/publishing.md`](../../docs/publishing.md) says what else a publisher needs first.

## Run

Needs the `arc` binary, `duckdb`, `uv` (for the six Python steps) and `finetype` with its DuckDB extension (`FINETYPE_DUCKDB_EXT`): `arc run`. A cold run, with USITC's 12.6 MB export, takes about a minute.

## The step list

<!-- protocol-steps: generated from arcform.yaml by scripts/check_protocol_readme.py — do not edit this block by hand -->

All 31 steps are `sql:` models, `check:` or `measure:` steps, or typed `op:` operators from the arcform catalog. This Protocol runs no opaque `command:`/shell step.

| # | Step | How it runs |
|---|---|---|
| 1 | `fetch_schedule_b` | `op: http_fetch@1` |
| 2 | `extract_schedule_b` | `op: archive_extract@1` |
| 3 | `date_schedule_b` | `op: uv@1` |
| 4 | `fetch_index` | `op: http_fetch@1` |
| 5 | `fetch_release_before` | `op: http_fetch@1` |
| 6 | `fetch_hts` | `op: http_fetch@1` |
| 7 | `fetch_release_after` | `op: http_fetch@1` |
| 8 | `fetch_naics` | `op: http_fetch@1` |
| 9 | `outline` | `sql: ../hts/models/outline.sql` |
| 10 | `load` | `sql: models/load.sql` |
| 11 | `package` | `sql: models/package.sql` |
| 12 | `export_schedule_b` | `op: parquet_export@1` |
| 13 | `describe` | `op: datapackage_describe@1` |
| 14 | `emit_descriptors` | `op: uv@1` |
| 15 | `measure_naics_join` | `measure: measures/naics_join.sql` |
| 16 | `check_naics_join` | `check: checks/naics_join.sql` |
| 17 | `check_inputs_code_list` | `sql: models/check_inputs_code_list.sql` |
| 18 | `check_code_list_core_columns` | `check: ../../contracts/code_list/core_columns.sql` |
| 19 | `check_code_list_non_empty` | `check: ../../contracts/code_list/non_empty.sql` |
| 20 | `check_code_list_code_unique` | `check: ../../contracts/code_list/code_unique.sql` |
| 21 | `check_code_list_required_not_null` | `check: ../../contracts/code_list/required_not_null.sql` |
| 22 | `check_code_list_parent_present` | `check: ../../contracts/code_list/parent_present.sql` |
| 23 | `check_code_list_parent_null_below_top` | `check: ../../contracts/code_list/parent_null_below_top.sql` |
| 24 | `check_code_list_depth_step` | `check: ../../contracts/code_list/depth_step.sql` |
| 25 | `check_code_list_level_set` | `check: ../../contracts/code_list/level_set.sql` |
| 26 | `check_code_list_level_depth` | `check: ../../contracts/code_list/level_depth.sql` |
| 27 | `check_code_list_single_release` | `check: ../../contracts/code_list/single_release.sql` |
| 28 | `validate` | `op: finetype_validate@1` |
| 29 | `stamp_descriptor` | `op: uv@1` |
| 30 | `check_before_publish` | `op: uv@1` |
| 31 | `publish` | `op: ducklake_write@1` |

<!-- /protocol-steps -->
