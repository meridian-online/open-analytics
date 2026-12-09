# `naturalearth` — the world's countries at 1:110m and 1:50m, and their names

Natural Earth's countries (`admin_0_countries`, release 5.1.1) at two scales, 1:110m, the small-scale generalisation meant for a world map, and 1:50m, the medium scale that also draws small islands and microstates, as three tables built in one Run:

| Table | Address | Job | Rows (2026-11-27) |
|---|---|---|---|
| `countries_110m` | `naturalearth/countries_110m` | one row per country or territory Natural Earth draws: its ISO codes, name, continent and outline as GeoJSON text | 177 |
| `countries_50m` | `naturalearth/countries_50m` | the same at 1:50m: every 1:110m country with the same `iso_a3`, and 65 more countries and territories, Singapore and the Maldives among them | 242 |
| `country_names` | `naturalearth/country_names` | one row per spelling of a country's name or code, folded to a key, with the country it means | 3,875 |

A map draws `countries_110m` or `countries_50m` with no spatial extension and no network, since each outline is GeoJSON text (`geom`). The two share their columns and their keys, so a map moves between scales by changing the table's name. Other data that names countries joins to them through `country_names`: fold the column with `strip_accents(lower(trim(x)))`, join on `name_key`, and join `iso_a3` to either table. `country_names` holds the names of the 177 countries of `countries_110m` only, so a name join does not yet reach the 65 that only `countries_50m` draws; data keyed on ISO codes joins to all 242. All three are registered in `../registry.json`. This directory holds their facets:

| File | Facet | Answers |
|---|---|---|
| `arcform.yaml` (+ `models/`) | **Protocol** — how they're made | run `arc run` → produces the three tables |
| `build/<table>.datapackage.json` | **Descriptor** — what each is (built by `arc run`, not committed: the open lake holds the published copies) | schema, finetype labels |
| `<table>.overrides.json`, `<table>.nominations.finetype.json`, `<table>.schema.finetype.json` | the descriptor's inputs | the curated half, the declared finetype labels, the drift contract |
| `aliases.csv` | an input to `country_names` | the spellings Meridian adds, each with its reason |

## The Protocol

`arc run` (arcform) executes `arcform.yaml`. One **Run** → one version of each table. The step DAG:

