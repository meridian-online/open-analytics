# `welsh_government/wimd` - Welsh Index of Multiple Deprivation 2025, by LSOA

The Welsh Index of Multiple Deprivation (WIMD) 2025, the official measure of relative deprivation for small areas in Wales, from the Welsh Government: one row per 2021 Lower layer Super Output Area (LSOA), 1,917 in all, with its rank, decile, quintile, quartile and deprivation group on the index, its rank and decile on each of the eight domains, and its rank on each of eight sub-domains. Rank 1 and decile 1 are the most deprived. `lsoa_code` matches `lsoa21_code` in `ons/postcodes_gb`, so a postcode in Wales can be given the deprivation of the area it falls in. This directory holds the dataset's three orthogonal facets:

| File | Facet | Answers |
|---|---|---|
| `arcform.yaml` (+ `models/`) | **Protocol** - how it's made | run `arc run` → produces the Dataset |
| `build/datapackage.json` | **Descriptor** - what it is (built by `arc run`, not committed: the open lake holds the published copy) | schema, finetype labels, the licence notice |
| `../registry.json` (this dataset's entry) | **Address** - how it's found | stable `uid`, `welsh_government/wimd`, catalogue pointer |

It is a plain table, not a code list: an LSOA has a name but no description text or hierarchy, so the code-list contract does not apply. It has one primary key, `lsoa_code`, a `release` column with one value, and is exported in key order.

## The Protocol

`arc run` (arcform) executes `arcform.yaml`. One **Run** → one Dataset version. The step DAG:

1. **fetch** - three files from the API of StatsWales, the Welsh Government's statistics service: the ranks and groupings on the index and its domains (`ranks.csv`, 4.0 MB), the ranks on the sub-domains (`sub_domain_ranks.csv`, 1.0 MB), and the first dataset's list of areas, each LSOA under its local authority (`areas.json`, 0.3 MB). Each request asks for English, since the service also answers in Welsh.
2. **load** (`models/load.sql`) - read both CSV files with every field as text, check every value (see below), turn one value a line into one row per LSOA, and join each LSOA's local authority. Stamps `release` as `2025`.
3. **export** - write the zstd Parquet to `build/stage/`, ordered by `lsoa_code`.
4. **describe** - emit the descriptor from the Parquet, typed by finetype with `nominations.finetype.json` and `descriptor.overrides.json` applied.
5. **stamp_descriptor** - write the published `build/wimd.parquet` with the finished descriptor in its footer, and `build/datapackage.json` beside it.
6. **validate** - gate the published Parquet against `schema.finetype.json`.
7. **check before publishing** - `emit_descriptors` (arc's `lake_descriptor@1`) reads the open lake: every published table's descriptor to `build/lake_descriptors.json`, and this Protocol's own to `build/published/`, which the stamp reads to keep the lake's `created` when it writes the object the lake already serves. `validate_descriptor` (`frictionless_validate@1`) validates the built descriptor through the Frictionless reference implementation, and shared `check:` steps under `contracts/licence/` and `contracts/label_agreement/` enforce the licence rules and strict label agreement against the lake bundle. `check_row_count_bound` holds the row count within 10% of the last successful run's. A failing check stops the run before publish.
8. **publish** - upsert `welsh_government.wimd` into the open lake on `lsoa_code`, with its descriptor in the lake's `meta` schema and the readable copy at `welsh_government/wimd.parquet` (see *Publish*).

Produces `build/wimd.parquet`.

<!-- protocol-steps: generated from arcform.yaml by scripts/check_protocol_readme.py — do not edit this block by hand -->

All 24 steps are `sql:` models, `check:` or `measure:` steps, or typed `op:` operators from the arcform catalog. This Protocol runs no opaque `command:`/shell step.

| # | Step | How it runs |
|---|---|---|
| 1 | `fetch_ranks` | `op: http_fetch@1` |
| 2 | `fetch_sub_domain_ranks` | `op: http_fetch@1` |
| 3 | `fetch_areas` | `op: http_fetch@1` |
| 4 | `load` | `sql: models/load.sql` |
| 5 | `export_wimd` | `op: parquet_export@1` |
| 6 | `describe` | `op: datapackage_describe@1` |
| 7 | `emit_descriptors` | `op: lake_descriptor@1` |
| 8 | `stamp_descriptor` | `op: parquet_export@1` |
| 9 | `validate` | `op: finetype_validate@1` |
| 10 | `validate_descriptor` | `op: frictionless_validate@1` |
| 11 | `check_inputs_licence` | `sql: models/check_inputs_licence.sql` |
| 12 | `check_licence_identifier` | `check: ../../contracts/licence/identifier.sql` |
| 13 | `check_licence_noncommercial_restriction` | `check: ../../contracts/licence/noncommercial_restriction.sql` |
| 14 | `check_licence_notices_table` | `check: ../../contracts/licence/notices_table.sql` |
| 15 | `check_licence_notice` | `check: ../../contracts/licence/notice.sql` |
| 16 | `check_inputs_label_agreement` | `sql: models/check_inputs_label_agreement.sql` |
| 17 | `prepare_label_agreement` | `sql: ../../contracts/label_agreement/prepare.sql` |
| 18 | `check_label_agreement_inputs_valid` | `check: ../../contracts/label_agreement/inputs_valid.sql` |
| 19 | `check_label_agreement_open_differences` | `check: ../../contracts/label_agreement/open_differences.sql` |
| 20 | `check_label_agreement_stale_reasons` | `check: ../../contracts/label_agreement/stale_reasons.sql` |
| 21 | `check_label_agreement_corrections` | `check: ../../contracts/label_agreement/corrections.sql` |
| 22 | `measure_published_rows` | `measure: measures/published_rows.sql` |
| 23 | `check_row_count_bound` | `check: ../../contracts/row_count/within_bound.sql` |
| 24 | `publish` | `op: ducklake_write@1` |

<!-- /protocol-steps -->

## The source and the release

The Welsh Government published WIMD 2025 on 27 November 2025: <https://www.gov.wales/welsh-index-multiple-deprivation-2025>. StatsWales holds it as datasets, each with an id and an open API, and says neither of the two used here is expected to be updated:

- [index and domain ranks and groups](https://stats.gov.wales/en-GB/9706edd9-73ad-4902-bb12-7ccd7038626e), last revised on 6 February 2026 for formatting;
- [sub-domain ranks](https://stats.gov.wales/en-GB/8a91ae81-3372-4b32-ac16-c22e42044866), last revised the same day.

The same index and domain ranks are in an OpenDocument spreadsheet on the release page. The API is used because DuckDB reads its CSV directly. On 2026-12-23 the two agreed on every rank and local authority of all 1,917 LSOAs, and on every name once trimmed.

The ids are the 2025 edition's, so `load.sql` stamps `release` as `2025`. The table's name carries no year: a later edition replaces the rows, and `release` says which edition they are. That is a change a person makes, not a refresh, because a new edition's ranks do not compare with this one's: it is new ids in `arcform.yaml`, a new `release`, rank bound and rank bands in `load.sql`, and new sources, counts and descriptions in `descriptor.overrides.json` and `schema.finetype.json`.

## What a row is

One 2021 LSOA in Wales: its code and name, the code and name of its local authority, then its ranks and groupings, and the release.

| Columns | From the Welsh Government's |
|---|---|
| `wimd_rank`, `wimd_decile`, `wimd_quintile`, `wimd_quartile`, `wimd_group` | the index, the eight domains combined |
| `income_*`, `employment_*`, `health_*`, `education_*`, `access_to_services_*`, `housing_*`, `community_safety_*`, `physical_environment_*` (`_rank` and `_decile`) | the eight domains, weighted 22%, 20%, 15%, 14%, 10%, 9%, 5% and 5% |
| `physical_access_rank`, `digital_access_rank` | the sub-domains of Access to Services |
| `housing_availability_rank`, `housing_conditions_rank` | the sub-domains of Housing |
| `air_quality_rank`, `flood_risk_rank`, `green_space_rank`, `noise_pollution_rank` | the sub-domains of Physical Environment |

How to read them, as the Welsh Government's guidance and technical reports set out:

- **Rank 1 is the most deprived.** A rank runs from 1 to 1,917, a decile from 1 to 10, a quintile from 1 to 5 and a quartile from 1 to 4.
- **The deprivation groups are uneven on purpose**: the most deprived 10%, the next 10%, the next 10%, the next 20%, and the least deprived 50%.
- **The index is relative.** It orders Wales's small areas against each other. It does not say how deprived an area is, not everyone in a deprived area is deprived, and an area that is not deprived is not necessarily affluent.
- **The four nations' indices do not compare.** Their areas, indicators and dates differ, so a rank here is not to be put beside one in `mhclg/imd_england`.
- **Two sub-domains end in a long tie.** 955 LSOAs share rank 1,917 on `digital_access_rank` and 284 on `flood_risk_rank`: the Welsh Government gives the last rank to every area with none of what the sub-domain measures.

Two things are left out:

- **Each domain's quintile, quartile and deprivation group.** The load checks them and they follow from the domain's rank by the bands in `models/load.sql`.
- **The scores**, which the Welsh Government publishes in a separate spreadsheet. It calls them "a stage in the construction of the Index and not a product" and says they hold no more information on levels of deprivation than the ranks do.

Measured on the files fetched on 2026-12-23: 1,917 rows, each LSOA once, in 22 local authorities, the same 1,917 codes as `lsoa21_code` holds for Wales in `ons/postcodes_gb`; no missing value; `wimd_rank` unique.

## What `load` refuses

The run fails on any of these, each with an `error()` naming what it found:

- a header that differs from the six expected names, which is also what the Welsh-language file has;
- a line that does not have six fields, which DuckDB's reader refuses;
- a file of ranks with no LSOA rows;
- an area code that is not `W01` (an LSOA) or `W06` (a local authority) and six digits;
- a local authority line that carries a value. The files list each of the 22 with "Not available", since the index is not made for them, and those lines are left out;
- a domain, sub-domain or kind of value the model does not name;
- a value that is not a whole number in its range;
- an LSOA with a value repeated or missing, in either file;
- a decile, quintile, quartile or deprivation group that is not the one the Welsh Government's rank bands give;
- an LSOA with no name, or two;
- an LSOA in no local authority, or in two, or a local authority with a malformed code or no name.

A name is trimmed, since StatsWales has one with a space after it (`Llanfoist Fawr 1`).

## Labels

Every column is nominated. finetype has no type for ONS's geography codes, so `lsoa_code` and `local_authority_code` are nominated as `representation.identifier.alphanumeric_id`, as `mhclg/imd_england`'s are, and `descriptor.overrides.json` declares their shapes. The two names are nominated as `geography.location.region`, and every rank and grouping as `representation.numeric.integer_number`. `nominations.finetype.json` gives each reason.

## Licence

The Welsh Government releases the index under the Open Government Licence v3.0 and specifies no attribution statement of its own, so the descriptor carries the licence's default statement after a line naming the source, on its `licenses` entry and verbatim in its description:

> Source: Welsh Government, Welsh Index of Multiple Deprivation 2025. Contains public sector information licensed under the Open Government Licence v3.0.

The entry's `x-changes` says what Meridian did. The Welsh Government does not endorse this table, and the description says so. [`docs/licence-notices.md`](../../docs/licence-notices.md) says how a descriptor carries a notice.

## Tests

`tests.yaml` holds the Protocol's tests, which `arc test` runs from this folder against the cut-down copies of StatsWales' files in `testdata/` (see `testdata/README.md`): each test runs the real steps in a copy of the Protocol, with the fixtures in place of the fetches and the publish left out. One case builds the fixture and holds the table to inline checks (row counts, the columns and their types, no NULL, one LSOA column by column, the most and least deprived LSOA, a quoted name, a trimmed name, tied ranks); nineteen breaks rewrite a fixture with SQL and show `load` refuses it with its own message; and one case runs the checks before publish on the full table's descriptor. CI's `protocol-tests` job runs them at the arc revision the workflow pins.

## Publish

The last step publishes `welsh_government.wimd` into the open lake (<https://openlake.meridian.online/>), a DuckLake catalog on R2 that readers attach over https without a credential, and writes its readable copy, one Parquet file at <https://openlake.meridian.online/welsh_government/wimd.parquet>. Each publish upserts the table on `lsoa_code` in one snapshot a reader can time-travel back through. With all three of `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY` and `R2_ACCOUNT_ID` set, from a `.env` here (`cp .env.example .env`, fill it in; `.env` and its variants are gitignored) or from the environment, every `arc run` publishes into the live lake. `arc run --publish` only makes a missing credential fail the run instead of falling back. With any of the three unset, a plain `arc run` still succeeds: the step says it published locally, names the missing variables, and writes a lake into `build/lake/open.ducklake` that attaches and reads back offline. For local work, keep `.env` absent and the variables unset. Better still, keep the credential in a file outside the Protocol folder and export it only for the publishing command, in a subshell: `(set -a; . /path/outside/repo/openlake.env; set +a; arc run --publish)`. Readers need DuckDB 2.0 or later. An unchanged rebuild commits nothing. [`docs/publishing.md`](../../docs/publishing.md) says what else a publisher needs first.

## Run

Needs the `arc` binary at a revision with `arc test` (the `ARC_REV` in `.github/workflows/descriptors.yml`), `duckdb`, `uv` (for `frictionless_validate@1`), and `finetype` with its DuckDB extension (`FINETYPE_DUCKDB_EXT`): `arc run`, and `arc test` for the tests. The full run takes about a minute.
