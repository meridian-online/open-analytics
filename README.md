# Meridian open datasets

Protocols, checks and the dataset request queue for the open reference datasets published at **[meridian.online/datasets](https://meridian.online/datasets)**. Full usage guides live in the **[dataset documentation](https://meridian.online/docs/datasets)**.

Every dataset is an immutable Parquet file on a public, zero-egress endpoint. Query them from DuckDB 2.0 or later with no account and no key:

```sql
INSTALL ducklake; INSTALL httpfs;
ATTACH 'ducklake:https://openlake.meridian.online/catalog/open.ducklake' AS meridian (READ_ONLY);
SELECT * FROM meridian.gleif.lei LIMIT 10;
```

Or read a single Parquet file directly, on any DuckDB:

```sql
SELECT * FROM read_parquet('https://openlake.meridian.online/census/naics_2022.parquet');
```

A dataset's address is `<namespace>/<name>`, which maps to SQL table `meridian.<namespace>.<name>` and file URL `https://openlake.meridian.online/<namespace>/<name>.parquet`. Meridian's own analyses of public data are in [`analyses/`](analyses/README.md), and local-only demo Protocols (which publish nothing) are in [`examples/`](examples/README.md).

## Ask a dataset what it is

Every published Parquet carries its [Data Package](https://datapackage.org/) descriptor inside its footer, so a URL is all you need to inspect its schema, constraints, declared joins, licence and sources. DuckDB reads the footer with a range read rather than downloading the file:

```sql
SELECT decode(value)
FROM parquet_kv_metadata('https://openlake.meridian.online/census/naics_2022.parquet')
WHERE decode(key) = 'datapackage.json';
```

Or fetch the descriptor from the command line:

```sh
arc object descriptor https://openlake.meridian.online/census/naics_2022.parquet
curl -O https://meridian.online/datasets/census/fips/datapackage.json
arc lake descriptor census.fips --catalog https://openlake.meridian.online/catalog/open.ducklake > datapackage.json
```

`arc lake descriptor` needs `arc` 0.4.0 or later and completes `bytes`, `hash` and `created` from the catalogue; `--all --out FILE` exports every table's descriptor. [`docs/publishing.md`](docs/publishing.md#where-a-descriptor-lives) and [`docs/descriptor-prose.md`](docs/descriptor-prose.md) cover descriptor storage, `created` semantics and prose keys.

## Datasets

| Dataset | Rows | License | Source | Readable copy |
|---|---|---|---|---|
| GLEIF — Legal Entity Identifiers | 3.5M | CC0-1.0 | [GLEIF](https://www.gleif.org/) | [lei.parquet](https://openlake.meridian.online/gleif/lei.parquet) |
| SEC EDGAR — Company Tickers | 10K | Public domain | [SEC](https://www.sec.gov/) | [company_tickers_exchange.parquet](https://openlake.meridian.online/sec/company_tickers_exchange.parquet) |
| SIC Codes — Companies by Industry (up to two weeks behind SEC) | 64K | Public domain | [SEC](https://www.sec.gov/search-filings/edgar-application-programming-interfaces) | [submissions.parquet](https://openlake.meridian.online/sec/submissions.parquet) |
| NAICS — Industry Classification (2022) | 2,125 | Public domain | [U.S. Census Bureau](https://www.census.gov/naics/) | [naics_2022.parquet](https://openlake.meridian.online/census/naics_2022.parquet) |
| NAICS 2017 to 2022 concordance | 1,150 | Public domain | [U.S. Census Bureau](https://www.census.gov/naics/) | [naics_2017_to_2022.parquet](https://openlake.meridian.online/census/naics_2017_to_2022.parquet) |
| NAICS 2022 index — business descriptions coded to industries | 20,373 | Public domain | [U.S. Census Bureau](https://www.census.gov/naics/) | [naics_2022_titles.parquet](https://openlake.meridian.online/census/naics_2022_titles.parquet) |
| EDGAR ↔ GLEIF — company-to-LEI crosswalk | 0.2M | CC0-1.0 | SEC + GLEIF | [edgar_lei.parquet](https://openlake.meridian.online/library/edgar_lei.parquet) |
| HTS — Harmonized Tariff Schedule of the United States | 42,050 | Public domain | [USITC](https://hts.usitc.gov/) | [hts.parquet](https://openlake.meridian.online/usitc/hts.parquet) |
| Schedule B — U.S. Export Classification Codes | 16,727 | Public domain | [U.S. Census Bureau](https://www.census.gov/foreign-trade/schedules/b/index.html) | [schedule_b.parquet](https://openlake.meridian.online/census/schedule_b.parquet) |
| Schedule B 2021 to 2022 obsolete-to-new table | 3,043 | Public domain | [U.S. Census Bureau](https://www.census.gov/foreign-trade/schedules/b/index.html) | [schedule_b_2021_to_2022.parquet](https://openlake.meridian.online/census/schedule_b_2021_to_2022.parquet) |
| FIPS — U.S. State and County Codes | 3,301 | Public domain | [U.S. Census Bureau](https://www.census.gov/library/reference/code-lists/ansi.html) | [fips.parquet](https://openlake.meridian.online/census/fips.parquet) |
| OurAirports — Airports with ICAO codes | 10,762 | Public domain | [OurAirports](https://ourairports.com/data/) | [ourairports.parquet](https://openlake.meridian.online/library/ourairports.parquet) |
| HCPCS Level II — Healthcare Common Procedure Coding System | 8,929 | Public domain | [CMS](https://www.cms.gov/medicare/coding-billing/healthcare-common-procedure-system) | [hcpcs.parquet](https://openlake.meridian.online/cms/hcpcs.parquet) |
| NDC Directory — National Drug Code | 342K | CC0-1.0 | [FDA](https://www.fda.gov/drugs/drug-approvals-and-databases/national-drug-code-directory) | [ndc.parquet](https://openlake.meridian.online/fda/ndc.parquet) |
| SOC 2018 — Standard Occupational Classification (U.S.) | 1,447 | Public domain | [BLS](https://www.bls.gov/soc/2018/home.htm) | [soc_2018.parquet](https://openlake.meridian.online/bls/soc_2018.parquet) |
| SOC 2018 job titles — direct match titles (U.S.) | 6,520 | Public domain | [BLS](https://www.bls.gov/soc/2018/home.htm) | [soc_2018_titles.parquet](https://openlake.meridian.online/bls/soc_2018_titles.parquet) |
| SOC 2010 to 2018 crosswalk (U.S.) | 900 | Public domain | [BLS](https://www.bls.gov/soc/2018/home.htm) | [soc_2010_to_2018.parquet](https://openlake.meridian.online/bls/soc_2010_to_2018.parquet) |
| SOC 2020 — Standard Occupational Classification (UK) | 551 | OGL v3.0 ("Source: Office for National Statistics licensed under the Open Government Licence v3.0.") | [ONS](https://www.ons.gov.uk/methodology/classificationsandstandards/standardoccupationalclassificationsoc/soc2020) | [soc_2020.parquet](https://openlake.meridian.online/ons/soc_2020.parquet) |
| SOC 2020 job titles — the ONS coding index (UK) | 32,439 | OGL v3.0 ("Source: Office for National Statistics licensed under the Open Government Licence v3.0.") | [ONS](https://www.ons.gov.uk/methodology/classificationsandstandards/standardoccupationalclassificationsoc/soc2020) | [soc_2020_titles.parquet](https://openlake.meridian.online/ons/soc_2020_titles.parquet) |
| SOC 2010 to SOC 2020 relationship (UK) | 714 | OGL v3.0 ("Source: Office for National Statistics licensed under the Open Government Licence v3.0.") | [ONS](https://www.ons.gov.uk/methodology/classificationsandstandards/standardoccupationalclassificationsoc/soc2020) | [soc_2010_to_2020.parquet](https://openlake.meridian.online/ons/soc_2010_to_2020.parquet) |
| Natural Earth — Countries at 1:110m, with their outlines | 177 | Public domain | [Natural Earth](https://www.naturalearthdata.com/) | [countries_110m.parquet](https://openlake.meridian.online/naturalearth/countries_110m.parquet) |
| Natural Earth — Countries at 1:50m, with their outlines | 242 | Public domain | [Natural Earth](https://www.naturalearthdata.com/) | [countries_50m.parquet](https://openlake.meridian.online/naturalearth/countries_50m.parquet) |
| Natural Earth — Countries at 1:10m, with their outlines | 258 | Public domain | [Natural Earth](https://www.naturalearthdata.com/) | [countries_10m.parquet](https://openlake.meridian.online/naturalearth/countries_10m.parquet) |
| Natural Earth — Land at 1:50m, one row per polygon | 1,420 | Public domain | [Natural Earth](https://www.naturalearthdata.com/) | [land_50m.parquet](https://openlake.meridian.online/naturalearth/land_50m.parquet) |
| Natural Earth — States and provinces at 1:10m, with their outlines | 4,596 | Public domain | [Natural Earth](https://www.naturalearthdata.com/) | [states_provinces_10m.parquet](https://openlake.meridian.online/naturalearth/states_provinces_10m.parquet) |
| Natural Earth — Country names and codes, folded to keys | 5,330 | Public domain | [Natural Earth](https://www.naturalearthdata.com/) | [country_names.parquet](https://openlake.meridian.online/naturalearth/country_names.parquet) |
| UN/LOCODE — trade and transport location codes | 116,335 | CC BY 4.0 ("UN/LOCODE, release 2025-1, © United Nations Economic Commission for Europe, from unlocode.unece.org, licensed under CC BY 4.0.") | [UNECE](https://unlocode.unece.org/publications) | [unlocode.parquet](https://openlake.meridian.online/unece/unlocode.parquet) |
| geoBoundaries — Administrative divisions at the second level (ADM2), simplified, with their outlines | 36,677 | Per country: CC BY 4.0, CC BY 3.0 IGO, public domain and others; each row names its licence and source | [geoBoundaries](https://www.geoboundaries.org/) | [adm2_simplified.parquet](https://openlake.meridian.online/geoboundaries/adm2_simplified.parquet) |
| geoBoundaries — Administrative divisions at the third level (ADM3), simplified, with their outlines | 45,831 | Per country, as for ADM2 | [geoBoundaries](https://www.geoboundaries.org/) | [adm3_simplified.parquet](https://openlake.meridian.online/geoboundaries/adm3_simplified.parquet) |
| ZIP Code Tabulation Areas (ZCTAs), 2020: areas and internal points | 33,791 | Public domain | [U.S. Census Bureau](https://www.census.gov/geographies/reference-files/time-series/geo/gazetteer-files.html) | [zcta_2020.parquet](https://openlake.meridian.online/census/zcta_2020.parquet) |
| American Community Survey by ZCTA, 2020 to 2024 | 33,772 | Public domain | [U.S. Census Bureau](https://www.census.gov/programs-surveys/acs/data/summary-file.html) | [acs_zcta.parquet](https://openlake.meridian.online/census/acs_zcta.parquet) |
| English Indices of Deprivation 2025, by LSOA | 33,755 | OGL v3.0 ("Source: Ministry of Housing, Communities and Local Government, English Indices of Deprivation 2025. Contains public sector information licensed under the Open Government Licence v3.0.") | [MHCLG](https://www.gov.uk/government/statistics/english-indices-of-deprivation-2025) | [imd_england.parquet](https://openlake.meridian.online/mhclg/imd_england.parquet) |
| Australian Postal Areas (POA), 2021: areas and states | 2,641 | CC BY 4.0 ("Based on Australian Bureau of Statistics data: Australian Statistical Geography Standard (ASGS) Edition 3, Postal Areas 2021, © Commonwealth of Australia, from abs.gov.au, licensed under CC BY 4.0.") | [ABS](https://www.abs.gov.au/statistics/standards/australian-statistical-geography-standard-asgs/edition-3-july-2021-june-2026/non-abs-structures/postal-areas) | [poa_2021.parquet](https://openlake.meridian.online/abs/poa_2021.parquet) |
| SEIFA 2021 by Australian Postal Area: socio-economic indexes | 2,641 | CC BY 4.0 ("Based on Australian Bureau of Statistics data: Socio-Economic Indexes for Areas (SEIFA), Australia, 2021, Postal Area indexes, © Commonwealth of Australia, from abs.gov.au, licensed under CC BY 4.0.") | [ABS](https://www.abs.gov.au/statistics/people/people-and-communities/socio-economic-indexes-areas-seifa-australia/2021) | [seifa_poa_2021.parquet](https://openlake.meridian.online/abs/seifa_poa_2021.parquet) |
| Postcodes of England, Scotland and Wales (ONS Postcode Directory) | 2,655,278 | OGL v3.0 ("Contains OS data © Crown copyright and database right 2026. Contains Royal Mail data © Royal Mail copyright and database right 2026. Source: Office for National Statistics licensed under the Open Government Licence v.3.0. Licensed under the Open Government Licence v3.0.") | [ONS](https://geoportal.statistics.gov.uk/datasets/c30935856807445cb57da840abf54b29/about) | [postcodes_gb.parquet](https://openlake.meridian.online/ons/postcodes_gb.parquet) |
| ZIP Code Tabulation Areas (ZCTAs), 2020: outlines | 33,791 | Public domain | [U.S. Census Bureau](https://www.census.gov/geographies/mapping-files/time-series/geo/cartographic-boundary.html) | [zcta_2020_outlines.parquet](https://openlake.meridian.online/census/zcta_2020_outlines.parquet) |
| Australian Postal Areas (POA), 2021: outlines and centroids | 2,641 | CC BY 4.0 ("Based on Australian Bureau of Statistics data: Australian Statistical Geography Standard (ASGS) Edition 3, Postal Areas 2021, © Commonwealth of Australia, from abs.gov.au, licensed under CC BY 4.0.") | [ABS](https://www.abs.gov.au/statistics/standards/australian-statistical-geography-standard-asgs/edition-3-july-2021-june-2026/access-and-downloads/digital-boundary-files) | [poa_2021_outlines.parquet](https://openlake.meridian.online/abs/poa_2021_outlines.parquet) |
| ICD-10-CM — U.S. Diagnosis Codes | 98,403 | Public domain ("Source: CDC, National Center for Health Statistics") | [CDC, National Center for Health Statistics](https://www.cdc.gov/nchs/icd/icd-10-cm/files.html) | [icd_10_cm.parquet](https://openlake.meridian.online/cdc/icd_10_cm.parquet) |
| Welsh Index of Multiple Deprivation 2025, by LSOA | 1,917 | OGL v3.0 ("Source: Welsh Government, Welsh Index of Multiple Deprivation 2025. Contains public sector information licensed under the Open Government Licence v3.0.") | [Welsh Government](https://www.gov.wales/welsh-index-multiple-deprivation-2025) | [wimd.parquet](https://openlake.meridian.online/welsh_government/wimd.parquet) |

Row counts are checked against the served objects by `arc lake check`. Column semantic types come from [FineType](https://github.com/meridian-online/finetype) (or explicit declarations in `nominations.finetype.json`), and cross-package joins are declared at the package root under `x-joins` with `fields`, `reference`, `package`, `cardinality` and `evidence`.

Further guides in this repository:

- [`docs/publishing.md`](docs/publishing.md): how Protocols publish, descriptor storage, `x-joins` and nominations, and the lake check.
- [`docs/code-lists.md`](docs/code-lists.md): the code-list, title-index and edition-crosswalk contracts.
- [`docs/postcode-reference-data.md`](docs/postcode-reference-data.md): how the ZCTA, British postcode, deprivation and Postal Area tables join, and what is left out.
- [`docs/licence-notices.md`](docs/licence-notices.md): how source licences and attribution notices travel with every copy.
- [`contracts/README.md`](contracts/README.md): the shared SQL checks Protocols run before publishing.

## Checks

Every publishing Protocol validates its staged Parquet, Frictionless descriptor, licence notices and cross-package label agreement (and, except `datasets/unlocode`, its row-count bound) before `publish` writes anything. On every pull request, [`.github/workflows/descriptors.yml`](.github/workflows/descriptors.yml) runs `arc protocol check` across all manifests (enforcing one writer per file), `arc protocol readme` on every README step list, `contracts/repo/` (`arc test` and `arc run --force`) for the registry, declared joins, example licences and lake fixture agreement, and `arc test` on fixtures for every Protocol and `contracts/` without reading the live lake. Weekly and on demand, [`.github/workflows/lake.yml`](.github/workflows/lake.yml) runs `arc lake check` against the served files and catalogue.

## Request a dataset

The catalogue grows by request. **[Open a dataset request](../../issues/new?template=dataset-request.yml)** with the public data you need, or **[report a data error](../../issues/new?template=data-error.yml)** for a correction published in place. See [CONTRIBUTING.md](CONTRIBUTING.md) for how to test a Protocol fix and what a source's licence must allow.

## License

Code and descriptors in this repository are MIT-licensed. The datasets themselves are not covered by this licence: each carries its own open licence, stated in its descriptor and on its dataset page ([`docs/licence-notices.md`](docs/licence-notices.md)).
