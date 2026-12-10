# `naturalearth` — the world's countries at 1:110m, 1:50m and 1:10m, its land at 1:50m, its states and provinces at 1:10m, and the countries' names

Natural Earth's countries (`admin_0_countries`, release 5.1.1) at three scales, 1:110m, the small-scale generalisation meant for a world map, 1:50m, the medium scale that also draws small islands and microstates, and 1:10m, the most detailed, Natural Earth's land at 1:50m (`ne_50m_land`, release 4.1.0), and its states and provinces at 1:10m (`admin_1_states_provinces`, release 5.1.1), as six tables built in one Run:

| Table | Address | Job | Rows (2026-11-27) |
|---|---|---|---|
| `countries_110m` | `naturalearth/countries_110m` | one row per country or territory Natural Earth draws: its ISO codes, name, continent and outline as GeoJSON text | 177 |
| `countries_50m` | `naturalearth/countries_50m` | the same at 1:50m: every 1:110m country with the same `iso_a3`, and 65 more countries and territories, Singapore and the Maldives among them | 242 |
| `countries_10m` | `naturalearth/countries_10m` | the same at 1:10m: every 1:50m country with the same `iso_a3`, and 16 more places, such as the Coral Sea Islands, Clipperton Island, Bir Tawil and the Spratly Islands (built 2026-12-09, not yet published) | 258 |
| `land_50m` | `naturalearth/land_50m` | one row per polygon of land at 1:50m, keyed by its position in Natural Earth's file, with the zoom from which a web map shows it and its outline as GeoJSON text (built 2026-12-09, not yet published) | 1,420 |
| `states_provinces_10m` | `naturalearth/states_provinces_10m` | one row per first-level division of a country at 1:10m (a state, province, region or oblast), keyed on Natural Earth's `adm1_code`, with its ISO 3166-2 code, its country's `iso_a3`, its names in Natural Earth's 26 languages and its outline as GeoJSON text (built 2026-12-09, not yet published) | 4,596 |
| `country_names` | `naturalearth/country_names` | one row per spelling of a country's name or code, folded to a key, with the country it means, for every country of `countries_50m` (built 2026-12-10 from the 1:50m countries, not yet republished; the published table still holds the 3,875 keys of the 1:110m countries) | 5,330 |

A map draws any of the countries tables with no spatial extension and no network, since each outline is GeoJSON text (`geom`). The three share their columns and their keys, so a map moves between scales by changing the table's name. `land_50m` is the coastline with no borders, for drawing beneath them or alone. `states_provinces_10m` fills a map by state or province, and joins to `countries_10m` on `iso_a3`. Other data that names countries joins to them through `country_names`: fold the column with `strip_accents(lower(trim(x)))`, join on `name_key`, and join `iso_a3` to either table. `country_names` holds the names of the 242 countries of `countries_50m`, which take in every country of `countries_110m` under the same `iso_a3`, so a name join reaches both of those; it does not yet reach the 16 that only `countries_10m` draws, which data keyed on ISO codes joins to. All six are registered in `../registry.json`. This directory holds their facets:

| File | Facet | Answers |
|---|---|---|
| `arcform.yaml` (+ `models/`) | **Protocol** — how they're made | run `arc run` → produces the six tables |
| `build/<table>.datapackage.json` | **Descriptor** — what each is (built by `arc run`, not committed: the open lake holds the published copies) | schema, finetype labels |
| `<table>.overrides.json`, `<table>.nominations.finetype.json`, `<table>.schema.finetype.json` | the descriptor's inputs | the curated half, the declared finetype labels, the drift contract |
| `aliases.csv` | an input to `country_names` | the spellings Meridian adds, each with its reason |

## The Protocol

`arc run` (arcform) executes `arcform.yaml`. One **Run** → one version of each table. The step DAG:

