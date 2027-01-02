# `ons/postcodes_gb`: postcodes of England, Scotland and Wales

Every postcode of England, Scotland and Wales in the Office for National Statistics' ONS Postcode Directory: one row per postcode, live or terminated, with its position (British National Grid easting and northing, latitude and longitude, and ONS's grade of the position) and the areas the position falls in: country, region, local authority district, ward, Westminster constituency, the 2021 census areas and the 2021 rural-urban class. It is the table to join a UK postcode column to. Northern Ireland's postcodes, and the Channel Islands' and the Isle of Man's, are not in it (see *Rows left out*). This directory holds the dataset's three orthogonal facets:

| File | Facet | Answers |
|---|---|---|
| `arcform.yaml` (+ `models/`) | **Protocol**: how it's made | run `arc run` → produces the Dataset |
| `build/datapackage.json` | **Descriptor**: what it is (built by `arc run`, not committed: the open lake holds the published copy) | schema, finetype labels, licence notice |
| `../registry.json` (this dataset's entry) | **Address**: how it's found | stable `uid`, `ons/postcodes_gb`, catalogue pointer |

A run with no credential builds and checks the table and writes a local lake under `build/lake/`.

## The Protocol

`arc run` (arcform) executes `arcform.yaml`. One **Run** → one Dataset version. The step DAG:

1. **fetch**: the ONS Postcode Directory's ZIP for November 2026 (254 MB) from ONS's Open Geography Portal.
2. **extract**: the national file, `Data/ONSPD_NOV_2026_UK.csv` (1.5 GB, 2,731,804 rows, 55 columns), and three name lookups from `Documents/`: countries, English regions and local authority districts. Members are named exactly.
3. **load** (`models/load.sql`): read the national file once, every column as text; check that each column the model reads is present; run the guards on every source row (see *Rows left out*); keep England's, Scotland's and Wales's rows; check and convert each field; join ONS's names; stamp `release` from the file's name; and assert the built table holds no excluded row. The source rows sit in a temporary table, so the rows left out are never written to the Protocol's database.
4. **export**: write the zstd Parquet to `build/stage/`, ordered by `postcode`.
5. **check_no_excluded_rows** (`models/check_no_excluded_rows.sql`): read the exported Parquet and fail on any postcode starting `BT`, `GY`, `JE` or `IM`, or any country but the three.
6. **describe**: emit the descriptor from the Parquet, typed by finetype with `nominations.finetype.json` and `descriptor.overrides.json` applied.
7. **stamp_descriptor**: write the published `build/postcodes_gb.parquet` with the finished descriptor in its footer, and `build/datapackage.json` beside it.
8. **validate**: gate the published Parquet against `schema.finetype.json`, the closed sets of values and the lengths (see *The drift contract*).
9. **check before publishing**: `emit_descriptors` (arc's `lake_descriptor@1`) reads the open lake: every published table's descriptor to `build/lake_descriptors.json`, and this Protocol's own to `build/published/`, which the stamp reads to keep the lake's `created` when it writes the object the lake already serves. `validate_descriptor` (`frictionless_validate@1`) validates the built descriptor through the Frictionless reference implementation, and shared `check:` steps under `contracts/licence/` and `contracts/label_agreement/` enforce the licence rules and strict label agreement against the lake bundle. `measure_published_rows` and `check_row_count_bound` hold the row count within 10% of the last successful run's. A failing check stops the run before publish.
10. **publish**: upsert `ons.postcodes_gb` into the open lake on `postcode`, with its descriptor in the lake's `meta` schema and the readable copy at `ons/postcodes_gb.parquet` (see *Publish*).

Produces `build/postcodes_gb.parquet`.

<!-- protocol-steps: generated from arcform.yaml by scripts/check_protocol_readme.py — do not edit this block by hand -->

All 25 steps are `sql:` models, `check:` or `measure:` steps, or typed `op:` operators from the arcform catalog. This Protocol runs no opaque `command:`/shell step.

| # | Step | How it runs |
|---|---|---|
| 1 | `fetch_onspd` | `op: http_fetch@1` |
| 2 | `extract_postcodes` | `op: archive_extract@1` |
| 3 | `extract_names` | `op: archive_extract@1` |
| 4 | `load` | `sql: models/load.sql` |
| 5 | `export_postcodes_gb` | `op: parquet_export@1` |
| 6 | `check_no_excluded_rows` | `check: models/check_no_excluded_rows.sql` |
| 7 | `describe` | `op: datapackage_describe@1` |
| 8 | `emit_descriptors` | `op: lake_descriptor@1` |
| 9 | `stamp_descriptor` | `op: parquet_export@1` |
| 10 | `validate` | `op: finetype_validate@1` |
| 11 | `validate_descriptor` | `op: frictionless_validate@1` |
| 12 | `check_inputs_licence` | `sql: models/check_inputs_licence.sql` |
| 13 | `check_licence_identifier` | `check: ../../contracts/licence/identifier.sql` |
| 14 | `check_licence_noncommercial_restriction` | `check: ../../contracts/licence/noncommercial_restriction.sql` |
| 15 | `check_licence_notices_table` | `check: ../../contracts/licence/notices_table.sql` |
| 16 | `check_licence_notice` | `check: ../../contracts/licence/notice.sql` |
| 17 | `check_inputs_label_agreement` | `sql: models/check_inputs_label_agreement.sql` |
| 18 | `prepare_label_agreement` | `sql: ../../contracts/label_agreement/prepare.sql` |
| 19 | `check_label_agreement_inputs_valid` | `check: ../../contracts/label_agreement/inputs_valid.sql` |
| 20 | `check_label_agreement_open_differences` | `check: ../../contracts/label_agreement/open_differences.sql` |
| 21 | `check_label_agreement_stale_reasons` | `check: ../../contracts/label_agreement/stale_reasons.sql` |
| 22 | `check_label_agreement_corrections` | `check: ../../contracts/label_agreement/corrections.sql` |
| 23 | `measure_published_rows` | `measure: measures/published_rows.sql` |
| 24 | `check_row_count_bound` | `check: ../../contracts/row_count/within_bound.sql` |
| 25 | `publish` | `op: ducklake_write@1` |

<!-- /protocol-steps -->

## The source and the release

The ONS Postcode Directory (ONSPD) relates every UK postcode to the areas its position falls in. ONS issues it quarterly on the Open Geography Portal; this Protocol reads the November 2026 release (<https://geoportal.statistics.gov.uk/datasets/c30935856807445cb57da840abf54b29/about>). The directory, and not the National Statistics Postcode Lookup, is used because it places each postcode in the areas its own position falls in.

`release` is the month and year, `November 2026`, read from the national file's name (`ONSPD_NOV_2026_UK.csv`), so it cannot disagree with the file the rows came from.

**A new release needs a person.** ONS names the ZIP's files for the release, and names each column and each lookup for the vintage of its geography: `lad26cd` is the district on 2026 boundaries, and the district names are in `LAD Local Authority District names and codes UK as at 04_25.csv`, whose columns are `LAD25CD` and `LAD25NM`. The two extract steps name their members exactly and `load` names each column, so a release with other file names or columns fails the run and is not read under the old names. To move to a new release, change the fetch's URL, the members in `extract_postcodes` and `extract_names`, `load`'s `depends_on`, the file patterns and column names in `models/load.sql`, and the sources, counts and notice year in `descriptor.overrides.json`; then read ONS's licence page and user guide again before running.

The vintage in a lookup's file name does not always match the column's. In this release every local authority, region and country code on a kept row has a name in the lookups named above (measured on 2026-12-22: 361 districts listed, and none of the codes in `lad26cd` missing). A code with no name fails the run.

## What a row is

One row per postcode, 2,655,278 in the November 2026 release: 2,281,744 in England, 231,280 in Scotland and 142,254 in Wales. 1,749,386 are live and 905,892 terminated.

- **The key** is `postcode`, ONS's `pcds`: upper case, one space (`SW1A 1AA`). `postcode_compact` is the same with no space, and `outcode` the part before the space.
- **Terminated postcodes are kept**, with `live` false and `date_terminated` set, since older extracts carry them. A terminated postcode keeps a position (for 225,688 of them ONS's last known one, `grid_quality` 8) and is placed in today's areas.
- **Positions.** `easting` and `northing` are whole metres on the British National Grid (ONS's northing is zero-padded text; here it is an integer), `latitude` and `longitude` decimal degrees. `grid_quality` is ONS's 1 to 9 grade. 8,217 postcodes have no position, nearly all of them large users' postcodes: ONS writes them with latitude 99.999999, longitude 0.000000 and grade 9, and here all four position columns are NULL. Those rows have no area codes either, only a country.
- **Areas.** `country_code` and `country` are on every row. `region_code` and `region` are filled for England only. `local_authority_code` and `local_authority`, `ward_code`, `constituency_code`, `oa21_code`, `lsoa21_code`, `msoa21_code` and `rural_urban_2021` are filled wherever the postcode has a position. ONS's pseudo codes (`S99999999`, `W99999999` and the like, which mean the geography does not apply) are NULL.
- **Names** of the country, region and local authority district come from ONS's lookups, in English. The lookups' Welsh names are not carried.
- **`GIR 0AA`**, the old Girobank postcode, is in ONS's file as a live large-user postcode of England with no position, and is kept as that. With the terminated `NPT` postcodes of Newport it is one of two shapes outside the usual pattern, and the `postcode` pattern names both.
- `lsoa21_code` joins `mhclg/imd_england` on `lsoa_code` for England's rows and `welsh_government/wimd` on `lsoa_code` for Wales's rows. No foreign key is declared, since neither covers all three countries.

## Rows left out

ONS's licence page says its postcode products are under the Open Government Licence, and that "Northern Ireland data (postcodes starting with BT)" is not: it needs a licence from Land and Property Services. So no Northern Ireland row may be in the table. The Channel Islands' and the Isle of Man's rows (`GY`, `JE`, `IM`) are left out too: ONS states nothing about their terms, and its file gives them no position or area.

The table keeps only rows whose country code is England's (`E92000001`), Scotland's (`S92000003`) or Wales's (`W92000004`). In the November 2026 file that leaves out 63,350 `BT` rows, 7,068 `GY` and `JE` rows and 6,108 `IM` rows. Three guards hold that line, and each fails the run:

1. **Prefix and country code must pick out the same rows.** In the source, the rows whose postcode starts `BT` and the rows whose country code is `N92000002` must be the same rows; likewise `GY` and `JE` with `L93000001`, and `IM` with `M83000003`. A file where they differ is refused, since the country filter alone would then let a row through. A row whose `pcd7`, `pcd8` and `pcds` forms disagree is refused for the same reason.
2. **The built table holds none.** `load` asserts that the table it built has no postcode starting `BT`, `GY`, `JE` or `IM` and no country code but the three, and `check_no_excluded_rows` asserts it again on the exported Parquet, before `describe`, the stamp and the publish.
3. **An unknown country code is refused**, blank included, not passed through or dropped.

`load` reads the local authority lookup, which covers the UK, for England's, Scotland's and Wales's codes only, so a Northern Ireland district's name cannot be joined to a row.

## Columns left out

`load` names the 20 source columns it reads (18 carried, and the two other forms of the postcode for a check) and reads no other. Left out: the Output Area Classification indicators (`oac01ind`, `oac11ind`, `oac21ind`), which a third party produces and whose licence was not read; the deprivation ranks (`imd20ind`, `imd25ind`), since England's are in `mhclg/imd_england` in full; and the superseded-vintage, health and other administrative geographies.

## What `load` refuses

Beside the guards above, the run fails on any of these, each with an `error()` naming what it found:

- a column the model reads that is missing from the national file or a lookup;
- more or fewer than one national file, an empty one, or a file name the release cannot be read from;
- a row with no postcode, a postcode of an unexpected shape, or a repeated postcode;
- a date that is not `YYYYMM`, a user type other than 0 or 1, or a grid quality ONS does not use;
- a position on a postcode graded as having none, no position on one graded as having one, or a position outside Great Britain's range;
- a code repeated in a lookup, or listed there with no name;
- a country, region or local authority code with no name in ONS's lookups.

## The drift contract

`schema.finetype.json` holds the exported Parquet to the closed sets of values (`user_type`, `grid_quality`, `country_code`, `country`, `region`, `rural_urban_2021`) and to the length of each postcode, date and area code. It carries no `pattern`. The validator compiles a pattern again for every value it reads, about 0.3 ms a value, so each pattern column would add about a quarter of an hour of processor time on 2.66 million rows; a contract with thirteen patterns was stopped unfinished after 78 minutes of processor time. The shapes are still held twice on every run: `load` refuses a postcode or date of another shape, and `describe` holds every pattern in `descriptor.overrides.json` to the exported Parquet.

## Licence

Open Government Licence v3.0 (`OGL-UK-3.0`). ONS specifies three attribution statements for its postcode products, and the descriptor carries them verbatim as the licence entry's `x-attribution` and in the description: "Contains OS data © Crown copyright and database right 2026. Contains Royal Mail data © Royal Mail copyright and database right 2026. Source: Office for National Statistics licensed under the Open Government Licence v.3.0." ONS writes `v.3.0`; the shared notice check looks for `Open Government Licence v3.0`, so the attribution ends with one more sentence naming the licence in that form. `x-changes` says what Meridian left out and derived. ONS's licence page and section 3 of the directory's user guide were read on 2026-12-22. The consortium trademark and logo that the user guide reserves are not used. [`docs/licence-notices.md`](../../docs/licence-notices.md) says how a descriptor carries a notice.

## Tests

`tests.yaml` holds the Protocol's tests, which `arc test` runs from this folder against the cut-down files in `testdata/` (see `testdata/README.md`): each test runs the real steps in a copy of the Protocol, with the fixtures in place of the fetch and the publish left out. The fixture's source holds rows for `BT`, `GY`, `JE` and `IM` postcodes, invented for it, and the pass case shows they are in the source and none is in the table or the exported Parquet, then holds the table to inline checks (counts by country, the columns and types, positions and NULLs, pseudo codes, names, and named rows such as `SW1A 1AA` and `GIR 0AA`). Seven breaks rewrite one row and show guards 1 and 3 refuse the file; one stands a Parquet holding a `BT` row in for the export and shows `check_no_excluded_rows` refuses it; twelve more show `load`'s other refusals; and the last case runs the stamp and every check before publish for real.

## Publish

The last step publishes `ons.postcodes_gb` into the open lake (<https://openlake.meridian.online/>), a DuckLake catalog on R2 that readers attach over https without a credential, and writes its readable copy, one Parquet file at <https://openlake.meridian.online/ons/postcodes_gb.parquet>. Each publish upserts the table on `postcode`. With all three of `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY` and `R2_ACCOUNT_ID` set, from a `.env` here (`cp .env.example .env`, fill it in; `.env` and its variants are gitignored) or from the environment, every `arc run` publishes into the live lake. `arc run --publish` only makes a missing credential fail the run instead of falling back. With any of the three unset, a plain `arc run` still succeeds: the step says it published locally, names the missing variables, and writes a lake into `build/lake/open.ducklake` that attaches and reads back offline. For local work, keep `.env` absent and the variables unset. Better still, keep the credential in a file outside the Protocol folder and export it only for the publishing command, in a subshell: `(set -a; . /path/outside/repo/openlake.env; set +a; arc run --publish)`. Readers need DuckDB 2.0 or later. [`docs/publishing.md`](../../docs/publishing.md) says what else a publisher needs first.

## Run

Needs the `arc` binary at a revision with `arc test` (the `ARC_REV` in `.github/workflows/descriptors.yml`), `duckdb`, `uv` (for `frictionless_validate@1`), and `finetype` with its DuckDB extension (`FINETYPE_DUCKDB_EXT`): `arc run`, and `arc test` for the tests. The full run downloads 254 MB, unpacks a 1.5 GB file into `build/` and takes about six minutes, most of it `validate`; `load` reads the 1.5 GB file in about 13 seconds. The tests take about seven minutes and read no network.
