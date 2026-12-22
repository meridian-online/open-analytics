# Postcode reference data for the US, Great Britain and Australia

Spec, 2026-12-22. Six hosted tables an analyst can join a postcode column to: where the postcode is, and what kind of area it is. Canada is held (see "Canada" below).

## Goals

- Host postcode geography and area statistics from the national statistical agencies, which publish them openly because the postal operators' own files are not open.
- Each table is built by a Protocol under `datasets/`, tested by `arc test` on fixtures, and ends in the same pre-publish checks and `publish` step as every other Protocol here.
- Every licence was read at its issuer on 2026-12-22 before a table was designed, and each table carries the notice its licence asks for.
- Northern Ireland's `BT` postcodes are never in a built table, and a run that would let one through fails.

## Non-goals

- **No publish.** This branch builds and tests. Nothing is written to the open lake; each publish is asked for separately, table by table.
- **No outlines.** No polygons for ZCTAs or Postal Areas, and no centroids for Postal Areas (the ABS centroid needs the 56 MB boundary file). Both can be added later without changing a column.
- **No Scottish or Welsh deprivation index.** England's only.
- **No postal operator data**: USPS ZIP Codes, Royal Mail PAF, Australia Post postcodes, Canada Post postal codes.
- **No website pages.** Dataset pages live in the website's repository.

## The tables

| Address | Rows (about) | Key | Source | Licence |
|---|---|---|---|---|
| `census/zcta_2020` | 33,791 | `zcta` | Census Bureau 2026 Gazetteer, ZCTA file | `other-pd` |
| `census/acs_zcta` | 33,772 | `zcta` | ACS 5-year 2020 to 2024, table-based summary file | `other-pd` |
| `ons/postcodes_gb` | 2,655,000 | `postcode` | ONS Postcode Directory, November 2026 | `OGL-UK-3.0` |
| `mhclg/imd_england` | 33,755 | `lsoa_code` | English Indices of Deprivation 2025, File 7 | `OGL-UK-3.0` |
| `abs/poa_2021` | 2,641 | `poa_code` | ABS ASGS Edition 3, Postal Areas allocation file | `CC-BY-4.0` |
| `abs/seifa_poa_2021` | 2,641 | `poa_code` | ABS SEIFA 2021, Postal Area indexes | `CC-BY-4.0` |

They are plain tables, not code lists: a postcode has no description text, so the ten-column code-list contract does not fit. Each has one primary key, a `release` column with one value, and is exported in key order.

Four Protocols, one per source family:

| Folder | `name:` | Publishes |
|---|---|---|
| `datasets/zcta` | `zcta_2020` | `census.zcta_2020`, `census.acs_zcta` |
| `datasets/postcodes_gb` | `postcodes_gb` | `ons.postcodes_gb` |
| `datasets/imd_england` | `imd_england` | `mhclg.imd_england` |
| `datasets/poa` | `poa_2021` | `abs.poa_2021`, `abs.seifa_poa_2021` |

`mhclg` (Ministry of Housing, Communities and Local Government) and `abs` (Australian Bureau of Statistics) are new held namespaces.

### `census/zcta_2020`

One row per 2020 ZIP Code Tabulation Area from `2026_Gaz_zcta_national.zip` (pipe-delimited, header `GEOID|GEOIDFQ|ALAND|AWATER|ALAND_SQMI|AWATER_SQMI|INTPTLAT|INTPTLONG`).

Columns: `zcta` (five digits, text), `geoid` (Census's full identifier, `860Z200US` and the code), `land_area_sq_m`, `water_area_sq_m`, `land_area_sq_mi`, `water_area_sq_mi`, `latitude`, `longitude` (Census's internal point), `release` (`2026 Gazetteer`).

The run fails on a changed header, a code that is not five digits, a repeated code, a `GEOIDFQ` that is not `860Z200US` and the code, a coordinate out of range, or a negative area.

