# Meridian open datasets

Open reference datasets, code lists, geographic tables and entity crosswalks served as Parquet files at stable URLs on a public, zero-egress endpoint, with no account or API key required (refreshed in place at `<namespace>/<name>.parquet`, with versioned snapshots in the DuckLake catalogue). Browse the catalogue at [meridian.online/datasets](https://meridian.online/datasets) and read usage guides in the [dataset documentation](https://meridian.online/docs/datasets). This repository holds the [arcform](https://github.com/meridian-online/arcform) Protocols that build each dataset, the schema contracts that check them, and the dataset request queue. Code and descriptors are [MIT-licensed](LICENSE); each dataset carries its own open licence.

## Quick start

Attach the DuckLake catalogue in DuckDB 2.0 or later to query all 39 tables under `meridian.<namespace>.<name>`:

```sql
INSTALL ducklake;
INSTALL httpfs;
ATTACH 'ducklake:https://openlake.meridian.online/catalog/open.ducklake' AS meridian (READ_ONLY);
SELECT * FROM meridian.gleif.lei LIMIT 10;
```

Or read a single Parquet file directly on any version of DuckDB:

```sql
SELECT code, description
FROM read_parquet('https://openlake.meridian.online/census/naics_2022.parquet')
LIMIT 10;
```

Every dataset uses a `<namespace>/<name>` address listed below, which maps to SQL table `meridian.<namespace>.<name>` and file URL `https://openlake.meridian.online/<namespace>/<name>.parquet`. Meridian's own analyses of public data live in [`analyses/`](analyses/README.md), and local-only demo Protocols (which publish nothing) live in [`examples/`](examples/README.md).

## Datasets

All 39 published datasets are listed below. Row counts are checked against the served Parquet files by `arc lake check`.

| Dataset | Address | Rows | Licence | Source | Readable copy |
|---|---|---|---|---|---|
| GLEIF: Legal Entity Identifiers | `gleif/lei` | 3.5M | CC0-1.0 | [GLEIF](https://www.gleif.org/) | [lei.parquet](https://openlake.meridian.online/gleif/lei.parquet) |
| SEC EDGAR: Company Tickers | `sec/company_tickers_exchange` | 10K | Public domain | [SEC](https://www.sec.gov/) | [company_tickers_exchange.parquet](https://openlake.meridian.online/sec/company_tickers_exchange.parquet) |
| SIC Codes: Companies by Industry (up to two weeks behind SEC) | `sec/submissions` | 64K | Public domain | [SEC](https://www.sec.gov/search-filings/edgar-application-programming-interfaces) | [submissions.parquet](https://openlake.meridian.online/sec/submissions.parquet) |
| NAICS 2022: Industry Classification | `census/naics_2022` | 2,125 | Public domain | [U.S. Census Bureau](https://www.census.gov/naics/) | [naics_2022.parquet](https://openlake.meridian.online/census/naics_2022.parquet) |
| NAICS 2017 to 2022 concordance | `census/naics_2017_to_2022` | 1,150 | Public domain | [U.S. Census Bureau](https://www.census.gov/naics/) | [naics_2017_to_2022.parquet](https://openlake.meridian.online/census/naics_2017_to_2022.parquet) |
| NAICS 2022 index: business descriptions coded to industries | `census/naics_2022_titles` | 20,373 | Public domain | [U.S. Census Bureau](https://www.census.gov/naics/) | [naics_2022_titles.parquet](https://openlake.meridian.online/census/naics_2022_titles.parquet) |
| EDGAR to GLEIF: company-to-LEI crosswalk | `library/edgar_lei` | 0.2M | CC0-1.0 | SEC + GLEIF | [edgar_lei.parquet](https://openlake.meridian.online/library/edgar_lei.parquet) |
| HTS: Harmonized Tariff Schedule of the United States | `usitc/hts` | 42,050 | Public domain | [USITC](https://hts.usitc.gov/) | [hts.parquet](https://openlake.meridian.online/usitc/hts.parquet) |
| Schedule B: U.S. Export Classification Codes | `census/schedule_b` | 16,727 | Public domain | [U.S. Census Bureau](https://www.census.gov/foreign-trade/schedules/b/index.html) | [schedule_b.parquet](https://openlake.meridian.online/census/schedule_b.parquet) |
| Schedule B 2021 to 2022 obsolete-to-new table | `census/schedule_b_2021_to_2022` | 3,043 | Public domain | [U.S. Census Bureau](https://www.census.gov/foreign-trade/schedules/b/index.html) | [schedule_b_2021_to_2022.parquet](https://openlake.meridian.online/census/schedule_b_2021_to_2022.parquet) |
| FIPS: U.S. State and County Codes | `census/fips` | 3,301 | Public domain | [U.S. Census Bureau](https://www.census.gov/library/reference/code-lists/ansi.html) | [fips.parquet](https://openlake.meridian.online/census/fips.parquet) |
| OurAirports: Airports with ICAO codes | `library/ourairports` | 10,809 | Public domain | [OurAirports](https://ourairports.com/data/) | [ourairports.parquet](https://openlake.meridian.online/library/ourairports.parquet) |
| HCPCS Level II: Healthcare Common Procedure Coding System | `cms/hcpcs` | 8,929 | Public domain | [CMS](https://www.cms.gov/medicare/coding-billing/healthcare-common-procedure-system) | [hcpcs.parquet](https://openlake.meridian.online/cms/hcpcs.parquet) |
| NDC Directory: National Drug Code | `fda/ndc` | 342K | CC0-1.0 | [FDA](https://www.fda.gov/drugs/drug-approvals-and-databases/national-drug-code-directory) | [ndc.parquet](https://openlake.meridian.online/fda/ndc.parquet) |
| SOC 2018: Standard Occupational Classification (U.S.) | `bls/soc_2018` | 1,447 | Public domain | [BLS](https://www.bls.gov/soc/2018/home.htm) | [soc_2018.parquet](https://openlake.meridian.online/bls/soc_2018.parquet) |
| SOC 2018 job titles: direct match titles (U.S.) | `bls/soc_2018_titles` | 6,520 | Public domain | [BLS](https://www.bls.gov/soc/2018/home.htm) | [soc_2018_titles.parquet](https://openlake.meridian.online/bls/soc_2018_titles.parquet) |
| SOC 2010 to 2018 crosswalk (U.S.) | `bls/soc_2010_to_2018` | 900 | Public domain | [BLS](https://www.bls.gov/soc/2018/home.htm) | [soc_2010_to_2018.parquet](https://openlake.meridian.online/bls/soc_2010_to_2018.parquet) |
| SOC 2020: Standard Occupational Classification (UK) | `ons/soc_2020` | 551 | OGL v3.0 ("Source: Office for National Statistics licensed under the Open Government Licence v3.0.") | [ONS](https://www.ons.gov.uk/methodology/classificationsandstandards/standardoccupationalclassificationsoc/soc2020) | [soc_2020.parquet](https://openlake.meridian.online/ons/soc_2020.parquet) |
| SOC 2020 job titles: the ONS coding index (UK) | `ons/soc_2020_titles` | 32,439 | OGL v3.0 ("Source: Office for National Statistics licensed under the Open Government Licence v3.0.") | [ONS](https://www.ons.gov.uk/methodology/classificationsandstandards/standardoccupationalclassificationsoc/soc2020) | [soc_2020_titles.parquet](https://openlake.meridian.online/ons/soc_2020_titles.parquet) |
| SOC 2010 to SOC 2020 relationship (UK) | `ons/soc_2010_to_2020` | 714 | OGL v3.0 ("Source: Office for National Statistics licensed under the Open Government Licence v3.0.") | [ONS](https://www.ons.gov.uk/methodology/classificationsandstandards/standardoccupationalclassificationsoc/soc2020) | [soc_2010_to_2020.parquet](https://openlake.meridian.online/ons/soc_2010_to_2020.parquet) |
| Natural Earth: Countries at 1:110m, with outlines | `naturalearth/countries_110m` | 177 | Public domain | [Natural Earth](https://www.naturalearthdata.com/) | [countries_110m.parquet](https://openlake.meridian.online/naturalearth/countries_110m.parquet) |
| Natural Earth: Countries at 1:50m, with outlines | `naturalearth/countries_50m` | 242 | Public domain | [Natural Earth](https://www.naturalearthdata.com/) | [countries_50m.parquet](https://openlake.meridian.online/naturalearth/countries_50m.parquet) |
| Natural Earth: Countries at 1:10m, with outlines | `naturalearth/countries_10m` | 258 | Public domain | [Natural Earth](https://www.naturalearthdata.com/) | [countries_10m.parquet](https://openlake.meridian.online/naturalearth/countries_10m.parquet) |
| Natural Earth: Land at 1:50m, one row per polygon | `naturalearth/land_50m` | 1,420 | Public domain | [Natural Earth](https://www.naturalearthdata.com/) | [land_50m.parquet](https://openlake.meridian.online/naturalearth/land_50m.parquet) |
| Natural Earth: States and provinces at 1:10m, with outlines | `naturalearth/states_provinces_10m` | 4,596 | Public domain | [Natural Earth](https://www.naturalearthdata.com/) | [states_provinces_10m.parquet](https://openlake.meridian.online/naturalearth/states_provinces_10m.parquet) |
| Natural Earth: Country names and codes, folded to keys | `naturalearth/country_names` | 5,330 | Public domain | [Natural Earth](https://www.naturalearthdata.com/) | [country_names.parquet](https://openlake.meridian.online/naturalearth/country_names.parquet) |
| UN/LOCODE: trade and transport location codes | `unece/unlocode` | 116,335 | CC BY 4.0 ("UN/LOCODE, release 2025-1, © United Nations Economic Commission for Europe, from unlocode.unece.org, licensed under CC BY 4.0.") | [UNECE](https://unlocode.unece.org/publications) | [unlocode.parquet](https://openlake.meridian.online/unece/unlocode.parquet) |
| geoBoundaries: Administrative divisions at level 2 (ADM2), simplified, with outlines | `geoboundaries/adm2_simplified` | 36,677 | Per country: CC BY 4.0, CC BY 3.0 IGO, public domain and others; each row names its licence and source | [geoBoundaries](https://www.geoboundaries.org/) | [adm2_simplified.parquet](https://openlake.meridian.online/geoboundaries/adm2_simplified.parquet) |
| geoBoundaries: Administrative divisions at level 3 (ADM3), simplified, with outlines | `geoboundaries/adm3_simplified` | 45,831 | Per country, as for ADM2 | [geoBoundaries](https://www.geoboundaries.org/) | [adm3_simplified.parquet](https://openlake.meridian.online/geoboundaries/adm3_simplified.parquet) |
| ZIP Code Tabulation Areas (ZCTAs), 2020: areas and internal points | `census/zcta_2020` | 33,791 | Public domain | [U.S. Census Bureau](https://www.census.gov/geographies/reference-files/time-series/geo/gazetteer-files.html) | [zcta_2020.parquet](https://openlake.meridian.online/census/zcta_2020.parquet) |
| American Community Survey by ZCTA, 2020 to 2024 | `census/acs_zcta` | 33,772 | Public domain | [U.S. Census Bureau](https://www.census.gov/programs-surveys/acs/data/summary-file.html) | [acs_zcta.parquet](https://openlake.meridian.online/census/acs_zcta.parquet) |
| English Indices of Deprivation 2025, by LSOA | `mhclg/imd_england` | 33,755 | OGL v3.0 ("Source: Ministry of Housing, Communities and Local Government, English Indices of Deprivation 2025. Contains public sector information licensed under the Open Government Licence v3.0.") | [MHCLG](https://www.gov.uk/government/statistics/english-indices-of-deprivation-2025) | [imd_england.parquet](https://openlake.meridian.online/mhclg/imd_england.parquet) |
| Australian Postal Areas (POA), 2021: areas and states | `abs/poa_2021` | 2,641 | CC BY 4.0 ("Based on Australian Bureau of Statistics data: Australian Statistical Geography Standard (ASGS) Edition 3, Postal Areas 2021, © Commonwealth of Australia, from abs.gov.au, licensed under CC BY 4.0.") | [ABS](https://www.abs.gov.au/statistics/standards/australian-statistical-geography-standard-asgs/edition-3-july-2021-june-2026/non-abs-structures/postal-areas) | [poa_2021.parquet](https://openlake.meridian.online/abs/poa_2021.parquet) |
| SEIFA 2021 by Australian Postal Area: socio-economic indexes | `abs/seifa_poa_2021` | 2,641 | CC BY 4.0 ("Based on Australian Bureau of Statistics data: Socio-Economic Indexes for Areas (SEIFA), Australia, 2021, Postal Area indexes, © Commonwealth of Australia, from abs.gov.au, licensed under CC BY 4.0.") | [ABS](https://www.abs.gov.au/statistics/people/people-and-communities/socio-economic-indexes-areas-seifa-australia/2021) | [seifa_poa_2021.parquet](https://openlake.meridian.online/abs/seifa_poa_2021.parquet) |
| Postcodes of England, Scotland and Wales (ONS Postcode Directory) | `ons/postcodes_gb` | 2,655,278 | OGL v3.0 ("Contains OS data © Crown copyright and database right 2026. Contains Royal Mail data © Royal Mail copyright and database right 2026. Source: Office for National Statistics licensed under the Open Government Licence v.3.0. Licensed under the Open Government Licence v3.0.") | [ONS](https://geoportal.statistics.gov.uk/datasets/c30935856807445cb57da840abf54b29/about) | [postcodes_gb.parquet](https://openlake.meridian.online/ons/postcodes_gb.parquet) |
| ZIP Code Tabulation Areas (ZCTAs), 2020: outlines | `census/zcta_2020_outlines` | 33,791 | Public domain | [U.S. Census Bureau](https://www.census.gov/geographies/mapping-files/time-series/geo/cartographic-boundary.html) | [zcta_2020_outlines.parquet](https://openlake.meridian.online/census/zcta_2020_outlines.parquet) |
| Australian Postal Areas (POA), 2021: outlines and centroids | `abs/poa_2021_outlines` | 2,641 | CC BY 4.0 ("Based on Australian Bureau of Statistics data: Australian Statistical Geography Standard (ASGS) Edition 3, Postal Areas 2021, © Commonwealth of Australia, from abs.gov.au, licensed under CC BY 4.0.") | [ABS](https://www.abs.gov.au/statistics/standards/australian-statistical-geography-standard-asgs/edition-3-july-2021-june-2026/access-and-downloads/digital-boundary-files) | [poa_2021_outlines.parquet](https://openlake.meridian.online/abs/poa_2021_outlines.parquet) |
| ICD-10-CM: U.S. Diagnosis Codes | `cdc/icd_10_cm` | 98,403 | Public domain ("Source: CDC, National Center for Health Statistics") | [CDC, National Center for Health Statistics](https://www.cdc.gov/nchs/icd/icd-10-cm/files.html) | [icd_10_cm.parquet](https://openlake.meridian.online/cdc/icd_10_cm.parquet) |
| Welsh Index of Multiple Deprivation 2025, by LSOA | `welsh_government/wimd` | 1,917 | OGL v3.0 ("Source: Welsh Government, Welsh Index of Multiple Deprivation 2025. Contains public sector information licensed under the Open Government Licence v3.0.") | [Welsh Government](https://www.gov.wales/welsh-index-multiple-deprivation-2025) | [wimd.parquet](https://openlake.meridian.online/welsh_government/wimd.parquet) |

Column semantic types come from [FineType](https://github.com/meridian-online/finetype) (or explicit declarations in `nominations.finetype.json`). Structured cross-package relationships take three forms: general table joins sit at the package root under `x-joins` (`fields`, `reference`, `package`, `cardinality` and `evidence`), title indexes and edition crosswalks whose target edition is hosted name their target code list under `x-meridian-title-index.codeList` or `x-meridian-crosswalk.toCodeList` (`census/schedule_b_2021_to_2022` omits `toCodeList` because no hosted table keeps the 2022 schedule; see [`docs/code-lists.md`](docs/code-lists.md)), and `census/acs_zcta.zcta` to `census/zcta_2020.zcta` is the sole join declared under `schema.foreignKeys` with `x-package`. Other cross-table joins (such as `ons/postcodes_gb` to the English and Welsh deprivation indices, and outline tables to their base tables) are described in the descriptor's prose.

Further guides in this repository:

- [`docs/publishing.md`](docs/publishing.md): how Protocols publish, descriptor storage, `x-joins` and nominations, legacy cutover views, and the lake check.
- [`docs/code-lists.md`](docs/code-lists.md): the code-list, title-index and edition-crosswalk contracts.
- [`docs/postcode-reference-data.md`](docs/postcode-reference-data.md): how the ZCTA, British postcode, deprivation (`lsoa_code` via `ons/postcodes_gb.lsoa21_code`) and Australian Postal Area tables join, and what is left out.
- [`docs/licence-notices.md`](docs/licence-notices.md): how source licences and attribution notices travel with every copy.
- [`contracts/README.md`](contracts/README.md): the shared SQL checks Protocols run before publishing.

## Inspect a dataset's descriptor

Every published Parquet file carries its [Data Package](https://datapackage.org/) descriptor inside its footer, so a URL is all you need to inspect its schema, constraints, declared joins, licence and sources. DuckDB reads the footer with an HTTP range read rather than downloading the file:

```sql
SELECT decode(value)
FROM parquet_kv_metadata('https://openlake.meridian.online/census/naics_2022.parquet')
WHERE decode(key) = 'datapackage.json';
```

Or fetch the descriptor from the command line:

```sh
# Read the footer descriptor directly from a Parquet URL
arc object descriptor https://openlake.meridian.online/census/naics_2022.parquet

# Download the complete descriptor from meridian.online
curl -O https://meridian.online/datasets/census/fips/datapackage.json

# Read the complete descriptor from the open lake (requires arc 0.4.0 or later)
arc lake descriptor census.fips --catalog https://openlake.meridian.online/catalog/open.ducklake > datapackage.json
```

Both the Parquet footer and `meta.descriptors` in the catalogue omit `bytes`, `hash` and `created`. `arc lake descriptor` (and `lake_descriptor@1`) completes those three fields on read from the publishing catalogue snapshot, Run log and served file length; pass `--all --out <file>` to export every table's descriptor. [`docs/publishing.md`](docs/publishing.md#where-a-descriptor-lives) and [`docs/descriptor-prose.md`](docs/descriptor-prose.md) cover descriptor storage, `created` semantics and prose keys.

## Checks

Every publishing Protocol validates its staged Parquet, Frictionless descriptor, licence notices and cross-package label agreement (and, except `datasets/unlocode`, its row-count bound) before `publish` writes anything. On every pull request, [`.github/workflows/descriptors.yml`](.github/workflows/descriptors.yml) runs `arc protocol check` across all manifests (enforcing one writer per file), `arc protocol readme` on every README step list, `contracts/repo/` (`arc test` and `arc run --force`) for the registry, declared joins, example licences, lake fixture agreement and shipped SQL `lambda_syntax` guard, and `arc test` on fixtures for every Protocol and `contracts/` without reading the live lake. Weekly and on demand, [`.github/workflows/lake.yml`](.github/workflows/lake.yml) runs `arc lake check` against the served files and catalogue.

## Request a dataset

The catalogue grows by request. [Open a dataset request](../../issues/new?template=dataset-request.yml) with the public data you need, or [report a data error](../../issues/new?template=data-error.yml) for a correction published in place. See [CONTRIBUTING.md](CONTRIBUTING.md) for how to test a Protocol fix and what a source's licence must allow.

## Licence

Code and descriptors in this repository are MIT-licensed ([LICENSE](LICENSE)). The datasets themselves are not covered by this licence: each carries its own open licence, stated in its descriptor and on its dataset page ([`docs/licence-notices.md`](docs/licence-notices.md)).
