# `zcta_2020`: the Census Bureau's 2020 ZCTAs, and the American Community Survey's headline figures for them

Two tables keyed on the five-digit code of a 2020 ZIP Code Tabulation Area (ZCTA), built in one Run from Census Bureau bulk files, for joining to a postcode column:

| Table | Address | Job | Rows (2026-12-22) |
|---|---|---|---|
| `zcta_2020` | `census/zcta_2020` | one row per ZCTA: its land and water area and the latitude and longitude of Census's internal point, from the 2026 Gazetteer | 33,791 |
| `acs_zcta` | `census/acs_zcta` | one row per ZCTA the American Community Survey's 5-year release for 2020 to 2024 tabulates: population, median age, households, income, poverty, housing units and tenure, home value, rent and educational attainment, with Census's margins of error | 33,772 |

A ZCTA is Census's approximation of the area a USPS ZIP Code delivers to, built from census blocks. It is not a ZIP Code, not every ZIP Code has one, and neither table uses USPS data. "ZIP Code" is a USPS trademark, which is why the tables are named for ZCTAs. Every `acs_zcta.zcta` is a `zcta_2020.zcta`, and `acs_zcta`'s descriptor declares that as a foreign key. This directory holds the tables' facets:

| File | Facet | Answers |
|---|---|---|
| `arcform.yaml` (+ `models/`) | **Protocol**: how they're made | run `arc run` → produces the two tables |
| `build/<table>.datapackage.json` | **Descriptor**: what each is (built by `arc run`, not committed: the open lake holds the published copies) | schema, finetype labels |
| `<table>.overrides.json`, `<table>.nominations.finetype.json`, `<table>.schema.finetype.json` | the descriptor's inputs | the curated half, the declared finetype labels, the drift contract |

## The Protocol

`arc run` (arcform) executes `arcform.yaml`. One **Run** → one version of each table. The step DAG:

