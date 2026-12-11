# `geoboundaries`: the world's administrative divisions below the first level, simplified

geoBoundaries' second- and third-level administrative divisions (ADM2 and ADM3), in the simplified outlines geoBoundaries makes for maps, from its release 8.0, as two tables built in one Run:

| Table | Address | Job | Rows (2026-12-12) |
|---|---|---|---|
| `adm2_simplified` | `geoboundaries/adm2_simplified` | one row per second-level division (a county, district or department) of 133 countries, keyed on geoBoundaries' `shape_id`, with its country's `iso_a3`, its name, what the country calls the level, its country's source, licence and year, and its outline as GeoJSON text (built 2026-12-12, not yet published) | 36,677 |
| `adm3_simplified` | `geoboundaries/adm3_simplified` | the same at the third level (a ward, commune or sub-district) for 57 countries (built 2026-12-12, not yet published) | 45,831 |

A map fills a choropleth below the first level from either table with no spatial extension and no network, since each outline is GeoJSON text (`geom`). Both join to naturalearth's countries tables on `iso_a3` where both use ISO's code. Both are registered in `../registry.json`. This directory holds their facets:

| File | Facet | Answers |
|---|---|---|
| `arcform.yaml` (+ `models/`, `scripts/`) | **Protocol**: how they're made | run `arc run` → produces the two tables |
| `build/<table>.datapackage.json` | **Descriptor**: what each is (built by `arc run`, not committed: the open lake holds the published copies) | schema, finetype labels, licences and their notices |
| `<table>.overrides.json`, `<table>.nominations.finetype.json`, `<table>.schema.finetype.json` | the descriptor's inputs | the curated half, the declared finetype labels, the drift contract |
| `licences.json` | an input to the fetch and the load | each licence geoBoundaries gives a boundary, and the identifier it publishes under, or none |

## The Protocol

`arc run` (arcform) executes `arcform.yaml`. One **Run** → one version of each table. The step DAG:

1. **fetch_manifest**: release 8.0's file manifest, `files.json`, which gives every file of the release with its SHA-256, pinned by its own SHA-256.
2. **fetch_boundaries** (`scripts/fetch_boundaries.py`, under `op: uv@1`): each country's ADM2 and ADM3 `metaData.json`, and the simplified GeoJSON of each one whose licence `licences.json` publishes, each checked against the manifest's digest. It writes `boundaries.json` (one record per country file) and `shapes.json` (one record per division), one JSON object per line. Several hundred files are fetched, which no operator does, so this is the Protocol's one script; it is pinned by its SHA-256 and does nothing but fetch, check and flatten.
3. **load** (`models/load.sql`): check each country file and each division, and choose the key (see below).
4. **divisions** (`models/divisions.sql`): build one table per level, with each division's country file's source, licence and year.
5. **export**: write each table's zstd Parquet to `build/stage/`, ordered by `shape_id`.
6. **describe**: emit each descriptor from its Parquet, typed by finetype with the table's nominations and overrides applied.
7. **validate**: gate each Parquet against its `<table>.schema.finetype.json`.
8. **stamp**: write each published `build/<table>.parquet` with its finished descriptor in the footer, and `build/<table>.datapackage.json` beside it.
9. **check before publishing**: the `emit_*` steps read each table's published descriptor from the open lake, `validate_descriptor_*` holds each built descriptor to the Frictionless reference implementation, the shared `check:` steps under `contracts/licence/` hold each to the licence and licence-notice rules, `check_row_licences` holds each descriptor's licences to the licences its rows are under, and the label-agreement steps hold each to strict label agreement against the lake's descriptors and `datasets/label-agreement.json`. A failing check stops the run before publish.
10. **publish** (`ducklake_write`): write the two tables into the open lake as one snapshot, with a readable Parquet copy of each at `geoboundaries/<table>.parquet`.

Produces `build/adm2_simplified.parquet` (about 77 MB) and `build/adm3_simplified.parquet` (about 45 MB).

## The licences

