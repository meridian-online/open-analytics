# Meridian open datasets

Machine-readable descriptors, provenance and the request queue for the open
datasets published at **[meridian.online/datasets](https://meridian.online/datasets)**.

Every dataset is an immutable Parquet file on a public, zero-egress endpoint.
Query them from anywhere — no account, no key:

```sql
INSTALL ducklake; INSTALL httpfs;
ATTACH 'ducklake:https://openlake.meridian.online/catalog/open.ducklake' AS meridian (READ_ONLY);
SELECT * FROM meridian.gleif.lei LIMIT 10;
```

A dataset's address is `<namespace>/<name>`: `gleif/lei`, `sec/company_tickers_exchange`, `census/naics_2022`, `census/naics_2017_to_2022`, `census/naics_2022_titles`, `census/schedule_b`, `census/schedule_b_2021_to_2022`, `census/fips`, `usitc/hts`, `cms/hcpcs`, `fda/ndc`, `library/edgar_lei`, `library/ourairports`, `bls/soc_2018`, `bls/soc_2018_titles`, `bls/soc_2010_to_2018`, `ons/soc_2020`, `ons/soc_2020_titles`, `ons/soc_2010_to_2020`, `naturalearth/countries_110m`, `naturalearth/countries_50m`, `naturalearth/countries_10m`, `naturalearth/land_50m`, `naturalearth/states_provinces_10m`, `naturalearth/country_names`, `unece/unlocode`, `geoboundaries/adm2_simplified`, `geoboundaries/adm3_simplified`, `census/zcta_2020`, `census/acs_zcta`, `mhclg/imd_england`, `abs/poa_2021`, `abs/seifa_poa_2021`, `ons/postcodes_gb`, `census/zcta_2020_outlines`, `abs/poa_2021_outlines`, `cdc/icd_10_cm`, `sec/submissions` and `welsh_government/wimd`, which are the SQL names `meridian.gleif.lei` and so on and the file URLs `https://openlake.meridian.online/<namespace>/<name>.parquet`. The old flat files stay readable but are frozen at the move and no longer refreshed, so read current data from the new URLs. The old SQL names (`source.gleif`, `source.edgar`, `source.naics`, `crosswalk.edgar_gleif`) keep working as views for a window after the move, then retire along with the old flat files.

Attaching the catalogue needs DuckDB 2.0 or later. Every dataset is published into the lake by its own Protocol's last step; [`docs/publishing.md`](docs/publishing.md) says how a Protocol publishes, the path a change takes from a branch to the lake, and how the lake was cut over to it on 2026-11-14.

Or read a single file directly, on any DuckDB:

```sql
SELECT * FROM read_parquet('https://openlake.meridian.online/census/naics_2022.parquet');
```

Meridian's own analyses of public data, each a Protocol with its charts and report, are in [`analyses/`](analyses/README.md).

## Ask a dataset what it is

Every dataset at its current address carries its own description; the frozen flat files from before the move do not. Each Protocol's last step stamps the descriptor into the Parquet it just built, and every table in the lake was published through that step; on 2026-12-24 each of the 39 readable copies carried its descriptor. The weekly [lake check](.github/workflows/lake.yml) fails when a published copy carries no description or one that differs from the lake's. What nothing here covers is a Protocol run end to end, because no workflow runs `arc run`.

A stamped dataset carries its description **inside the file**, in the Parquet
footer, so a URL is the only thing you need to know about it — no second file, no
registry, and no knowledge that this repository exists:

```sql
SELECT decode(value)
FROM parquet_kv_metadata('https://openlake.meridian.online/census/naics_2022.parquet')
WHERE decode(key) = 'datapackage.json';
```

That returns the whole [Data Package](https://datapackage.org/) descriptor — the
Table Schema with every field's type and constraints, the primary key, any
foreign keys with their resolution evidence, the licence and the sources. It is a
**range read of the footer**, not a download: DuckDB fetches the last few
kilobytes and stops.

From its next publish, the descriptor of each dataset with a page on meridian.online also carries the prose that page shows: its title, description, topic keywords, the notes on how to read it (`x-meridian-notes`) and how each join was established. [`docs/descriptor-prose.md`](docs/descriptor-prose.md) says which key holds each.

The same descriptor, without the SQL:

```sh
arc object descriptor https://openlake.meridian.online/census/naics_2022.parquet
```

The embedded copy omits the resource's `bytes` and `hash` and the package's `created`, and only those. A file cannot state its own size or its own digest, because writing the value changes the value, and a file that stated its own write time would be a different file every time. `arc lake descriptor` completes the descriptor the lake stores from the lake itself: `created` from the catalogue snapshot that published the file, `hash` from the log of the Run that uploaded it, and `bytes` from the served file's length. A publish that writes a new file gets a new `created`, including one that changes only the descriptor. Everything else is identical, and the [lake check](.github/workflows/lake.yml) holds the stored copy and the embedded copy to each other.

This repository commits no descriptor for a published dataset: the lake stores each one. To get a dataset's full `datapackage.json`, with `bytes`, `hash` and `created`, in one command:

```sh
curl -O https://meridian.online/datasets/census/fips/datapackage.json    # from the website, built from the lake
arc lake descriptor census.fips --catalog https://openlake.meridian.online/catalog/open.ducklake > datapackage.json    # from the lake
```

`arc lake descriptor` needs arc 0.4.0 or later, and no credential or checkout; `--all --out FILE` writes every table's descriptor to one file. In SQL, with the catalogue attached as above, the stored copy is `SELECT descriptor FROM meridian.meta.descriptors WHERE table_name = 'census.fips'`. [`docs/publishing.md`](docs/publishing.md#where-a-descriptor-lives) says where each copy lives.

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
| NDC Directory — National Drug Code | 340K | CC0-1.0 | [FDA](https://www.fda.gov/drugs/drug-approvals-and-databases/national-drug-code-directory) | [ndc.parquet](https://openlake.meridian.online/fda/ndc.parquet) |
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

The **Rows** figures are counted from the published objects themselves on every
run of the checks below, not maintained by hand.

FIPS, HCPCS Level II, HTS, ICD-10-CM, NAICS 2022, the NDC directory, OurAirports, Schedule B, SOC 2018, SOC 2020 and UN/LOCODE are code lists: every level of their hierarchy is a row with its parent, and all of them lead with the same ten core columns, which the shared checks under `contracts/code_list/` hold them to. [`docs/code-lists.md`](docs/code-lists.md) is the guide for building the next one: the contract, how a code-list Protocol is laid out, how its release is recorded, and the decisions behind each list.

The ZCTA, British postcode, deprivation and Postal Area tables are postcode reference data: plain tables to join a postcode column to. [`docs/postcode-reference-data.md`](docs/postcode-reference-data.md) says how they join, what is left out (Northern Ireland's postcodes, Scotland's deprivation index and Canada's forward sortation areas among them) and why.

Each dataset carries a [Data Package](https://datapackage.org/) descriptor,
stored in the lake (see above), with the canonical download URL, byte
size, SHA-256 hash, and a Table Schema. Column types and constraints come from
[finetype](https://github.com/meridian-online/finetype): `x-finetype-label` carries
each column's semantic type, and a column finetype inferred from the published data
carries `x-finetype-confidence` beside it.

A column whose type is declared rather than inferred carries
`"x-finetype-nominated": true`. Its label is the one named in that dataset's
`datasets/<name>/nominations.finetype.json`, which also says why the column was
declared; finetype takes the label as given, does not check it against the data and
does not let inference overturn it, and publishes the label's own constraints unless
the dataset's curated sidecar states narrower or wider ones for a stated reason. **A
nominated field carries no `x-finetype-confidence`**: nothing was inferred, so there
is no confidence to report, and a confidence beside a declared type would be a number
nobody measured.

Crosswalk datasets additionally declare their relationships as Frictionless
`foreignKeys` in the schema, each annotated with the resolution evidence:
`x-status` (confirmed / candidate / ambiguous, or per-row), `x-confidence`
(0–1, or a pointer to a per-row column), `x-evidence` (the match method,
blocking rules and precision), and `x-package` (the URL of the foreign
dataset's descriptor, since a Frictionless `reference.resource` resolves only
within a package). See `datasets/edgar_gleif`'s
[`descriptor.overrides.json`](datasets/edgar_gleif/descriptor.overrides.json), which declares its joins to EDGAR and GLEIF as `x-joins` instead and says why.

## Checks

A published dataset is checked in two places, and no pull request reads the lake.

**Before each publish, in the Protocol's own Run.** `datapackage_describe@1` holds the descriptor to the staged Parquet: fields, types, constraints, primary key and foreign keys. It refuses an overrides entry it did not apply. `parquet_export@1` writes the descriptor into the footer, less `bytes`, `hash` and `created`, and measures `bytes` and `hash` off the written file. `frictionless_validate@1` asks the Frictionless reference implementation whether the descriptor loads. Shared `check:` steps under [`contracts/`](contracts/README.md) hold the code-list, title-index and crosswalk contracts, the licence rules, label agreement between datasets and the row count against the last run's. `ducklake_write@1` refuses to drop a constraint a person curated. A refusal stops the Run before anything is written.

**After a publish, in the lake check.** [`.github/workflows/lake.yml`](.github/workflows/lake.yml) runs `arc lake check` weekly and on demand, never on a push. It downloads every readable copy and holds each to the bytes its publish recorded, to the descriptor the lake stores, and to the DuckDB that wrote it. It runs each Protocol's own checks again on the tables served, declared joins included, and counts the rows of every object the catalogue above links. When the lake contradicts itself the run fails and opens an issue labelled `lake-drift`. Where `main` disagrees with the lake, such as a row count a republish moved, or has merged what is not yet published, it reports in a weekly issue labelled `lake-report` and fails nothing. [`docs/publishing.md`](docs/publishing.md#the-lake-check) says how each finding is sorted.

**A row count is checked at the precision it is written to.** Written in full, `2,125` must match every digit. Written with a `K`, `M` or `B` suffix it must equal the count rounded half-up to the decimal places it carries: against 3,377,398 rows, `3.38M`, `3.4M` and `3M` all pass, and `3.36M` does not. `arc lake row-counts --write` corrects each figure in the form it was written in.

**A descriptor must carry its licence, and what the licence asks.** It names a licence identifier (`licenses[].name`; a source that asserts none is recorded as `notspecified`), and one with a NonCommercial clause must have a sentence in its `description` that pairs a word about commercial use with a word of restriction. Naming the licence does not count. The rule compares the identifier against nothing upstream: a mirror's tag can be wrong where the licensor's text is right. A licence that asks a copy to carry a notice is held to carrying it, by `datasets/licence-notices.json`; [`docs/licence-notices.md`](docs/licence-notices.md) is the guide. The descriptors in `examples/` publish nothing, so `contracts/repo/` holds them to the first two rules through `arc run` on every pull request.

**Two datasets that describe one thing differently must say why.** The label-agreement checks group fields by their shared `x-finetype-label`, and by field name across packages, and report every `type`, `format` or `constraints` declaration that differs. `datasets/label-agreement.json` closes a legitimate difference with a stated reason, pinned to the exact values it excuses, so moving one of them makes the entry stale and fails the check. Its `corrections` list records a difference that is a defect: which side is wrong, what it must become and the act that lands it. A correction closes nothing, because a published declaration changes only by a republish. `datasets/frictionless-rejections.json` records known Frictionless refusals the same way, and is empty.

**Each README's step list is its manifest's.** `arc protocol readme` regenerates the step list in each `datasets/*/README.md`, `analyses/*/README.md` and documented `examples/*/README.md` from the parsed `arcform.yaml` beside it and compares it byte for byte. A `command:` step is named with a fingerprint of its command line, so changing the command changes the README in the same commit. `arc protocol check` loads every manifest through `arc`'s loader and enforces one writer per written file at load time.

```sh
arc lake check --catalog https://openlake.meridian.online/catalog/open.ducklake --protocols datasets --readme README.md    # the lake check; needs uv, and takes several minutes
arc lake row-counts --catalog https://openlake.meridian.online/catalog/open.ducklake --readme README.md --write             # rewrite the Rows column from the counted rows
arc object verify --catalog https://openlake.meridian.online/catalog/open.ducklake URL    # a served object's bytes against its publish
arc object trace --catalog https://openlake.meridian.online/catalog/open.ducklake URL     # the Run that made a served object
arc test                                                                                  # in a Protocol's folder, contracts/ or contracts/repo/: checks on fixtures
arc protocol check --floor datasets=26 --floor examples=11 --floor analyses=1 datasets/hts/outline datasets/naics/code_list contracts contracts/repo
arc protocol readme --min 30 datasets analyses examples/medmcqa examples/supergpqa        # every README's step list against its manifest
arc protocol readme --write datasets analyses examples/medmcqa examples/supergpqa         # regenerate each README's step block
```

[`.github/workflows/descriptors.yml`](.github/workflows/descriptors.yml) runs `arc protocol check`, `arc protocol readme`, `contracts/repo/` (`arc test` and `arc run --force`), `arc test` for every Protocol and the shared contracts, and the remaining scripts' self-tests on each pull request.

## Request a dataset

The catalog grows by request. **[Open a dataset request](../../issues/new?template=dataset-request.yml)**
— tell us what public data you keep reaching for and we'll tell you honestly
whether and when we can ship it.

Found a data error? **[Report it](../../issues/new?template=data-error.yml)** —
corrections are published in place.

[CONTRIBUTING.md](CONTRIBUTING.md) says how to send a fix, and what a source's licence has to allow.

## License

Code and descriptors in this repository are MIT-licensed. The datasets
themselves are **not** covered by this repository's license — each carries its
own open license, stated in its descriptor and on its dataset page. The
licenses vary (public domain, CC0, and some that ask for a notice to travel
with every copy); [`docs/licence-notices.md`](docs/licence-notices.md) says how
a descriptor carries that notice.