1. **fetch**: the Gazetteer's ZCTA file (`2026_Gaz_zcta_national.zip`, about 0.9 MB) and eleven files of the ACS 5-year table-based summary file (`acsdt5y2024-<table>.dat`, 17 MB to 92 MB each, about 340 MB together), one `http_fetch` step each.
2. **extract**: the Gazetteer's pipe-delimited file from its zip.
3. **load** (`models/load.sql`): read each file as whole lines split on `|`, check its header and every ZCTA line's shape, and build both tables (see below). Stamps each table's `release` from its files' names.
4. **export**: write each table's zstd Parquet to `build/stage/`, ordered by `zcta`.
5. **describe**: emit each descriptor from its Parquet, typed by finetype with the table's nominations and overrides applied. `describe_acs_zcta` also reads the staged `zcta_2020` Parquet and checks the foreign key against it.
6. **stamp**: write each published `build/<table>.parquet` with its finished descriptor in the footer, and `build/<table>.datapackage.json` beside it.
7. **validate**: gate each published Parquet against its `<table>.schema.finetype.json`.
8. **check before publishing**: `emit_descriptors` and `emit_acs_zcta` (arc's `lake_descriptor@1`) read the open lake: every published table's descriptor to `build/lake_descriptors.json`, and each of this Protocol's own to `build/published/`. Each `validate_descriptor_*` step (`frictionless_validate@1`) validates its built descriptor through the Frictionless reference implementation, and shared `check:` steps under `contracts/licence/` and `contracts/label_agreement/` enforce the licence rules and strict label agreement, each built descriptor as a package named by its table, against the lake bundle and `datasets/label-agreement.json`. Data-to-descriptor checks and overrides enforcement already ran in `describe_*`, and `publish` under `on_descriptor_change: fail` refuses dropping a curated constraint. A failing check stops the run before publish.
9. **publish** (`ducklake_write`): write the two tables into the open lake as one snapshot, each upserted on `zcta`, with each descriptor in the lake's `meta` schema and a readable Parquet copy per table at `census/<table>.parquet` (see *Publish*).

Produces `build/zcta_2020.parquet` (about 1.0 MB) and `build/acs_zcta.parquet` (about 1.7 MB).

## The sources and the releases

Both sources are bulk files on `www2.census.gov`. The Census data API, and its terms of service, are not used.

- **Gazetteer.** `2026_Gaz_zcta_national.txt`, one line per ZCTA: `GEOID|GEOIDFQ|ALAND|AWATER|ALAND_SQMI|AWATER_SQMI|INTPTLAT|INTPTLONG`. The ZCTAs are the areas of the 2020 Census in every Gazetteer vintage; the vintage is the year of the file. Census prints a whole number of square miles with a trailing point (`0.`) and an eastern longitude with a plus sign (`+144.751149`), and `load` reads both as numbers.
- **ACS.** One file per table, each holding the table for every geography Census tabulates, about 540,000 to 620,000 lines: `GEO_ID`, then for each line of the table its estimate (`<TABLE>_E<line>`) and its margin of error (`<TABLE>_M<line>`). A ZCTA's `GEO_ID` is `860Z200US` and its five digits, 860 being Census's summary level for ZCTAs. `load` keeps the lines whose `GEO_ID` starts `860` and leaves every other geography out.

`zcta_2020.release` is `<year> Gazetteer` (`2026 Gazetteer`) and `acs_zcta.release` is the release's five years (`2020-2024`), each read from the files' names, so neither can disagree with the files the rows came from. `acs_zcta` carries no year in its name: a later release replaces the rows, and `release` says which it is. Census names each file for its vintage, and arc does not substitute a param into an operator's `with:`, so a new vintage changes literals in `arcform.yaml`: each fetch's URL and `out`, and for the Gazetteer the member in `extract_gazetteer`; `load`'s `depends_on` names the same paths. Update the sources and the wording in both overrides files at the same time, and check the line numbers below against the new release's table shells.

## What a row of `acs_zcta` is

The rows are the ZCTA lines of B01003, total population. The other ten tables are joined to them, since some tabulate fewer ZCTAs: B19301, per capita income, holds 33,303 of the 33,772, and the other 469 have NULL there.

| Column | From |
|---|---|
| `zcta` | the last five characters of `GEO_ID` |
| `population`, `population_moe` | B01003 line 1 |
| `median_age`, `median_age_moe` | B01002 line 1 |
| `households`, `households_moe` | B11001 line 1 |
| `median_household_income`, `median_household_income_moe` | B19013 line 1 |
| `per_capita_income`, `per_capita_income_moe` | B19301 line 1 |
| `poverty_universe`, `below_poverty` | C17002 line 1; lines 2 and 3 summed (a ratio of income to poverty level under .50, and .50 to .99) |
| `housing_units`, `housing_units_moe` | B25001 line 1 |
| `occupied_housing_units`, `owner_occupied`, `renter_occupied` | B25003 lines 1, 2 and 3 |
| `median_home_value`, `median_home_value_moe` | B25077 line 1 |
| `median_gross_rent`, `median_gross_rent_moe` | B25064 line 1 |
| `population_25_plus`, `bachelors_or_higher` | B15003 line 1; lines 22 to 25 summed (bachelor's, master's, professional school and doctorate degree) |
| `release` | the files' names |

The line numbers were checked against Census's table shells for the release (`ACS20245YR_Table_Shells.txt`). Every figure is a whole number but `median_age` and its margin, which Census gives to one decimal place. Dollar figures are in 2024 inflation-adjusted dollars.

**Sentinels.** Census writes a figure it cannot give as one of six large negative numbers (`-666666666`, `-222222222`, `-333333333`, `-555555555`, `-888888888`, `-999999999`). Each becomes NULL, in an estimate or a margin of error. Four of them occur in these lines of the 2020 to 2024 release:

- `-666666666` with a margin of `-222222222`: a median or per capita income Census could not compute, mostly for want of sample (952 ZCTAs have no `median_age`, 3,225 no `median_household_income`).
- `-555555555`: the margin of an estimate Census calls controlled, set to an independent population estimate. `population_moe` is NULL for 13 ZCTAs.
- `-333333333`: the margin of a median that lies beyond the end of the range Census reports. The estimate keeps Census's figure for that end (`median_household_income` 250001 or 2499, `median_home_value` 2000001 or 9999, `median_gross_rent` 3501 or 99) and the margin is NULL. The descriptor says to read these as bounds.

**Sums.** `below_poverty` and `bachelors_or_higher` are Meridian's sums of Census's lines, not figures Census publishes, and carry no margin of error: the margin of a sum is not the sum of the margins. The descriptor says so.

**Coverage.** 19 ZCTAs of `zcta_2020` have no row in `acs_zcta`: the 17 of the U.S. Virgin Islands, Guam, the Northern Mariana Islands and American Samoa, which the ACS does not survey, and `11717` and `11798` in New York.

## What `load` refuses

The run fails on any of these, each with an `error()` naming what it found:

- a header that is not Census's, in the Gazetteer or in any of the eleven ACS files, which catches a line added to or dropped from a table;
- a file name whose vintage does not parse, or ACS files of more than one release;
- a Gazetteer line with the wrong number of fields, a code that is not five digits, a `GEOIDFQ` that is not `860Z200US` and the code, or a repeated code;
- a Gazetteer area that is negative or not a number, or a coordinate that is not a number or lies outside -90 to 90 (latitude) or -180 to 180 (longitude);
- an ACS line of summary level 860 whose `GEO_ID` is not `860Z200US` and five digits, or with the wrong number of fields;
- a ZCTA repeated in one ACS file, or a B01003 with no ZCTA line at all;
- an ACS table that tabulates fewer than four in five of B01003's ZCTAs, or one holding a ZCTA that B01003 does not;
- an estimate or a margin of error that is not a number (a whole number, in every table but B01002), or that is negative and not one of the six sentinels;
- an ACS ZCTA that `zcta_2020`, as built in the same run, does not hold.

`describe_acs_zcta` checks the last again, as the foreign key, against the staged `zcta_2020` Parquet.

## The labels

Every column of both tables carries a nominated finetype label, with its reason in `<table>.nominations.finetype.json`. `zcta` is `geography.address.postal_code` on both. The figures need declaring because their inferred labels are weak and move with the sample: on the full table finetype reads `median_gross_rent` as `unknown`, which would type an integer column as text, and several dollar columns as integers at a confidence of 0.6 or less, since five-digit dollar figures have a postal code's shape.

## Licence

Both tables are U.S. Census Bureau data, a US Government work in the public domain (`other-pd`, <https://www.census.gov/about/policies/open-gov/open-data.html>), which asks for no notice. Each description cites the Census Bureau as the source, as Census asks, and says that Meridian prepared the table and that Census does not endorse it.

## Tests

`tests.yaml` holds the Protocol's tests, which `arc test` runs from this folder against the cut-down Census files in `testdata/` (see `testdata/README.md`): each test runs the real steps in a copy of the Protocol, with the fixtures in place of the fetches and the publish left out. One case builds both tables and holds them to inline checks: the row counts, that no line of another summary level is in `acs_zcta`, one row in full, both sums, each sentinel that occurs, the medians at both ends of Census's ranges, the ZCTAs B19301 leaves out, the Gazetteer's trailing point and plus sign, and the built descriptors' key label and foreign key. Two more rewrite a fixture and check the result: Census's other two sentinels become NULL, and a ZCTA one table leaves out keeps its row. Seventeen breaks rewrite a fixture with SQL and show `load` refuses it with its own message. The three cases that build the tables also run `describe`, the stamps and each check before publish on the fixture's rows, so they are the Protocol's pass cases for those checks too.

## Publish

The last step publishes the two tables into the open lake (<https://openlake.meridian.online/>), a DuckLake catalog on R2 that readers attach over https without a credential, and writes each table's readable copy, one Parquet file at `https://openlake.meridian.online/census/<table>.parquet`. With all three of `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY` and `R2_ACCOUNT_ID` set, from a `.env` here (`cp .env.example .env`, fill it in; `.env` and its variants are gitignored) or from the environment, every `arc run` publishes into the live lake. `arc run --publish` only makes a missing credential fail the run instead of falling back. With any of the three unset, a plain `arc run` still succeeds: the step says it published locally, names the missing variables, and writes a lake into `build/lake/open.ducklake` that attaches and reads back offline. For local work, keep `.env` absent and the variables unset, and keep the credential in a file outside the Protocol folder, exported only for the publishing command, in a subshell: `(set -a; . /path/outside/repo/openlake.env; set +a; arc run --publish)`. Readers need DuckDB 2.0 or later. An unchanged rebuild commits nothing. [`docs/publishing.md`](../../docs/publishing.md) says what a publisher needs first and the path from a branch to the lake.

## Run

Needs the `arc` binary at a revision with `arc test`, `duckdb`, `uv` (for `frictionless_validate@1`), and `finetype` with its DuckDB extension (`FINETYPE_DUCKDB_EXT`): `arc run`, and `arc test` for the tests. The full run downloads about 340 MB and takes about two minutes, nearly all of it the download.

## The step list

<!-- protocol-steps: generated from arcform.yaml by scripts/check_protocol_readme.py — do not edit this block by hand -->

All 40 steps are `sql:` models, `check:` or `measure:` steps, or typed `op:` operators from the arcform catalog. This Protocol runs no opaque `command:`/shell step.

| # | Step | How it runs |
|---|---|---|
| 1 | `fetch_gazetteer` | `op: http_fetch@1` |
| 2 | `extract_gazetteer` | `op: archive_extract@1` |
| 3 | `fetch_b01003` | `op: http_fetch@1` |
| 4 | `fetch_b01002` | `op: http_fetch@1` |
| 5 | `fetch_b11001` | `op: http_fetch@1` |
| 6 | `fetch_b19013` | `op: http_fetch@1` |
| 7 | `fetch_b19301` | `op: http_fetch@1` |
| 8 | `fetch_c17002` | `op: http_fetch@1` |
| 9 | `fetch_b25001` | `op: http_fetch@1` |
| 10 | `fetch_b25003` | `op: http_fetch@1` |
| 11 | `fetch_b25077` | `op: http_fetch@1` |
| 12 | `fetch_b25064` | `op: http_fetch@1` |
| 13 | `fetch_b15003` | `op: http_fetch@1` |
| 14 | `load` | `sql: models/load.sql` |
| 15 | `export_zcta_2020` | `op: parquet_export@1` |
| 16 | `export_acs_zcta` | `op: parquet_export@1` |
| 17 | `describe_zcta_2020` | `op: datapackage_describe@1` |
| 18 | `describe_acs_zcta` | `op: datapackage_describe@1` |
| 19 | `emit_descriptors` | `op: lake_descriptor@1` |
| 20 | `emit_acs_zcta` | `op: lake_descriptor@1` |
| 21 | `stamp_zcta_2020` | `op: parquet_export@1` |
| 22 | `stamp_acs_zcta` | `op: parquet_export@1` |
| 23 | `validate_zcta_2020` | `op: finetype_validate@1` |
| 24 | `validate_acs_zcta` | `op: finetype_validate@1` |
| 25 | `validate_descriptor_zcta_2020` | `op: frictionless_validate@1` |
| 26 | `validate_descriptor_acs_zcta` | `op: frictionless_validate@1` |
| 27 | `check_inputs_licence` | `sql: models/check_inputs_licence.sql` |
| 28 | `check_licence_identifier` | `check: ../../contracts/licence/identifier.sql` |
| 29 | `check_licence_noncommercial_restriction` | `check: ../../contracts/licence/noncommercial_restriction.sql` |
| 30 | `check_licence_notices_table` | `check: ../../contracts/licence/notices_table.sql` |
| 31 | `check_licence_notice` | `check: ../../contracts/licence/notice.sql` |
| 32 | `check_inputs_label_agreement` | `sql: models/check_inputs_label_agreement.sql` |
| 33 | `prepare_label_agreement` | `sql: ../../contracts/label_agreement/prepare.sql` |
| 34 | `check_label_agreement_inputs_valid` | `check: ../../contracts/label_agreement/inputs_valid.sql` |
| 35 | `check_label_agreement_open_differences` | `check: ../../contracts/label_agreement/open_differences.sql` |
| 36 | `check_label_agreement_stale_reasons` | `check: ../../contracts/label_agreement/stale_reasons.sql` |
| 37 | `check_label_agreement_corrections` | `check: ../../contracts/label_agreement/corrections.sql` |
| 38 | `measure_published_rows` | `measure: measures/published_rows.sql` |
| 39 | `check_row_count_bound` | `check: ../../contracts/row_count/within_bound.sql` |
| 40 | `publish` | `op: ducklake_write@1` |

<!-- /protocol-steps -->
