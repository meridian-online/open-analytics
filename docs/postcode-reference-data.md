# Postcode reference data: what is hosted, what is left out and why

Nine tables an analyst can join a postcode column to: where the postcode is, its outline, and what kind of area it is. They come from national statistical agencies, which publish postcode geography openly because the postal operators' own files are not open. Each Protocol's README says how its table is built and what its load refuses; this page records the choices that span them.

| Address | Rows | Key | Source | Licence | Protocol |
|---|---|---|---|---|---|
| `census/zcta_2020` | 33,791 | `zcta` | Census Bureau 2026 Gazetteer, ZCTA file | `other-pd` | `datasets/zcta` |
| `census/acs_zcta` | 33,772 | `zcta` | ACS 5-year 2020 to 2024, table-based summary file | `other-pd` | `datasets/zcta` |
| `ons/postcodes_gb` | 2,655,278 | `postcode` | ONS Postcode Directory, November 2026 | `OGL-UK-3.0` | `datasets/postcodes_gb` |
| `mhclg/imd_england` | 33,755 | `lsoa_code` | English Indices of Deprivation 2025, File 7 | `OGL-UK-3.0` | `datasets/imd_england` |
| `welsh_government/wimd` | 1,917 | `lsoa_code` | Welsh Index of Multiple Deprivation 2025, two StatsWales datasets | `OGL-UK-3.0` | `datasets/wimd` |
| `abs/poa_2021` | 2,641 | `poa_code` | ABS ASGS Edition 3, Postal Areas allocation file | `CC-BY-4.0` | `datasets/poa` |
| `abs/seifa_poa_2021` | 2,641 | `poa_code` | ABS SEIFA 2021, Postal Area indexes | `CC-BY-4.0` | `datasets/poa` |
| `census/zcta_2020_outlines` | 33,791 | `zcta` | Census Bureau 2020 cartographic boundary file, 1:500,000 | `other-pd` | `datasets/zcta_2020_outlines` |
| `abs/poa_2021_outlines` | 2,641 | `poa_code` | ABS ASGS Edition 3, Postal Areas boundary file | `CC-BY-4.0` | `datasets/poa_2021_outlines` |

Every licence was read at its issuer before a table was designed: the Welsh Government's on 2026-12-23, the others on 2026-12-22. [`licence-notices.md`](licence-notices.md) holds each source's notice lines.

## How the tables join

- `census/acs_zcta.zcta` joins `census/zcta_2020.zcta`, declared as a foreign key and checked in the run.
- `abs/seifa_poa_2021.poa_code` joins `abs/poa_2021.poa_code`. The two hold the same 2,641 codes and the run fails if they differ.
- `census/zcta_2020_outlines.zcta` joins `census/zcta_2020.zcta`, and `abs/poa_2021_outlines.poa_code` joins `abs/poa_2021.poa_code`, each one to one. The outlines are built by Protocols of their own, so no run checks this: the codes were compared at the sources on 2026-12-22, and both editions are fixed.
- `ons/postcodes_gb.lsoa21_code` joins `mhclg/imd_england.lsoa_code` for England's rows. The descriptor says so in prose and declares no foreign key, since Scotland's and Wales's rows have no match there.
- `ons/postcodes_gb.lsoa21_code` joins `welsh_government/wimd.lsoa_code` for Wales's rows. The two hold the same 1,917 codes, compared on 2026-12-23. The descriptor says so in prose and declares no foreign key, since England's and Scotland's rows have no match there.

## What is left out

