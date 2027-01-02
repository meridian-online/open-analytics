# Postcode reference data: what is hosted, what is left out, and why

Nine open-lake tables let you join a postcode column to its location, boundary outline, and socioeconomic indicators across the United States, Great Britain, and Australia. Every table comes from a national statistical agency, because national postal operators do not publish open postcode files. Each Protocol's README covers its own build steps and load guards; this page documents the joins, exclusions, and design decisions across the set.

## Query the tables in DuckDB

Attach the open lake in DuckDB 2.0 or later to join postcodes to deprivation scores or demographics with no account and no API key:

```sql
INSTALL ducklake;
INSTALL httpfs;
ATTACH 'ducklake:https://openlake.meridian.online/catalog/open.ducklake' AS meridian (READ_ONLY);

-- Great Britain postcode joined to England Index of Multiple Deprivation
SELECT p.postcode, p.lsoa21_code, i.imd_rank, i.imd_decile
FROM meridian.ons.postcodes_gb AS p
JOIN meridian.mhclg.imd_england AS i
  ON p.lsoa21_code = i.lsoa_code
WHERE p.postcode = 'SW1A 1AA';

-- US ZCTA joined to 2020 to 2024 ACS demographics
SELECT z.zcta, z.latitude, z.longitude, a.population, a.median_household_income
FROM meridian.census.zcta_2020 AS z
JOIN meridian.census.acs_zcta AS a
  ON z.zcta = a.zcta
WHERE z.zcta = '10001';
```

## Hosted tables

| Address | Rows | Key | Source | Licence | Protocol |
|---|---|---|---|---|---|
| `census/zcta_2020` | 33,791 | `zcta` | Census Bureau 2026 Gazetteer, ZCTA file | `other-pd` | [`datasets/zcta`](../datasets/zcta/README.md) |
| `census/acs_zcta` | 33,772 | `zcta` | ACS 5-year 2020 to 2024, table-based summary file | `other-pd` | [`datasets/zcta`](../datasets/zcta/README.md) |
| `ons/postcodes_gb` | 2,655,278 | `postcode` | ONS Postcode Directory, November 2026 | `OGL-UK-3.0` | [`datasets/postcodes_gb`](../datasets/postcodes_gb/README.md) |
| `mhclg/imd_england` | 33,755 | `lsoa_code` | English Indices of Deprivation 2025, File 7 | `OGL-UK-3.0` | [`datasets/imd_england`](../datasets/imd_england/README.md) |
| `welsh_government/wimd` | 1,917 | `lsoa_code` | Welsh Index of Multiple Deprivation 2025, two StatsWales datasets | `OGL-UK-3.0` | [`datasets/wimd`](../datasets/wimd/README.md) |
| `abs/poa_2021` | 2,641 | `poa_code` | ABS ASGS Edition 3, Postal Areas allocation file | `CC-BY-4.0` | [`datasets/poa`](../datasets/poa/README.md) |
| `abs/seifa_poa_2021` | 2,641 | `poa_code` | ABS SEIFA 2021, Postal Area indexes | `CC-BY-4.0` | [`datasets/poa`](../datasets/poa/README.md) |
| `census/zcta_2020_outlines` | 33,791 | `zcta` | Census Bureau 2020 cartographic boundary file, 1:500,000 | `other-pd` | [`datasets/zcta_2020_outlines`](../datasets/zcta_2020_outlines/README.md) |
| `abs/poa_2021_outlines` | 2,641 | `poa_code` | ABS ASGS Edition 3, Postal Areas boundary file | `CC-BY-4.0` | [`datasets/poa_2021_outlines`](../datasets/poa_2021_outlines/README.md) |

Every licence was read at its issuer before the table was designed (Welsh Government on 2026-12-23, all others on 2026-12-22). [`licence-notices.md`](licence-notices.md) records the exact notice lines for each source.

## How the tables join

- **`census/acs_zcta.zcta` -> `census/zcta_2020.zcta`:** declared under `schema.foreignKeys` (with `x-package`) and verified inside the Run.
- **`abs/seifa_poa_2021.poa_code` -> `abs/poa_2021.poa_code`:** declared under `x-joins`; both tables hold the exact same 2,641 codes, and the Run fails if they differ.
- **`census/zcta_2020_outlines.zcta` -> `census/zcta_2020.zcta` and `abs/poa_2021_outlines.poa_code` -> `abs/poa_2021.poa_code`:** one-to-one joins documented in descriptor prose. Because the outlines live in separate Protocols, no single Run enforces them; codes were compared against their sources on 2026-12-22, and both editions are fixed.
- **`ons/postcodes_gb.lsoa21_code` -> `mhclg/imd_england.lsoa_code`:** joins England's rows. Documented in prose rather than as a foreign key because Scotland's and Wales's postcodes have no match in England's index.
- **`ons/postcodes_gb.lsoa21_code` -> `welsh_government/wimd.lsoa_code`:** joins Wales's rows. Both hold the exact same 1,917 Welsh LSOA codes (verified 2026-12-23). Documented in prose because England's and Scotland's postcodes have no match.

## What is left out