geoBoundaries gathers each country's boundaries from its government, a statistics office or a humanitarian source, and each boundary keeps the licence its source released it under: geoBoundaries' own work is CC BY 4.0, but a boundary from OpenStreetMap is ODbL, one from a national mapping agency may be under that country's open government licence, and so on. So the licence is a property of each country file, and each row carries its own:

- `licence` is the identifier the row is published under, which names an entry of the table's descriptor `licenses[]`, and that entry carries the notice its licence asks for (see [`docs/licence-notices.md`](../../docs/licence-notices.md)). `licence_title` and `licence_url` are geoBoundaries' record of the licence, and `source` and `source_url` its record of who made the boundary and where it came from, which an attribution licence asks a copy to name.
- Only a licence that asks for attribution at most is published. `licences.json` maps each licence geoBoundaries gives at ADM2 or ADM3 to the identifier it publishes under, or to `null`. Share-alike licences (ODbL, CC BY-SA 2.0 and 3.0) are `null`, because their terms would bind what is built on the rows. So are Singapore's Open Data Licence v1.0, which requires indemnifying the agency against third-party claims (including downstream use), grants no rights to downstream sub-licensees and binds continued use to future licence versions, and "Other - Direct Permission", a permission given to geoBoundaries and not a licence to anyone else. That leaves 47 of the 180 countries geoBoundaries draws at ADM2 out of `adm2_simplified`, among them Austria, India, Japan, Poland and Russia, and 25 of 82 at ADM3.
- A licence `licences.json` does not list fails the fetch, and a licence that disagrees with what the fetch recorded fails the load, so a boundary under a new licence publishes only after someone has read the licence and added it.
- geoBoundaries' global composite (CGAZ) is not published: it merges every country, share-alike ones included, and states no licence of its own.
- "Public Domain" (`other-pd`) is geoBoundaries' record of the source's terms, as with Afghanistan, whose source published under a licence it called only "open".

Each descriptor names every licence its rows are under, and no other, plus CC BY 4.0 for geoBoundaries' own work; `check_row_licences` holds it to that.

## The key

The key is `shape_id`, geoBoundaries' own id for each division: its country file's number, `B`, and a number for the shape (`25037944B88199537818715` for Peppermint Grove). It is unique within each table in release 8.0, but a new release may change it. ISO 3166-2 cannot be the key: it names few divisions below the first level, and where geoBoundaries gives one at ADM2 or ADM3 it is usually the code of the first-level division that holds it (Chad's 70 departments carry 23 province codes). `iso_3166_2` keeps geoBoundaries' `shapeISO` where it has ISO's shape and is NULL otherwise, which is nearly every row (114 at ADM2, 27 at ADM3). `boundary_id` is geoBoundaries' id for the country's file at that level, which every division of one country shares.

`load` fails the run on a licence `licences.json` does not list or that disagrees with it, a country code that is not three capitals, a country file repeated at one level, a published country file with no source or for a range of years, a missing or repeated `shape_id`, a division whose country file is not published or whose country or level is not its file's, and a shape that is missing or not a Polygon or MultiPolygon. One division at each level has no name (a piece of Macau's coast in China's ADM2 file, and one in Burundi's ADM3 file) and is kept, so the map has no hole.

`source_url` and `licence_url` are the first web address in geoBoundaries' record. A few records hold something else: Micronesia's licence record reads `Data: https://...`, Sweden's records name two addresses, of which the first is kept, and Côte d'Ivoire's ADM3 licence record names Humdata with no address, so its `licence_url` is NULL.

## The release

geoBoundaries publishes each formal release as an immutable snapshot, and `fetch_manifest` reads release 8.0's (`snapshot 1c423398…`, published 2026-11-06) by the SHA-256 of its manifest. Every file the fetch reads is checked against the digest the manifest gives it. So a new release is taken by a person, who updates the URL, the digest and the descriptors together. `build/geoboundaries/cache/` keeps each fetched file by its digest, so a second run fetches nothing it already holds. The fetch reads about 440 files, 430 MB, from geoBoundaries' server, six at a time.

## Publish