- **Northern Ireland's postcodes.** ONS's licence page excludes "Northern Ireland data (postcodes starting with BT)" from its open grant, as whole rows: 63,350 in the November 2026 file. The load refuses a file where the `BT` rows and the rows under Northern Ireland's country code are not the same set, since one filter alone would then miss rows. It asserts the built table holds none, and a separate check asserts it again on the exported Parquet before anything is stamped or published. Source rows sit in a temporary table, so an excluded row is never written to the build database. The test fixture's excluded rows are invented, in districts ONS does not use, so the repository carries none either.
- **The Channel Islands and the Isle of Man.** Nothing ONS states covers the 13,176 `GY`, `JE` and `IM` rows, and they carry no position. They are held to the same guards as Northern Ireland's.
- **The Output Area Classification columns** of the Postcode Directory, which a third party produces and whose licence was not read.
- **Canada's forward sortation areas.** Not built. Statistics Canada's Open Licence allows commercial reuse, but its table of population and dwelling counts by forward sortation area (98-10-0019-01) is marked "This data includes information copied with permission from Canada Post Corporation", and Statistics Canada's licence FAQ excludes third-party material and "postal products" from the licence without saying whether that table is one. It stays out until Statistics Canada says it may be redistributed and with which notices.
- **Postal operators' data**: USPS ZIP Codes, Royal Mail's PAF, Australia Post's postcodes and Canada Post's postal codes. "ZIP Code" is a USPS trademark; the US tables are named for ZCTAs and say a ZCTA is not a ZIP Code.
- **Outlines for British postcodes.** `ons/postcodes_gb` gives each postcode a position and no polygon.
- **Scotland's deprivation index.** The Scottish Index of Multiple Deprivation (SIMD) is under the Open Government Licence, but its current edition, 2020v2, cannot be joined to `ons/postcodes_gb`. It ranks the 6,976 Data Zones drawn from the 2011 Census (`S01006506` to `S01013481`), and `lsoa21_code` holds the 7,392 Data Zones drawn from the 2022 Census (`S01013482` to `S01020873`): no code is in both. The Scottish Government's next edition is to use the 2022 Data Zones, and it has [moved the publication to 28 January 2027](https://blogs.gov.scot/statistics/2026/11/26/update-on-the-scottish-index-of-multiple-deprivation/). That edition is the one to host. The Directory's file also carries each postcode's 2011 Data Zone (`lsoa11cd`), which `ons/postcodes_gb` leaves out; adding it would join 2020v2, for an index about to be replaced.

## Decisions

- **Plain tables, not code lists.** A postcode has no description text, so the ten-column code-list contract does not fit. Each table has one primary key and a `release` column with one value, and is exported in key order.
- **Each nation's deprivation index is a table of its own**, under its issuer. England's and Wales's areas, indicators and methods differ, and the Welsh Government says the indices cannot be compared directly, so neither table's ranks are put beside the other's.
- **`wimd` carries the index's five groupings and each domain's rank and decile.** The load holds every published decile, quintile, quartile and deprivation group to the Welsh Government's rank bands, so a domain's other groupings follow from its rank and are left out. The scores are left out too: the Welsh Government calls them a stage in building the index and not a product, and says they hold no more information than the ranks.
- **`acs_zcta`, `imd_england` and `wimd` carry no year in their names.** A later release replaces the rows and `release` says which it is. `zcta_2020`, `poa_2021` and `seifa_poa_2021` are named for the edition of the areas, which a later edition does not replace.
- **Terminated postcodes are kept**, flagged by `live`. Old extracts carry them, and ONS supplies them in the same product under the same terms.
- **The ONS Postcode Directory, not the National Statistics Postcode Lookup.** The Directory places each postcode in the areas its own position falls in.
- **ONS's vintage column names are read by name.** The load names each source column (`lad26cd`, `lsoa21cd`) and fails on a missing one, so a release that moves a vintage is refused until a person maps it.
- **ACS figures are the first lines of eleven tables.** Eight single-line figures (population, median age, households, median household income, per capita income, housing units, median home value and median gross rent) carry Census's margin of error; five (the poverty universe, the three tenure counts and the population aged 25 and over) are given without theirs, which Census publishes in the source tables; the two sums (`below_poverty`, `bachelors_or_higher`) are Meridian's sums of Census's lines and carry none, since the margin of a sum is not the sum of the margins. Census's six sentinel values become NULL. The bulk files are used, not the Census data API, so the API's terms do not apply.
- **Postal Areas 2021, not 2026.** SEIFA 2021 is built on the 2021 areas. The ABS has since published Postal Areas 2026, and `poa_2021`'s descriptor says so.
- **A Postal Area's `state` is the one holding most of its Mesh Blocks**, with summed area as the tie-break. Of the 15 areas that cross a border, every one then takes the state its postcode belongs to. By area, four (2611, 2618, 4377 and 4383) would be assigned to New South Wales, where they have fewer Mesh Blocks over more land.
- **The postcode table's drift contract holds enums and lengths, not patterns.** The validator recompiles a pattern for every value, which did not finish on 2.6 million rows. Shapes are held by the load and by `describe` against the overrides.
- **Coordinate bounds are the label's own**, -90 to 90 and -180 to 180, on every table. Great Britain's narrower range is held in the postcode load, so tables under one label declare one range.
- **Outlines are tables of their own.** `zcta_2020` is a file of about a megabyte and its outlines are 38 MB; a reader after an area's size or position should not meet them, and the outlines need no republish when a new Gazetteer arrives.
- **Outlines are GeoJSON text**, as in `naturalearth` and `geoboundaries`, so a reader needs no spatial extension to draw one. They are the publisher's shapes, not simplified, repaired or moved to another datum.
- **Census's 1:500,000 file, not its detailed TIGER/Line one.** Census generalised it for maps. It says not to use it for area, for geocoding or for precise relationships between areas, and the descriptor repeats that. For 48 ZCTAs, Census's own internal point falls just outside the generalised outline.
- **ABS's outlines are at full detail**, since ABS publishes no generalised Postal Areas: 51 MB as Parquet, and 5.5 million characters for the longest.
- **A Postal Area's centroid is computed here**, since ABS publishes none, in the equal-area projection ABS measures areas in (EPSG:3577). Averaging degrees instead moves it by up to 2.5 km. For 92 areas the centroid falls outside the outline; they take a point inside it, and `point_is_centroid` is false.