1. **fetch** — Natural Earth's `ne_110m_admin_0_countries.zip`, `ne_50m_admin_0_countries.zip`, `ne_10m_admin_0_countries.zip`, `ne_50m_land.zip` and `ne_10m_admin_1_states_provinces.zip`, each a zipped shapefile.
2. **extract** — each shapefile's members and its `VERSION.txt`.
3. **load** (`models/load.sql`) — read each shapefile with DuckDB's spatial extension (`ST_Read`), check each release, and choose each country's key (see below), by the same rule at every scale, each land polygon's, and each state or province's and its country.
4. **countries**, **land**, **states_provinces**, **names** (`models/`) — build each table: the countries at each scale, the land's polygons and the states and provinces with their outlines through `ST_AsGeoJSON`, and the name keys of the 1:50m countries with `aliases.csv` added.
5. **export** — write each table's zstd Parquet to `build/stage/`, ordered by its primary key.
6. **describe** — emit each descriptor from its Parquet, typed by finetype with the table's nominations and overrides applied.
7. **validate** — gate each Parquet against its `<table>.schema.finetype.json`.
8. **stamp** — write each published `build/<table>.parquet` with its finished descriptor in the footer, and `build/<table>.datapackage.json` beside it.
9. **check before publishing** — the `emit_*` steps read each table's published descriptor from the open lake to `build/published/`, each `validate_descriptor_*` step (`frictionless_validate@1`) validates its built descriptor through the Frictionless reference implementation, and shared `check:` steps under `contracts/licence/` enforce the licence rules. Data-to-descriptor checks and overrides enforcement already ran in `describe_*`, and `publish` under `on_descriptor_change: fail` refuses dropping a curated constraint. `check_inputs_label_agreement`, `prepare_label_agreement` and the four `check_label_agreement_*` steps under `contracts/label_agreement/` hold each built per-table descriptor, as a package named by its table, to strict label agreement against the lake's descriptors (`emit_descriptors`' `all`, `build/lake_descriptors.json`) and `datasets/label-agreement.json`. A failing check stops the run before publish.
10. **publish** (`ducklake_write`) — write the six tables into the open lake as one snapshot, each upserted on its key, with each descriptor in the lake's `meta` schema and a readable Parquet copy per table at `naturalearth/<table>.parquet`.

Produces `build/countries_110m.parquet`, `build/countries_50m.parquet`, `build/countries_10m.parquet`, `build/land_50m.parquet`, `build/states_provinces_10m.parquet` and `build/country_names.parquet`, about 25 MB together, of which `states_provinces_10m` is about 16.4 MB, `countries_10m` 6.6 MB, `countries_50m` 1 MB and `land_50m` 0.6 MB.

## The key

`iso_a3` is the key of each countries table, and it is never NULL. Natural Earth sets `ISO_A3` to `-99` where ISO's code is disputed or missing and gives the code a map should use in `ISO_A3_EH`: France and Norway carry `-99` in `ISO_A3` and `FRA` and `NOR` in `ISO_A3_EH`. So the key is `ISO_A3_EH`, with two exceptions, where it is Natural Earth's own `ADM0_A3` instead:

- **No ISO code.** Northern Cyprus, Somaliland and Kosovo, and at 1:50m Siachen Glacier, have `-99` in `ISO_A3_EH`, and take `CYN`, `SOL`, `KOS` and `KAS`. 1:10m adds ten more, among them Bir Tawil (`BRT`), the Spratly Islands (`PGA`), Scarborough Reef (`SCR`) and the two Sovereign Base Areas on Cyprus (`WSB`, `ESB`).
- **Another country's ISO code.** At 1:50m the Indian Ocean Territories and the Ashmore and Cartier Islands carry Australia's `AUS` in `ISO_A3_EH`. Where two rows carry one code, the row whose `ADM0_A3` is that code keeps it (Australia) and the others take their `ADM0_A3` (`IOA`, `ATC`). 1:10m adds four more by the same rule: the Coral Sea Islands (`AUS`, so `CSI`), Brazilian Island (`BRA`, so `BRI`), Clipperton Island (`FRA`, so `CLP`) and the Baykonur Cosmodrome (`KAZ`, so `KAB`).

So all 177, 242 and 258 have a key and none is dropped, and every country has the same key at each finer scale. `iso_a2` takes `ISO_A2_EH` the same way (`XK` for Kosovo) and is NULL where Natural Earth has none (Northern Cyprus, Somaliland, Siachen Glacier, and at 1:10m ten more) or where it is another country's (`AU` for the Australian territories, and at 1:10m `BR`, `FR` and `KZ`). `load` fails the run on a missing or repeated key, a malformed `iso_a2`, or an empty shape.

## The land

`land_50m` has no code to key on, so each polygon is keyed by `land_id`, its position in Natural Earth's file counted from 1. The ids are the same on every build of a release, but not names a polygon keeps: a new release may number them differently, and the descriptor says so. Each polygon is a row of its own rather than the world as one MultiPolygon, which would be one 2.2 MB cell and lose `min_zoom`, the web map zoom from which Natural Earth means each polygon to be drawn (0 for the continents, 4 for the smallest islands). The longest outline is about 386,000 characters. Every polygon's `featurecla` is `Land` and `scalerank` 0, so neither is kept. `load` fails the run on an empty shape or a missing `min_zoom`.

## The states and provinces

`states_provinces_10m` is Natural Earth's only worldwide set of first-level divisions: its 1:110m file covers only the United States and its 1:50m file nine large countries. It is published as drawn, with no simplification and no split by country: the table is about 16.4 MB, and the longest outline, Nunavut's, is about 1.5 million characters of GeoJSON.

ISO 3166-2 cannot be its key. Release 5.1.1 gives one code to more than one row 60 times, 155 rows in all, where Natural Earth draws finer pieces than ISO names: the 17 cities of Metro Manila all carry `PH-MNL`, Bosnia's nine cantons `BA-BIH`, and Lord Howe Island New South Wales's `AU-NSW`. And 189 rows carry a code of Natural Earth's own making instead of ISO's, ending in `~` (`XK-X01~` for each of Kosovo's 30 municipalities, `-99-X04~` for Northern Cyprus), or once `AI-X00`. So the key is `adm1_code`, Natural Earth's own code for each division (`AUS-2654` for New South Wales), which is unique and never NULL in this release, though a new release may change it. `iso_3166_2` keeps Natural Earth's ISO code, NULL for those 189, and a code that repeats joins to each of its rows. Its country prefix is ISO's view: Crimea and Sevastopol carry `UA-43` and `UA-40` beside `iso_a3` `RUS`, Natural Earth's de facto view.

`iso_a3` is the key of the division's country in `countries_10m`, found through Natural Earth's `ADM0_A3`, which both files carry, so Christmas Island's divisions take `IOA` as their country does there. 251 of the 258 countries have divisions. Every name column Natural Earth carries is kept: `name`, `name_alt`, `name_local`, and `name_ar` to `name_zht`, one for each of its 26 languages, with `type` and `type_en`, the kind of division. Seven slivers (`adm1_code` ending `+99?`, such as a piece of Antarctica) have no name in any language and are kept, so a map has no hole. `load` fails the run on a missing or repeated `adm1_code`, an `ADM0_A3` that is not a 1:10m country, a malformed `iso_3166_2`, or an empty shape.

## The names

`country_names` gathers every spelling Natural Earth gives a country and folds each to a key with DuckDB's `strip_accents(lower(trim(x)))`. The spellings come from four ranked sources:

| Rank | Source |
|---|---|
| 0 | `aliases.csv`: common abbreviations Natural Earth's fields do not carry (`usa`, `us`, `uk`, `rsa`, `eire`), each with its reason |
| 1 | the country's own codes and English names: `iso_a3`, `iso_a2`, `NAME`, `NAME_LONG`, `FORMAL_EN`, `ADMIN`, `NAME_ALT` |
| 2 | its name in each of Natural Earth's 26 languages, `NAME_AR` to `NAME_ZHT` |
| 3 | `SOVEREIGNT`, the country it belongs to |

A key resolves to the country that carries it at the best rank it appears at. Without the ranks, a key any two countries share would be ambiguous, and several common ones are: New Caledonia and the French Southern Lands have `SOVEREIGNT` France, Greenland has Denmark, the Falklands the United Kingdom and Puerto Rico the United States, and `ao`, `bi` and `nga` are Angola's, Burundi's and Nigeria's codes as well as Vietnamese for Austria, Belgium and Russia. Ranked, each of those means the country a reader expects. A key two countries carry at the same best rank would mean either, so it is left out, and the `names` step prints each such key in the run log. Release 5.1.1 has four, each a name in one language that two of the 1:50m countries share: `san martin`, `sao martinho` and `αγιος μαρτινος`, Spanish, Portuguese and Greek for both Saint-Martin and Sint Maarten, and `टग`, Hindi for both Togo and Tonga. Building from the 1:110m countries, which had neither Saint-Martin, Sint Maarten nor Tonga, left `टग` with Togo; every other key the 1:110m build gave keeps its country. `names` fails the run on an alias or `iso_a3` left blank, an alias whose `iso_a3` is not a country here, an alias without a reason, or an alias repeated.

## The release

Natural Earth serves its current release at a fixed URL, and the archive's `VERSION.txt` states it. `load` fails the run unless each countries archive's and the states and provinces archive's says `5.1.1` and the land archive's `4.1.0`, the release each descriptor names, so a new release is taken by a person, who updates the descriptors and that check together. Natural Earth serves land, a physical theme, with the `VERSION.txt` of 4.1.0 beside its 5.1.1 countries, since it has not redrawn the land since.

## Publish

The last step publishes the six tables into the open lake (<https://openlake.meridian.online/>), a DuckLake catalog on R2 that readers attach over https without a credential. With all three of `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY` and `R2_ACCOUNT_ID` set, from a `.env` here (`cp .env.example .env`, fill it in; `.env` and its variants are gitignored) or from the environment, every `arc run` publishes into the live lake. `arc run --publish` only makes a missing credential fail the run instead of falling back. With any of the three unset, a plain `arc run` still succeeds: the step says it published locally, names the missing variables, and writes a lake into `build/lake/open.ducklake` that attaches and reads back offline. For local work, keep `.env` absent and the variables unset, and keep the credential in a file outside the Protocol folder, exported only for the publishing command, in a subshell: `(set -a; . /path/outside/repo/openlake.env; set +a; arc run --publish)`. Readers need DuckDB 2.0 or later. An unchanged rebuild commits nothing. [`docs/publishing.md`](../../docs/publishing.md) says what a publisher needs first and the path from a branch to the lake.

## Run

Needs the `arc` binary, `duckdb` with its `spatial` extension (the `load` step installs it), `uv` (for the checks), and `finetype` with its DuckDB extension (`FINETYPE_DUCKDB_EXT`): `arc run`. The archives are about 210 KB, 780 KB, 4.7 MB, 450 KB and 14.9 MB, and the full run takes a few minutes.

## The step list

<!-- protocol-steps: generated from arcform.yaml by scripts/check_protocol_readme.py — do not edit this block by hand -->

All 65 steps are `sql:` models, `check:` or `measure:` steps, or typed `op:` operators from the arcform catalog. This Protocol runs no opaque `command:`/shell step.

| # | Step | How it runs |
|---|---|---|
| 1 | `fetch_countries` | `op: http_fetch@1` |
| 2 | `extract_countries` | `op: archive_extract@1` |
| 3 | `fetch_countries_50m` | `op: http_fetch@1` |
| 4 | `extract_countries_50m` | `op: archive_extract@1` |
| 5 | `fetch_countries_10m` | `op: http_fetch@1` |
| 6 | `extract_countries_10m` | `op: archive_extract@1` |
| 7 | `fetch_land_50m` | `op: http_fetch@1` |
| 8 | `extract_land_50m` | `op: archive_extract@1` |
| 9 | `fetch_states_provinces_10m` | `op: http_fetch@1` |
| 10 | `extract_states_provinces_10m` | `op: archive_extract@1` |
| 11 | `load` | `sql: models/load.sql` |
| 12 | `countries` | `sql: models/countries.sql` |
| 13 | `land` | `sql: models/land.sql` |
| 14 | `states_provinces` | `sql: models/states_provinces.sql` |
| 15 | `names` | `sql: models/names.sql` |
| 16 | `export_countries_110m` | `op: parquet_export@1` |
| 17 | `export_countries_50m` | `op: parquet_export@1` |
| 18 | `export_countries_10m` | `op: parquet_export@1` |
| 19 | `export_land_50m` | `op: parquet_export@1` |
| 20 | `export_states_provinces_10m` | `op: parquet_export@1` |
| 21 | `export_country_names` | `op: parquet_export@1` |
| 22 | `describe_countries_110m` | `op: datapackage_describe@1` |
| 23 | `describe_countries_50m` | `op: datapackage_describe@1` |
| 24 | `describe_countries_10m` | `op: datapackage_describe@1` |
| 25 | `describe_land_50m` | `op: datapackage_describe@1` |
| 26 | `describe_states_provinces_10m` | `op: datapackage_describe@1` |
| 27 | `describe_country_names` | `op: datapackage_describe@1` |
| 28 | `validate_countries_110m` | `op: finetype_validate@1` |
| 29 | `validate_countries_50m` | `op: finetype_validate@1` |
| 30 | `validate_countries_10m` | `op: finetype_validate@1` |
| 31 | `validate_land_50m` | `op: finetype_validate@1` |
| 32 | `validate_states_provinces_10m` | `op: finetype_validate@1` |
| 33 | `validate_country_names` | `op: finetype_validate@1` |
| 34 | `emit_descriptors` | `op: lake_descriptor@1` |
| 35 | `emit_countries_50m` | `op: lake_descriptor@1` |
| 36 | `emit_countries_10m` | `op: lake_descriptor@1` |
| 37 | `emit_land_50m` | `op: lake_descriptor@1` |
| 38 | `emit_states_provinces_10m` | `op: lake_descriptor@1` |
| 39 | `emit_country_names` | `op: lake_descriptor@1` |
| 40 | `stamp_countries_110m` | `op: parquet_export@1` |
| 41 | `stamp_countries_50m` | `op: parquet_export@1` |
| 42 | `stamp_countries_10m` | `op: parquet_export@1` |
| 43 | `stamp_land_50m` | `op: parquet_export@1` |
| 44 | `stamp_states_provinces_10m` | `op: parquet_export@1` |
| 45 | `stamp_country_names` | `op: parquet_export@1` |
| 46 | `validate_descriptor_countries_110m` | `op: frictionless_validate@1` |
| 47 | `validate_descriptor_countries_50m` | `op: frictionless_validate@1` |
| 48 | `validate_descriptor_countries_10m` | `op: frictionless_validate@1` |
| 49 | `validate_descriptor_land_50m` | `op: frictionless_validate@1` |
| 50 | `validate_descriptor_states_provinces_10m` | `op: frictionless_validate@1` |
| 51 | `validate_descriptor_country_names` | `op: frictionless_validate@1` |
| 52 | `check_inputs_licence` | `sql: models/check_inputs_licence.sql` |
| 53 | `check_licence_identifier` | `check: ../../contracts/licence/identifier.sql` |
| 54 | `check_licence_noncommercial_restriction` | `check: ../../contracts/licence/noncommercial_restriction.sql` |
| 55 | `check_licence_notices_table` | `check: ../../contracts/licence/notices_table.sql` |
| 56 | `check_licence_notice` | `check: ../../contracts/licence/notice.sql` |
| 57 | `check_inputs_label_agreement` | `sql: models/check_inputs_label_agreement.sql` |
| 58 | `prepare_label_agreement` | `sql: ../../contracts/label_agreement/prepare.sql` |
| 59 | `check_label_agreement_inputs_valid` | `check: ../../contracts/label_agreement/inputs_valid.sql` |
| 60 | `check_label_agreement_open_differences` | `check: ../../contracts/label_agreement/open_differences.sql` |
| 61 | `check_label_agreement_stale_reasons` | `check: ../../contracts/label_agreement/stale_reasons.sql` |
| 62 | `check_label_agreement_corrections` | `check: ../../contracts/label_agreement/corrections.sql` |
| 63 | `measure_published_rows` | `measure: measures/published_rows.sql` |
| 64 | `check_row_count_bound` | `check: ../../contracts/row_count/within_bound.sql` |
| 65 | `publish` | `op: ducklake_write@1` |

<!-- /protocol-steps -->