The descriptor says a ZCTA is Census's approximation of a ZIP Code's delivery area and not a ZIP Code, that not every ZIP Code has one, and that the table does not use the USPS's data. "ZIP Code" is a USPS trademark; the table is named for ZCTAs.

### `census/acs_zcta`

One row per ZCTA that the 2020 to 2024 ACS 5-year release tabulates, from eleven table files (`acsdt5y2024-<table>.dat`, pipe-delimited, every geography; ZCTA rows have `GEO_ID` `860Z200US` and the code).

| Column | From |
|---|---|
| `zcta` | last five characters of `GEO_ID` |
| `population`, `population_moe` | B01003 line 1 |
| `median_age`, `median_age_moe` | B01002 line 1 |
| `households`, `households_moe` | B11001 line 1 |
| `median_household_income`, `_moe` | B19013 line 1 |
| `per_capita_income`, `_moe` | B19301 line 1 |
| `poverty_universe`, `below_poverty` | C17002 line 1; lines 2 and 3 summed |
| `housing_units`, `_moe` | B25001 line 1 |
| `occupied_housing_units`, `owner_occupied`, `renter_occupied` | B25003 lines 1, 2, 3 |
| `median_home_value`, `_moe` | B25077 line 1 |
| `median_gross_rent`, `_moe` | B25064 line 1 |
| `population_25_plus`, `bachelors_or_higher` | B15003 line 1; lines 22 to 25 summed |
| `release` | `2020-2024` |

Census's sentinel values (`-666666666`, `-222222222`, `-333333333`, `-555555555`, `-888888888`, `-999999999`) become NULL in estimates and margins of error. A margin of error Census calls controlled (`-555555555`) is NULL, and the descriptor says so. A median at the top or bottom of Census's range keeps Census's boundary figure with a NULL margin, and the descriptor says that too. Sums of lines (`below_poverty`, `bachelors_or_higher`) carry no margin of error and are described as Meridian's sums of Census's lines, not Census figures. Dollar figures are in 2024 inflation-adjusted dollars.

The row set is B01003's ZCTA rows; other tables are left-joined, since some tabulate fewer ZCTAs. The run fails on a changed header in any file, a ZCTA `GEO_ID` of another shape, a repeated ZCTA, an estimate that is negative and not a known sentinel, or a ZCTA absent from `zcta_2020` as built in the same run. The descriptor declares the foreign key to `zcta_2020`.

The Census data API and its terms of service are not used: these are bulk files from `www2.census.gov`.

### `ons/postcodes_gb`

One row per postcode in England, Scotland and Wales, live or terminated, from `Data/ONSPD_NOV_2026_UK.csv` in `ONSPD_NOV_2026.zip` (254 MB; the CSV is 1.5 GB, 2,731,804 rows, 55 columns).

**Rows left out.** Every row whose country code is not England (`E92000001`), Scotland (`S92000003`) or Wales (`W92000004`): Northern Ireland (63,350 `BT` rows), and the Channel Islands and Isle of Man (13,176 `GY`, `JE` and `IM` rows). ONS's licence page excludes "Northern Ireland data (postcodes starting with BT)" from the open grant, as whole rows. No issuer statement covers the Crown Dependencies' rows, and they carry no coordinates.

Three guards, each failing the run:

1. In the source, the rows whose postcode starts `BT` and the rows whose country is `N92000002` must be the same set. A file where they differ is refused, since one filter alone would then miss rows.
2. The built table holds no postcode starting `BT`, `GY`, `JE` or `IM` and no country but the three.
3. A country code the load does not know is refused, not passed through.

**Columns left out.** The Output Area Classification indicators (`oac01ind`, `oac11ind`, `oac21ind`), which a third party produces and whose licence was not read; the deprivation ranks (`imd20ind`, `imd25ind`), since England's are in `mhclg/imd_england` in full; and superseded-vintage and health geography columns.