- **Northern Ireland's postcodes:** ONS's open grant excludes "Northern Ireland data (postcodes starting with BT)" as whole rows (63,350 rows in the November 2026 file). The load fails if `BT` rows and Northern Ireland country-code rows ever diverge, asserts that the built table holds none, and a separate check verifies the staged Parquet before anything is described or stamped. Raw source rows stay in a temporary table so excluded rows are never written to the build database, and test fixtures use invented districts ONS does not assign.
- **The Channel Islands and the Isle of Man:** ONS's open grant does not cover the 13,176 `GY`, `JE`, and `IM` rows, and they carry no coordinates. They are held to the same load and staged-file guards as Northern Ireland.
- **Output Area Classification columns:** omitted from `ons/postcodes_gb` because a third party produces them and their licence has not been cleared.
- **Canada's forward sortation areas:** not hosted. Statistics Canada's Open Licence permits commercial reuse, but table 98-10-0019-01 states "This data includes information copied with permission from Canada Post Corporation", and Statistics Canada's licence FAQ excludes third-party material and "postal products" without clarifying that table's status.
- **Postal operators' data:** USPS ZIP Codes, Royal Mail's PAF, Australia Post's postcodes, and Canada Post's postal codes are not used. "ZIP Code" is a USPS trademark; the US tables are named for ZCTAs and state explicitly that a ZCTA is not a ZIP Code.
- **Outlines for British postcodes:** `ons/postcodes_gb` provides point coordinates only, with no polygons.
- **Scotland's deprivation index:** the Scottish Index of Multiple Deprivation (SIMD) is under OGL v3.0, but its current 2020v2 edition ranks 6,976 Data Zones from the 2011 Census (`S01006506` to `S01013481`), whereas `ons/postcodes_gb.lsoa21_code` holds the 7,392 Data Zones from the 2022 Census (`S01013482` to `S01020873`), with zero overlap. The Scottish Government has [scheduled the 2022 Data Zone edition for 28 January 2027](https://blogs.gov.scot/statistics/2026/11/26/update-on-the-scottish-index-of-multiple-deprivation/). Hosting waits for that edition rather than carrying deprecated `lsoa11cd` codes in `ons/postcodes_gb`.

## Decisions

- **Plain tables rather than code lists:** a postcode has no description text, so the ten-column code-list contract does not fit. Each table declares one primary key and a single-value `release` column, exported in key order.
- **Separate tables per UK nation for deprivation:** England's and Wales's areas, indicators, and methods differ, and the Welsh Government states that the indices are not directly comparable.
- **WIMD columns:** `welsh_government/wimd` carries the five overall groupings plus each domain's rank and decile. The load verifies every published decile, quintile, quartile, and deprivation group against the Welsh Government's rank bands, so redundant domain groupings and intermediate scores (which the Welsh Government describes as a build stage rather than an output) are left out.
- **Edition-free vs edition-pinned table names:** `acs_zcta`, `imd_england`, and `wimd` omit the year because newer releases replace rows in place with `release` naming the vintage. `zcta_2020`, `poa_2021`, and `seifa_poa_2021` keep the geography edition in the name because a new census geography creates a new table.
- **Terminated GB postcodes are kept:** flagged by `live`, because historical extracts carry them and ONS includes them under the same open terms.
- **ONS Postcode Directory over the National Statistics Postcode Lookup:** the Directory assigns each postcode to the areas containing its actual grid coordinate.
- **Explicit ONS vintage columns:** the load selects columns by exact vintage name (`lad26cd`, `lsoa21cd`) and fails when a column disappears, forcing a deliberate update when ONS rotates a vintage.
- **ACS figures from eleven bulk tables:** eight single-line estimates (population, median age, households, median household income, per capita income, housing units, median home value, and median gross rent) include Census's 90% margin of error; five (poverty universe, three tenure counts, and population aged 25+) omit margins; two derived sums (`below_poverty` and `bachelors_or_higher`) carry none because the margin of a sum is not the sum of margins. Census's six sentinel values become `NULL`. Reading bulk files avoids Census Data API terms.
- **ABS Postal Areas 2021 rather than 2026:** SEIFA 2021 is built on 2021 boundaries. `abs/poa_2021`'s descriptor notes that ABS has since published 2026 Postal Areas.
- **Cross-border Postal Area state assignment:** each Postal Area takes the state holding the largest share of its Mesh Blocks, breaking ties by summed area. Across all 15 border-crossing areas, this assigns the state the postcode belongs to; assigning by land area alone would misassign four areas (2611, 2618, 4377, and 4383) to New South Wales.
- **Enums and lengths in the GB postcode drift contract:** compiling regex patterns per row did not finish over 2.6 million rows, so `schema.finetype.json` checks enums and string lengths while `load` and `describe` enforce exact patterns against the overrides.
- **Standard coordinate bounds:** every table uses the label's `-90` to `90` and `-180` to `180` bounds in its descriptor so label agreement stays uniform; `ons/postcodes_gb` enforces Great Britain's tighter bounding box inside `load`.
- **Separate tables for outlines:** `census/zcta_2020` is about 1 MB while `census/zcta_2020_outlines` is 38 MB. Separating them keeps point lookups fast and avoids republishing fixed boundaries when a new Gazetteer arrives.
- **GeoJSON text geometry:** as in Natural Earth and geoBoundaries, outlines are stored as GeoJSON text so readers need no spatial extension to render them. Shapes are kept in the publisher's datum without simplification or repair.
- **Census 1:500,000 cartographic boundaries:** used instead of full TIGER/Line files for map display; the descriptor repeats Census's guidance not to use generalised outlines for area measurement or geocoding. For 48 ZCTAs, Census's internal point falls just outside the generalised outline.
- **Full-detail ABS outlines:** ABS publishes no generalised Postal Areas file, so `abs/poa_2021_outlines` ships at full detail (51 MB Parquet; 5.5 million characters for the longest polygon).
- **Computed Postal Area centroids:** ABS publishes no centroids, so the Protocol computes them in Australia's equal-area projection (EPSG:3577) rather than averaging degrees (which shifts centroids by up to 2.5 km). For 92 concave areas where the centroid falls outside the polygon, the table stores an interior point and sets `point_is_centroid` to `false`.