1. **fetch** — Natural Earth's `ne_110m_admin_0_countries.zip` and `ne_50m_admin_0_countries.zip`, each a zipped shapefile.
2. **extract** — each shapefile's members and its `VERSION.txt`.
3. **load** (`models/load.sql`) — read each shapefile with DuckDB's spatial extension (`ST_Read`), check each release, and choose each country's key (see below), by the same rule at both scales.
4. **countries**, **names** (`models/`) — build each table: the countries at each scale with their outlines through `ST_AsGeoJSON`, and the name keys of the 1:110m countries with `aliases.csv` added.
5. **export** — write each table's zstd Parquet to `build/stage/`, ordered by its primary key.
6. **describe** — emit each descriptor from its Parquet, typed by finetype with the table's nominations and overrides applied.
7. **validate** — gate each Parquet against its `<table>.schema.finetype.json`.
8. **stamp** — write each published `build/<table>.parquet` with its finished descriptor in the footer, and `build/<table>.datapackage.json` beside it.
9. **check before publishing** — the `emit_*` steps read each table's published descriptor from the open lake to `build/published/`, each `validate_descriptor_*` step (`frictionless_validate@1`) validates its built descriptor through the Frictionless reference implementation, and shared `check:` steps under `contracts/licence/` enforce the licence rules. Data-to-descriptor checks and overrides enforcement already ran in `describe_*`, and `publish` under `on_descriptor_change: fail` refuses dropping a curated constraint. `check_inputs_label_agreement`, `prepare_label_agreement` and the four `check_label_agreement_*` steps under `contracts/label_agreement/` hold each built per-table descriptor, as a package named by its table, to strict label agreement against the lake's descriptors (`emit_descriptors`' `all`, `build/lake_descriptors.json`) and `datasets/label-agreement.json`. A failing check stops the run before publish.
10. **publish** (`ducklake_write`) — write the three tables into the open lake as one snapshot, each upserted on its key, with each descriptor in the lake's `meta` schema and a readable Parquet copy per table at `naturalearth/<table>.parquet`.

Produces `build/countries_110m.parquet`, `build/countries_50m.parquet` and `build/country_names.parquet`, about 1.2 MB together, of which `countries_50m` is about 1 MB.

## The key

`iso_a3` is the key of `countries_110m` and `countries_50m`, and it is never NULL. Natural Earth sets `ISO_A3` to `-99` where ISO's code is disputed or missing and gives the code a map should use in `ISO_A3_EH`: France and Norway carry `-99` in `ISO_A3` and `FRA` and `NOR` in `ISO_A3_EH`. So the key is `ISO_A3_EH`, with two exceptions, where it is Natural Earth's own `ADM0_A3` instead:

- **No ISO code.** Northern Cyprus, Somaliland and Kosovo, and at 1:50m Siachen Glacier, have `-99` in `ISO_A3_EH`, and take `CYN`, `SOL`, `KOS` and `KAS`.
- **Another country's ISO code.** At 1:50m the Indian Ocean Territories and the Ashmore and Cartier Islands carry Australia's `AUS` in `ISO_A3_EH`. Where two rows carry one code, the row whose `ADM0_A3` is that code keeps it (Australia) and the others take their `ADM0_A3` (`IOA`, `ATC`).

So all 177 and all 242 have a key and none is dropped, and every 1:110m country has the same key at 1:50m. `iso_a2` takes `ISO_A2_EH` the same way (`XK` for Kosovo) and is NULL where Natural Earth has none (Northern Cyprus, Somaliland, Siachen Glacier) or where it is another country's (`AU` for the two Australian territories). `load` fails the run on a missing or repeated key, a malformed `iso_a2`, or an empty shape.

## The names

`country_names` gathers every spelling Natural Earth gives a country and folds each to a key with DuckDB's `strip_accents(lower(trim(x)))`. The spellings come from four ranked sources:

| Rank | Source |
|---|---|
| 0 | `aliases.csv`: common abbreviations Natural Earth's fields do not carry (`usa`, `us`, `uk`, `rsa`, `eire`), each with its reason |
| 1 | the country's own codes and English names: `iso_a3`, `iso_a2`, `NAME`, `NAME_LONG`, `FORMAL_EN`, `ADMIN`, `NAME_ALT` |
| 2 | its name in each of Natural Earth's 26 languages, `NAME_AR` to `NAME_ZHT` |
| 3 | `SOVEREIGNT`, the country it belongs to |

A key resolves to the country that carries it at the best rank it appears at. Without the ranks, a key any two countries share would be ambiguous, and several common ones are: New Caledonia and the French Southern Lands have `SOVEREIGNT` France, Greenland has Denmark, the Falklands the United Kingdom and Puerto Rico the United States, and `ao`, `bi` and `nga` are Angola's, Burundi's and Nigeria's codes as well as Vietnamese for Austria, Belgium and Russia. Ranked, each of those means the country a reader expects. A key two countries carry at the same best rank would mean either, so it is left out, and the `names` step prints each such key in the run log; release 5.1.1 has none. `names` fails the run on an alias or `iso_a3` left blank, an alias whose `iso_a3` is not a country here, an alias without a reason, or an alias repeated.

## The release

Natural Earth serves its current release at a fixed URL, and the archive's `VERSION.txt` states it. `load` fails the run unless each archive's says `5.1.1`, the release every descriptor names, so a new release is taken by a person, who updates the descriptors and that check together.

## Publish

The last step publishes the three tables into the open lake (<https://openlake.meridian.online/>), a DuckLake catalog on R2 that readers attach over https without a credential. With all three of `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY` and `R2_ACCOUNT_ID` set, from a `.env` here (`cp .env.example .env`, fill it in; `.env` and its variants are gitignored) or from the environment, every `arc run` publishes into the live lake. `arc run --publish` only makes a missing credential fail the run instead of falling back. With any of the three unset, a plain `arc run` still succeeds: the step says it published locally, names the missing variables, and writes a lake into `build/lake/open.ducklake` that attaches and reads back offline. For local work, keep `.env` absent and the variables unset, and keep the credential in a file outside the Protocol folder, exported only for the publishing command, in a subshell: `(set -a; . /path/outside/repo/openlake.env; set +a; arc run --publish)`. Readers need DuckDB 2.0 or later. An unchanged rebuild commits nothing. [`docs/publishing.md`](../../docs/publishing.md) says what a publisher needs first and the path from a branch to the lake.

## Run

Needs the `arc` binary, `duckdb` with its `spatial` extension (the `load` step installs it), `uv` (for the checks), and `finetype` with its DuckDB extension (`FINETYPE_DUCKDB_EXT`): `arc run`. The archives are about 210 KB and 780 KB, and the full run takes under a minute.

## The step list

<!-- protocol-steps: generated from arcform.yaml by scripts/check_protocol_readme.py — do not edit this block by hand -->

All 39 steps are `sql:` models, `check:` or `measure:` steps, or typed `op:` operators from the arcform catalog. This Protocol runs no opaque `command:`/shell step.

| # | Step | How it runs |
|---|---|---|
| 1 | `fetch_countries` | `op: http_fetch@1` |
| 2 | `extract_countries` | `op: archive_extract@1` |
| 3 | `fetch_countries_50m` | `op: http_fetch@1` |
| 4 | `extract_countries_50m` | `op: archive_extract@1` |
| 5 | `load` | `sql: models/load.sql` |
| 6 | `countries` | `sql: models/countries.sql` |
| 7 | `names` | `sql: models/names.sql` |
| 8 | `export_countries_110m` | `op: parquet_export@1` |
| 9 | `export_countries_50m` | `op: parquet_export@1` |
| 10 | `export_country_names` | `op: parquet_export@1` |
| 11 | `describe_countries_110m` | `op: datapackage_describe@1` |
| 12 | `describe_countries_50m` | `op: datapackage_describe@1` |
| 13 | `describe_country_names` | `op: datapackage_describe@1` |
| 14 | `validate_countries_110m` | `op: finetype_validate@1` |
| 15 | `validate_countries_50m` | `op: finetype_validate@1` |
| 16 | `validate_country_names` | `op: finetype_validate@1` |
| 17 | `emit_descriptors` | `op: lake_descriptor@1` |
| 18 | `emit_countries_50m` | `op: lake_descriptor@1` |
| 19 | `emit_country_names` | `op: lake_descriptor@1` |
| 20 | `stamp_countries_110m` | `op: parquet_export@1` |
| 21 | `stamp_countries_50m` | `op: parquet_export@1` |
| 22 | `stamp_country_names` | `op: parquet_export@1` |
| 23 | `validate_descriptor_countries_110m` | `op: frictionless_validate@1` |
| 24 | `validate_descriptor_countries_50m` | `op: frictionless_validate@1` |
| 25 | `validate_descriptor_country_names` | `op: frictionless_validate@1` |
| 26 | `check_inputs_licence` | `sql: models/check_inputs_licence.sql` |
| 27 | `check_licence_identifier` | `check: ../../contracts/licence/identifier.sql` |
| 28 | `check_licence_noncommercial_restriction` | `check: ../../contracts/licence/noncommercial_restriction.sql` |
| 29 | `check_licence_notices_table` | `check: ../../contracts/licence/notices_table.sql` |
| 30 | `check_licence_notice` | `check: ../../contracts/licence/notice.sql` |
| 31 | `check_inputs_label_agreement` | `sql: models/check_inputs_label_agreement.sql` |
| 32 | `prepare_label_agreement` | `sql: ../../contracts/label_agreement/prepare.sql` |
| 33 | `check_label_agreement_inputs_valid` | `check: ../../contracts/label_agreement/inputs_valid.sql` |
| 34 | `check_label_agreement_open_differences` | `check: ../../contracts/label_agreement/open_differences.sql` |
| 35 | `check_label_agreement_stale_reasons` | `check: ../../contracts/label_agreement/stale_reasons.sql` |
| 36 | `check_label_agreement_corrections` | `check: ../../contracts/label_agreement/corrections.sql` |
| 37 | `measure_published_rows` | `measure: measures/published_rows.sql` |
| 38 | `check_row_count_bound` | `check: ../../contracts/row_count/within_bound.sql` |
| 39 | `publish` | `op: ducklake_write@1` |

<!-- /protocol-steps -->