**Columns.** `postcode` (ONS's `pcds`, one space, `SW1A 1AA`), `postcode_compact` (no space, `SW1A1AA`), `outcode`, `live` (no termination date), `date_introduced` and `date_terminated` (`YYYY-MM`), `user_type` (`small` or `large`), `easting`, `northing`, `grid_quality` (ONS's 1 to 9), `latitude`, `longitude`, `country_code`, `country`, `region_code`, `region` (England only), `local_authority_code`, `local_authority`, `ward_code`, `constituency_code`, `oa21_code`, `lsoa21_code`, `msoa21_code`, `rural_urban_2021`, `release` (`November 2026`).

ONS's pseudo codes (`E99999999`, `S99999999`, `W99999999` and the like) become NULL. A missing position (`lat` 99.999999, `gridind` 9) is NULL in all four position columns. Names come from the lookup files in the ZIP's `Documents` folder; the run fails if a local authority, region or country code has no name.

ONS's column names carry a vintage (`lad26cd`, `lsoa21cd`). The load names each source column it reads and fails on a missing one, so a release that moves a vintage is refused until a person maps it.

`lsoa21_code` joins `mhclg/imd_england.lsoa_code` for England's rows. The descriptor says so in prose; no foreign key is declared, since Scotland's and Wales's rows have no match there.

### `mhclg/imd_england`

One row per 2021 Lower layer Super Output Area in England, from File 7 of the English Indices of Deprivation 2025 (CSV, 56 columns, 33,755 rows).

Columns: `lsoa_code`, `lsoa_name`, `local_authority_code`, `local_authority` (2024 districts); then `<x>_score`, `<x>_rank`, `<x>_decile` for each of `imd`, `income`, `employment`, `education`, `health`, `crime`, `housing_barriers`, `living_environment`, `idaci`, `idaopi`, and the six sub-domains `children_young_people`, `adult_skills`, `geographical_barriers`, `wider_barriers`, `indoors`, `outdoors`; then `population_total`, `population_children_0_15`, `population_older_60_plus`, `population_working_age_18_66` (mid-2022); and `release` (`2025`).

