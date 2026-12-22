# `census/zcta_2020_outlines` — outlines of the 2020 ZIP Code Tabulation Areas

The outline of each of the Census Bureau's 33,791 ZIP Code Tabulation Areas (ZCTAs), as GeoJSON text keyed on the five-digit `zcta`, so a map can fill areas by postcode. [`census/zcta_2020`](../zcta) holds the same areas' land and water area and internal point, and [`census/acs_zcta`](../zcta) their population and income.

| File | Facet | Answers |
|---|---|---|
| `arcform.yaml` (+ `models/`) | **Protocol** — how it's made | run `arc run` → produces the Dataset |
| `build/datapackage.json` | **Descriptor** — what it is (built by `arc run`, not committed: the open lake holds the published copy) | schema, finetype labels, the join, the licence |
| `../registry.json` (this dataset's entry) | **Address** — how it's found | stable `uid`, `census/zcta_2020_outlines`, catalogue pointer |

## The Protocol

`arc run` (arcform) executes `arcform.yaml`. One **Run** → one Dataset version. The step DAG:

1. **fetch and extract** — Census's 1:500,000 cartographic boundary file, `cb_2020_us_zcta520_500k.zip`.
2. **load** (`models/load.sql`) — read the shapefile with DuckDB's spatial extension, check it, and build one row per area.
3. **export** and **describe** — write the zstd Parquet to `build/stage/`, ordered by `zcta`, and emit its descriptor, typed by finetype with `nominations.finetype.json` and `descriptor.overrides.json` applied.
4. **emit_descriptors** and **stamp_descriptor** — read the open lake's descriptors, then write the published `build/zcta_2020_outlines.parquet` with the finished descriptor in its footer, and `build/datapackage.json` beside it.
5. **checks before publishing** — the published Parquet against `schema.finetype.json`, the descriptor against the Frictionless reference implementation, the licence and label-agreement rules under `contracts/`, and the row count against the last successful run's.
6. **publish** — write `census.zcta_2020_outlines` into the open lake, with its readable copy at `census/zcta_2020_outlines.parquet`.

Produces `build/zcta_2020_outlines.parquet`.

<!-- protocol-steps: generated from arcform.yaml by scripts/check_protocol_readme.py — do not edit this block by hand -->

All 23 steps are `sql:` models, `check:` or `measure:` steps, or typed `op:` operators from the arcform catalog. This Protocol runs no opaque `command:`/shell step.

| # | Step | How it runs |
|---|---|---|
| 1 | `fetch_outlines` | `op: http_fetch@1` |
| 2 | `extract_outlines` | `op: archive_extract@1` |
| 3 | `load` | `sql: models/load.sql` |
| 4 | `export_zcta_2020_outlines` | `op: parquet_export@1` |
| 5 | `describe` | `op: datapackage_describe@1` |
| 6 | `emit_descriptors` | `op: lake_descriptor@1` |
| 7 | `stamp_descriptor` | `op: parquet_export@1` |
| 8 | `validate` | `op: finetype_validate@1` |
| 9 | `validate_descriptor` | `op: frictionless_validate@1` |
| 10 | `check_inputs_licence` | `sql: models/check_inputs_licence.sql` |
| 11 | `check_licence_identifier` | `check: ../../contracts/licence/identifier.sql` |
| 12 | `check_licence_noncommercial_restriction` | `check: ../../contracts/licence/noncommercial_restriction.sql` |
| 13 | `check_licence_notices_table` | `check: ../../contracts/licence/notices_table.sql` |
| 14 | `check_licence_notice` | `check: ../../contracts/licence/notice.sql` |
| 15 | `check_inputs_label_agreement` | `sql: models/check_inputs_label_agreement.sql` |
| 16 | `prepare_label_agreement` | `sql: ../../contracts/label_agreement/prepare.sql` |
| 17 | `check_label_agreement_inputs_valid` | `check: ../../contracts/label_agreement/inputs_valid.sql` |
| 18 | `check_label_agreement_open_differences` | `check: ../../contracts/label_agreement/open_differences.sql` |
| 19 | `check_label_agreement_stale_reasons` | `check: ../../contracts/label_agreement/stale_reasons.sql` |
| 20 | `check_label_agreement_corrections` | `check: ../../contracts/label_agreement/corrections.sql` |
| 21 | `measure_published_rows` | `measure: measures/published_rows.sql` |
| 22 | `check_row_count_bound` | `check: ../../contracts/row_count/within_bound.sql` |
| 23 | `publish` | `op: ducklake_write@1` |

<!-- /protocol-steps -->

## The outlines

They are Census's shapes, as published: not simplified, repaired or moved to another datum (they stay in NAD83). Census generalised them for maps at 1:500,000 and clipped them to a simplified coastline, and says they should not be used for area or perimeter calculation, for geocoding, or for precise relationships between areas. For 48 ZCTAs, Census's internal point in `census/zcta_2020` falls just outside the outline here.

The table has no areas or points of its own, since `census/zcta_2020` has Census's. The two tables hold the same 33,791 codes, compared on 2026-12-22 at the sources. No step checks it, since each Protocol builds alone.

**What fails the run.** A file in another datum than NAD83; a file with no rows; a code that is not five digits, or repeated; a `GEOID20` or `AFFGEOID20` that does not carry the row's code; an outline that is missing, empty or not a Polygon or MultiPolygon.

## Licence

A US Government work in the public domain (`other-pd`). The description cites the Census Bureau as the source and says Census does not endorse the table (see [`docs/licence-notices.md`](../../docs/licence-notices.md)).

## Tests

`tests.yaml` holds the Protocol's tests, which `arc test` runs from this folder with the fixtures in `testdata/` (see `testdata/README.md`): a pass case over a few areas cut from the real file, the checks before publish over the full table's descriptor, and six refusals, each a zip with one change.

## Publish

The last step, `publish` (arc's `ducklake_write@1`), writes `census.zcta_2020_outlines` into the open lake as one snapshot. With `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY` and `R2_ACCOUNT_ID` set, every `arc run` publishes live; otherwise into `build/lake/`, and `arc run --publish` fails instead. Build and check on a branch with `arc run --force` and no credential; publish from `main` after the merge (see [`docs/publishing.md`](../../docs/publishing.md)).