The last step publishes the two tables into the open lake (<https://openlake.meridian.online/>), a DuckLake catalog on R2 that readers attach over https without a credential. With all three of `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY` and `R2_ACCOUNT_ID` set, from a `.env` here or from the environment, every `arc run` publishes into the live lake. `arc run --publish` only makes a missing credential fail the run instead of falling back. With any of the three unset, a plain `arc run` still succeeds and writes a lake into `build/lake/open.ducklake`. For local work, keep `.env` absent and the variables unset, and keep the credential in a file outside the Protocol folder, exported only for the publishing command, in a subshell: `(set -a; . /path/outside/repo/openlake.env; set +a; arc run --publish)`. Readers need DuckDB 2.0 or later. [`docs/publishing.md`](../../docs/publishing.md) says what a publisher needs first and the path from a branch to the lake.

## Run

Needs the `arc` binary, `duckdb`, `uv` (for the fetch and the checks), and `finetype` with its DuckDB extension (`FINETYPE_DUCKDB_EXT`): `arc run`. The first run fetches about 430 MB and takes a few minutes; a run with the cache in place takes about a minute and a half.

## The step list

<!-- protocol-steps: generated from arcform.yaml by scripts/check_protocol_readme.py — do not edit this block by hand -->

All 31 steps are `sql:` models, `check:` or `measure:` steps, or typed `op:` operators from the arcform catalog. This Protocol runs no opaque `command:`/shell step.

| # | Step | How it runs |
|---|---|---|
| 1 | `fetch_manifest` | `op: http_fetch@1` |
| 2 | `fetch_boundaries` | `op: uv@1` |
| 3 | `load` | `sql: models/load.sql` |
| 4 | `divisions` | `sql: models/divisions.sql` |
| 5 | `export_adm2_simplified` | `op: parquet_export@1` |
| 6 | `export_adm3_simplified` | `op: parquet_export@1` |
| 7 | `describe_adm2_simplified` | `op: datapackage_describe@1` |
| 8 | `describe_adm3_simplified` | `op: datapackage_describe@1` |
| 9 | `validate_adm2_simplified` | `op: finetype_validate@1` |
| 10 | `validate_adm3_simplified` | `op: finetype_validate@1` |
| 11 | `emit_descriptors` | `op: lake_descriptor@1` |
| 12 | `emit_adm3_simplified` | `op: lake_descriptor@1` |
| 13 | `stamp_adm2_simplified` | `op: parquet_export@1` |
| 14 | `stamp_adm3_simplified` | `op: parquet_export@1` |
| 15 | `validate_descriptor_adm2_simplified` | `op: frictionless_validate@1` |
| 16 | `validate_descriptor_adm3_simplified` | `op: frictionless_validate@1` |
| 17 | `check_inputs_licence` | `sql: models/check_inputs_licence.sql` |
| 18 | `check_licence_identifier` | `check: ../../contracts/licence/identifier.sql` |
| 19 | `check_licence_noncommercial_restriction` | `check: ../../contracts/licence/noncommercial_restriction.sql` |
| 20 | `check_licence_notices_table` | `check: ../../contracts/licence/notices_table.sql` |
| 21 | `check_licence_notice` | `check: ../../contracts/licence/notice.sql` |
| 22 | `check_row_licences` | `check: models/check_row_licences.sql` |
| 23 | `check_inputs_label_agreement` | `sql: models/check_inputs_label_agreement.sql` |
| 24 | `prepare_label_agreement` | `sql: ../../contracts/label_agreement/prepare.sql` |
| 25 | `check_label_agreement_inputs_valid` | `check: ../../contracts/label_agreement/inputs_valid.sql` |
| 26 | `check_label_agreement_open_differences` | `check: ../../contracts/label_agreement/open_differences.sql` |
| 27 | `check_label_agreement_stale_reasons` | `check: ../../contracts/label_agreement/stale_reasons.sql` |
| 28 | `check_label_agreement_corrections` | `check: ../../contracts/label_agreement/corrections.sql` |
| 29 | `measure_published_rows` | `measure: measures/published_rows.sql` |
| 30 | `check_row_count_bound` | `check: ../../contracts/row_count/within_bound.sql` |
| 31 | `publish` | `op: ducklake_write@1` |

<!-- /protocol-steps -->