Rank 1 and decile 1 are the most deprived. The load reads columns by position against the full expected header (one of MHCLG's headers is cut short in the file), and fails on a changed header, a code that is not `E01` and eight digits, a repeated code, a rank outside 1 to 33,755 or a decile outside 1 to 10.

### `abs/poa_2021`

One row per Postal Area, from `POA_2021_AUST.xlsx` (one row per Mesh Block: `MB_CODE_2021`, `POA_CODE_2021`, `POA_NAME_2021`, `AUS_CODE_2021`, `AUS_NAME_2021`, `AREA_ALBERS_SQKM`, `ASGS_LOCI_URI_2021`).

Columns: `poa_code` (four digits, text), `area_sq_km` (Mesh Block areas summed), `mesh_blocks`, `state` (the state or territory holding most of its area, as ABS abbreviates it), `states` (every state it lies in, comma-separated), `crosses_state_border`, `uri` (ABS's linked-data identifier), `release` (`ASGS Edition 3 (2021)`).

The state is the first digit of each Mesh Block's code. ABS's three special-purpose codes (`9494`, `9797`, `ZZZZ`) are not Postal Areas and are left out; the run fails on a non-numeric code other than `ZZZZ`, a Mesh Block listed twice, or a Postal Area with no area.

The descriptor says a Postal Area is the ABS's approximation of a postcode built from Mesh Blocks, that it does not match Australia Post's postcodes, that postcodes with no street delivery are not included, and that ABS has since published Postal Areas 2026, which this table is not.

### `abs/seifa_poa_2021`

One row per Postal Area, from Tables 2 to 6 of `Postal Area, Indexes, SEIFA 2021.xlsx`.

Columns: `poa_code`, `usual_resident_population`, `state` (ABS's, or `Cross Border`), `crosses_state_border`, `caution` (ABS's flag that the area is not well represented by SA1s); for each of `irsd`, `irsad`, `ier`, `ieo`: `_score`, `_rank`, `_decile`, `_percentile`, `_state_rank`, `_state_decile`, `_state_percentile`, `_min_sa1_score`, `_max_sa1_score`, `_population_share_unscored`; and `release` (`SEIFA 2021`).

The 14 Postal Areas ABS gave no score (Table 6, less the two special codes) are rows with their population and NULL scores, and the three with one index only keep it. So the table has the same 2,641 codes as `poa_2021`, the descriptor declares the foreign key, and the run fails if the two code sets differ. `NA` and `-` become NULL. Decile 1 is the most disadvantaged.

Cross-check, failing the run: for a Postal Area in one state, SEIFA's `state` equals `poa_2021.state`; and SEIFA's cross-border flag equals `poa_2021.crosses_state_border`.

## Licence notices

No new licence identifier is needed. `datasets/licence-notices.json` already holds all three.

- **Census (`other-pd`).** No notice is required. The descriptions cite the Census Bureau as the source, as Census asks, and say Census does not endorse the tables.
- **ONS postcodes (`OGL-UK-3.0`).** ONS specifies three statements, carried verbatim as `x-attribution` and in the description: "Contains OS data © Crown copyright and database right 2026. Contains Royal Mail data © Royal Mail copyright and database right 2026. Source: Office for National Statistics licensed under the Open Government Licence v.3.0." ONS writes `v.3.0`; the notice check looks for `Open Government Licence v3.0`, so the attribution ends with one more sentence naming the licence in that form. `x-changes` says what was left out and derived. The Gridlink name and logo are not used.
- **MHCLG (`OGL-UK-3.0`).** MHCLG specifies no statement, so the licence's default applies: "Contains public sector information licensed under the Open Government Licence v3.0.", after a line naming the source.
- **ABS (`CC-BY-4.0`).** "Based on Australian Bureau of Statistics data: <product>, © Commonwealth of Australia, from abs.gov.au, licensed under CC BY 4.0.", with `x-changes`. The ABS logo and Coat of Arms are not used, and nothing suggests ABS endorses the tables.

`docs/licence-notices.md` gains each source's lines and the readings above.

## Canada

Statistics Canada's Forward Sortation Areas are not built. Its Open Licence allows commercial reuse, but its FSA table is marked as including "information copied with permission from Canada Post Corporation", and Statistics Canada's licence FAQ excludes third-party material and "postal products" from the licence without saying whether the census FSA table is one. Until that is settled the table stays out, and `docs/licence-notices.md` records why.

## Tests

Each Protocol has a `tests.yaml` run by `arc test` with no network: a pass case over cut-down copies of the source files, a refusal for each "fails the run" rule above that a fixture change can reach, and the pre-publish pass case. The fixture for `postcodes_gb` holds `BT`, `GY`, `JE` and `IM` rows, and its pass case asserts none is in the output; two refusals cover a `BT` row with England's country code and a Northern Ireland row with another prefix.

Each Protocol joins the `protocol-tests` matrix. Before the branch is called ready, each is also run once in full against the real sources with no credential set, which publishes only into `build/lake/`.

## Calls made without asking

- Plain tables, not code lists.
- Table names as proposed: `zcta_2020`, `acs_zcta`, `postcodes_gb`, `imd_england`, `poa_2021`, `seifa_poa_2021`. `acs_zcta` and `imd_england` carry no year, so a later release replaces the rows and `release` says which it is.
- Channel Islands and Isle of Man rows left out with Northern Ireland's.
- Terminated postcodes kept, flagged by `live`: old extracts carry them, and ONS supplies them in the same product under the same terms.
- ONSPD, not NSPL: it places each postcode in the areas its own position falls in.
- ACS: eleven tables' headline lines, with margins of error for single lines only.
- Postal Areas 2021, not 2026, since SEIFA 2021 is built on the 2021 areas.
- Canada held, as above.
