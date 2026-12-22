# `abs/poa_2021_outlines` — outlines and centroids of the 2021 Postal Areas

The outline of each of the Australian Bureau of Statistics' 2,641 Postal Areas of 2021, as GeoJSON text keyed on the four-digit `poa_code`, with one point to stand for each, so a map can fill areas by postcode or place a point at each. [`abs/poa_2021`](../poa) holds the same areas' size and state, and [`abs/seifa_poa_2021`](../poa) their socio-economic indexes.

| File | Facet | Answers |
|---|---|---|
| `arcform.yaml` (+ `models/`) | **Protocol** — how it's made | run `arc run` → produces the Dataset |
| `build/datapackage.json` | **Descriptor** — what it is (built by `arc run`, not committed: the open lake holds the published copy) | schema, finetype labels, the join, the licence |
| `../registry.json` (this dataset's entry) | **Address** — how it's found | stable `uid`, `abs/poa_2021_outlines`, catalogue pointer |

## The Protocol

`arc run` (arcform) executes `arcform.yaml`. One **Run** → one Dataset version. The step DAG:

1. **fetch and extract** — ABS's Postal Area boundary file in GDA2020, `POA_2021_AUST_GDA2020_SHP.zip`.
2. **load** (`models/load.sql`) — read the shapefile with DuckDB's spatial extension, check it, and build one row per area.
3. **export** and **describe** — write the zstd Parquet to `build/stage/`, ordered by `poa_code`, and emit its descriptor, typed by finetype with `nominations.finetype.json` and `descriptor.overrides.json` applied.
4. **emit_descriptors** and **stamp_descriptor** — read the open lake's descriptors, then write the published `build/poa_2021_outlines.parquet` with the finished descriptor in its footer, and `build/datapackage.json` beside it.
5. **checks before publishing** — the published Parquet against `schema.finetype.json`, the descriptor against the Frictionless reference implementation, the licence and label-agreement rules under `contracts/`, and the row count against the last successful run's.
6. **publish** — write `abs.poa_2021_outlines` into the open lake, with its readable copy at `abs/poa_2021_outlines.parquet`.

Produces `build/poa_2021_outlines.parquet`.

<!-- protocol-steps: generated from arcform.yaml by scripts/check_protocol_readme.py — do not edit this block by hand -->

All 23 steps are `sql:` models, `check:` or `measure:` steps, or typed `op:` operators from the arcform catalog. This Protocol runs no opaque `command:`/shell step.

| # | Step | How it runs |
|---|---|---|
| 1 | `fetch_outlines` | `op: http_fetch@1` |
| 2 | `extract_outlines` | `op: archive_extract@1` |
| 3 | `load` | `sql: models/load.sql` |
| 4 | `export_poa_2021_outlines` | `op: parquet_export@1` |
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

## The outlines and the points

**The outlines** are ABS's shapes at full detail, as published: not simplified, repaired or moved to another datum (they stay in GDA2020). The longest, 7116 in Tasmania's south-west, is 5.5 million characters, so simplify before drawing many.

**The points** are computed here, since ABS publishes none. `latitude` and `longitude` are the outline's centroid in Australian Albers (EPSG:3577), the equal-area projection ABS measures areas in; averaging the degrees instead moves it by up to 2.5 km. For 92 areas the centroid falls outside the outline, because the area is a crescent or has a hole or several parts. Those take a point inside the area, and `point_is_centroid` is false. A point is the centre of a shape, not of its population.

**Left out**: ABS's special purpose codes 9494, 9797 and ZZZZ, which are not places and have no outline, as in `abs/poa_2021`. The two tables hold the same 2,641 codes, compared on 2026-12-22 at the sources. No step checks it, since each Protocol builds alone.

**What fails the run.** A file in another datum than GDA2020; a file with no Postal Area; a code that is not four digits, or repeated; a name or linked-data identifier that does not carry the row's code; an outline that is missing, empty or not a Polygon or MultiPolygon; a special purpose code that has an outline; a point that is not inside its outline.

## Licence

CC BY 4.0. The descriptor's `licenses` entry carries the attribution line and the statement of Meridian's changes as `x-attribution` and `x-changes`, and the description repeats the attribution line (see [`docs/licence-notices.md`](../../docs/licence-notices.md)). The ABS logo is not used, and nothing suggests ABS endorses the table.

## Tests

`tests.yaml` holds the Protocol's tests, which `arc test` runs from this folder with the fixtures in `testdata/` (see `testdata/README.md`): a pass case over a few areas cut from the real file, the checks before publish over the full table's descriptor, and seven refusals, each a zip with one change.

## Publish

The last step, `publish` (arc's `ducklake_write@1`), writes `abs.poa_2021_outlines` into the open lake as one snapshot. With `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY` and `R2_ACCOUNT_ID` set, every `arc run` publishes live; otherwise into `build/lake/`, and `arc run --publish` fails instead. Build and check on a branch with `arc run --force` and no credential; publish from `main` after the merge (see [`docs/publishing.md`](../../docs/publishing.md)).
