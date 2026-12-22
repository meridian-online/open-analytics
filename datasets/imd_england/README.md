# `mhclg/imd_england` - English Indices of Deprivation 2025, by LSOA

The English Indices of Deprivation 2025, the official measure of relative deprivation for small areas in England, from the Ministry of Housing, Communities and Local Government (MHCLG): one row per 2021 Lower layer Super Output Area (LSOA), 33,755 in all, with the score, rank and decile of the Index of Multiple Deprivation (IMD), of its seven domains, of the two supplementary indices for children and older people, and of the six sub-domains, and the mid-2022 population figures MHCLG publishes for weighting. Rank 1 and decile 1 are the most deprived. `lsoa_code` matches `lsoa21_code` in `ons/postcodes_gb`, so a postcode in England can be given the deprivation of the area it falls in. This directory holds the dataset's three orthogonal facets:

| File | Facet | Answers |
|---|---|---|
| `arcform.yaml` (+ `models/`) | **Protocol** - how it's made | run `arc run` → produces the Dataset |
| `build/datapackage.json` | **Descriptor** - what it is (built by `arc run`, not committed: the open lake holds the published copy) | schema, finetype labels, the licence notice |
| `../registry.json` (this dataset's entry) | **Address** - how it's found | stable `uid`, `mhclg/imd_england`, catalogue pointer |

It is a plain table, not a code list: an LSOA has a name but no description text or hierarchy, so the code-list contract does not apply. It has one primary key, `lsoa_code`, a `release` column with one value, and is exported in key order.

## The Protocol

`arc run` (arcform) executes `arcform.yaml`. One **Run** → one Dataset version. The step DAG:

1. **fetch** - File 7 of MHCLG's release, `File_7_IoD2025_All_Ranks_Scores_Deciles_Population_Denominators.csv` (9.9 MB).
2. **load** (`models/load.sql`) - read the file with no header, every field as text; hold its first line to the 56 expected column names; take the columns by position, check every value and type it (see below). Stamps `release` as `2025`.
3. **export** - write the zstd Parquet to `build/stage/`, ordered by `lsoa_code`.
4. **describe** - emit the descriptor from the Parquet, typed by finetype with `nominations.finetype.json` and `descriptor.overrides.json` applied.
5. **stamp_descriptor** - write the published `build/imd_england.parquet` with the finished descriptor in its footer, and `build/datapackage.json` beside it.
6. **validate** - gate the published Parquet against `schema.finetype.json`.
7. **check before publishing** - `emit_descriptors` (arc's `lake_descriptor@1`) reads the open lake: every published table's descriptor to `build/lake_descriptors.json`, and this Protocol's own to `build/published/`, which the stamp reads to keep the lake's `created` when it writes the object the lake already serves. `validate_descriptor` (`frictionless_validate@1`) validates the built descriptor through the Frictionless reference implementation, and shared `check:` steps under `contracts/licence/` and `contracts/label_agreement/` enforce the licence rules and strict label agreement against the lake bundle. `check_row_count_bound` holds the row count within 10% of the last successful run's. A failing check stops the run before publish.
8. **publish** - upsert `mhclg.imd_england` into the open lake on `lsoa_code`, with its descriptor in the lake's `meta` schema and the readable copy at `mhclg/imd_england.parquet` (see *Publish*).

Produces `build/imd_england.parquet`.

<!-- protocol-steps: generated from arcform.yaml by scripts/check_protocol_readme.py — do not edit this block by hand -->

All 22 steps are `sql:` models, `check:` or `measure:` steps, or typed `op:` operators from the arcform catalog. This Protocol runs no opaque `command:`/shell step.

| # | Step | How it runs |
|---|---|---|
| 1 | `fetch_file_7` | `op: http_fetch@1` |
| 2 | `load` | `sql: models/load.sql` |
| 3 | `export_imd_england` | `op: parquet_export@1` |
| 4 | `describe` | `op: datapackage_describe@1` |
| 5 | `emit_descriptors` | `op: lake_descriptor@1` |
| 6 | `stamp_descriptor` | `op: parquet_export@1` |
| 7 | `validate` | `op: finetype_validate@1` |
| 8 | `validate_descriptor` | `op: frictionless_validate@1` |
| 9 | `check_inputs_licence` | `sql: models/check_inputs_licence.sql` |
| 10 | `check_licence_identifier` | `check: ../../contracts/licence/identifier.sql` |
| 11 | `check_licence_noncommercial_restriction` | `check: ../../contracts/licence/noncommercial_restriction.sql` |
| 12 | `check_licence_notices_table` | `check: ../../contracts/licence/notices_table.sql` |
| 13 | `check_licence_notice` | `check: ../../contracts/licence/notice.sql` |
| 14 | `check_inputs_label_agreement` | `sql: models/check_inputs_label_agreement.sql` |
| 15 | `prepare_label_agreement` | `sql: ../../contracts/label_agreement/prepare.sql` |
| 16 | `check_label_agreement_inputs_valid` | `check: ../../contracts/label_agreement/inputs_valid.sql` |
| 17 | `check_label_agreement_open_differences` | `check: ../../contracts/label_agreement/open_differences.sql` |
| 18 | `check_label_agreement_stale_reasons` | `check: ../../contracts/label_agreement/stale_reasons.sql` |
| 19 | `check_label_agreement_corrections` | `check: ../../contracts/label_agreement/corrections.sql` |
| 20 | `measure_published_rows` | `measure: measures/published_rows.sql` |
| 21 | `check_row_count_bound` | `check: ../../contracts/row_count/within_bound.sql` |
| 22 | `publish` | `op: ducklake_write@1` |

<!-- /protocol-steps -->

## The source and the release

MHCLG published the English Indices of Deprivation 2025 on 30 October 2025 and last updated the release on 17 November 2025: <https://www.gov.uk/government/statistics/english-indices-of-deprivation-2025>. File 7, "All ranks, scores, deciles and population denominators", is the release's one CSV and holds every LSOA-level figure the other files split between them.

GOV.UK serves each edition's files at their own addresses, so `arcform.yaml` names the 2025 edition's File 7 and `load.sql` stamps `release` as `2025`. The table's name carries no year: a later edition replaces the rows, and `release` says which edition they are. That is a change a person makes, not a refresh, because a new edition's ranks do not compare with this one's: it is a new URL in `arcform.yaml`, a new `release` and rank bound in `load.sql`, and new sources, counts and descriptions in `descriptor.overrides.json` and `schema.finetype.json`.

## What a row is

One 2021 LSOA in England: its code and name, the code and name of its local authority district on 2024 boundaries, then for each of sixteen indices a score, a rank and a decile, four population figures, and the release.

| Columns | From MHCLG's |
|---|---|
| `imd_*` | Index of Multiple Deprivation (IMD), the seven domains combined |
| `income_*`, `employment_*`, `education_*`, `health_*`, `crime_*`, `housing_barriers_*`, `living_environment_*` | the seven domains: Income; Employment; Education, Skills and Training; Health Deprivation and Disability; Crime; Barriers to Housing and Services; Living Environment |
| `idaci_*`, `idaopi_*` | the supplementary indices: Income Deprivation Affecting Children, and Affecting Older People |
| `children_young_people_*`, `adult_skills_*` | the sub-domains of Education, Skills and Training |
| `geographical_barriers_*`, `wider_barriers_*` | the sub-domains of Barriers to Housing and Services |
| `indoors_*`, `outdoors_*` | the sub-domains of Living Environment |
| `population_total`, `population_children_0_15`, `population_older_60_plus`, `population_working_age_18_66` | the mid-2022 population denominators |

How to read them, as MHCLG's release and its frequently asked questions set out:

- **Rank 1 and decile 1 are the most deprived.** A rank runs from 1 to 33,755 and a decile from 1 (the most deprived 10% of LSOAs) to 10.
- **The indices are relative.** They order England's small areas against each other. They do not say how deprived an area is, and not everyone in a deprived area is deprived.
- **Four scores are rates.** `income_score`, `employment_score`, `idaci_score` and `idaopi_score` are the proportion of the relevant population experiencing that deprivation, from 0 to 1, and can be compared directly. The other scores have no unit, and MHCLG recommends their ranks and deciles instead.
- **Ranks are finer than scores.** MHCLG ranks on unrounded scores and publishes scores to three decimal places.
- **Editions are not a time series.** The 2025 edition uses new data, methods and areas, so its ranks do not compare with the 2019 edition's, and the indices do not compare with those of Scotland, Wales or Northern Ireland.

Measured on the file fetched on 2026-12-22: 33,755 rows, each LSOA once, in 296 districts; no empty field; `imd_rank` unique, while a few LSOAs share a rank on some other indices.

## What `load` refuses

The run fails on any of these, each with an `error()` naming what it found:

- a header that differs from the 56 expected names in any position. One of MHCLG's names is cut short in the file (column 37 ends `of LSO`), and it is expected exactly as the file has it, so a repaired header is also refused until a person has looked;
- a file with no LSOA rows;
- a line that does not have 56 fields, which DuckDB's reader refuses;
- an LSOA code that is not `E01` and six digits, or a repeated one;
- an LSOA or a district with no name, a district code that is not `E06` to `E09` and six digits, or a district code under two names;
- a score that is not a number, or one of the four rates outside 0 to 1;
- a rank that is not a whole number from 1 to 33,755, or a decile that is not one from 1 to 10;
- a population that is not a whole number.

## Labels

finetype has no type for ONS's geography codes, so `lsoa_code` and `local_authority_code` are nominated as `representation.identifier.alphanumeric_id`, and `descriptor.overrides.json` declares their shapes. The two names are nominated as `geography.location.region`, as the names of administrative divisions are in other tables. Every rank is nominated as `representation.numeric.integer_number`: inferred, finetype labels most rank columns a row counter and the rest a whole number, moving with the sample. `nominations.finetype.json` gives each reason.

## Licence

MHCLG releases the indices under the Open Government Licence v3.0 and specifies no attribution statement of its own, so the descriptor carries the licence's default statement after a line naming the source, on its `licenses` entry and verbatim in its description:

> Source: Ministry of Housing, Communities and Local Government, English Indices of Deprivation 2025. Contains public sector information licensed under the Open Government Licence v3.0.

The entry's `x-changes` says what Meridian did: renamed the columns, added `release` and sorted the rows, with every row and value kept as published. MHCLG does not endorse this table, and the description says so. [`docs/licence-notices.md`](../../docs/licence-notices.md) says how a descriptor carries a notice.

## Tests

`tests.yaml` holds the Protocol's tests, which `arc test` runs from this folder against the cut-down copy of File 7 in `testdata/` (see `testdata/README.md`): each test runs the real steps in a copy of the Protocol, with the fixture in place of the fetch and the publish left out. One case builds the fixture and holds the table to inline checks (row counts, the columns and their types, no NULL, the file's first line column by column, a quoted district name, the most and least deprived LSOA, tied ranks, ranges); fourteen breaks rewrite the fixture with SQL and show `load` refuses it with its own message; and one case runs the checks before publish on the full table's descriptor. CI's `protocol-tests` job runs them at the arc revision the workflow pins.

## Publish

The last step publishes `mhclg.imd_england` into the open lake (<https://openlake.meridian.online/>), a DuckLake catalog on R2 that readers attach over https without a credential, and writes its readable copy, one Parquet file at <https://openlake.meridian.online/mhclg/imd_england.parquet>. Each publish upserts the table on `lsoa_code` in one snapshot a reader can time-travel back through. With all three of `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY` and `R2_ACCOUNT_ID` set, from a `.env` here (`cp .env.example .env`, fill it in; `.env` and its variants are gitignored) or from the environment, every `arc run` publishes into the live lake. `arc run --publish` only makes a missing credential fail the run instead of falling back. With any of the three unset, a plain `arc run` still succeeds: the step says it published locally, names the missing variables, and writes a lake into `build/lake/open.ducklake` that attaches and reads back offline. For local work, keep `.env` absent and the variables unset. Better still, keep the credential in a file outside the Protocol folder and export it only for the publishing command, in a subshell: `(set -a; . /path/outside/repo/openlake.env; set +a; arc run --publish)`. Readers need DuckDB 2.0 or later. An unchanged rebuild commits nothing. [`docs/publishing.md`](../../docs/publishing.md) says what else a publisher needs first.

## Run

Needs the `arc` binary at a revision with `arc test` (the `ARC_REV` in `.github/workflows/descriptors.yml`), `duckdb`, `uv` (for `frictionless_validate@1`), and `finetype` with its DuckDB extension (`FINETYPE_DUCKDB_EXT`): `arc run`, and `arc test` for the tests. The full run over MHCLG's file takes a few minutes, most of it in `validate`; the tests take about four minutes.
