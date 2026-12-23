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

Every dataset at its current address carries its own description; the frozen flat files from before the move do not. Each Protocol's last step stamps the descriptor into the Parquet it just built, and all eighteen current objects were published through that step; on 2026-11-18 the query below returned the descriptor for each. `check_descriptors.py` prints how many of the published resources carry their own description on every run, and the stamp's own behaviour is covered on every pull request. What nothing here covers is a Protocol run end to end, because no workflow runs `arc run`.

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
python scripts/stamp_descriptor.py read https://openlake.meridian.online/census/naics_2022.parquet
```

The embedded copy omits the resource's `bytes` and `hash` and the package's `created`, and only those. A file cannot state its own size or its own digest, because writing the value changes the value, and a file that stated its own write time would be a different file every time. [`scripts/emit_descriptor.py`](scripts/emit_descriptor.py) completes the descriptor the lake stores from the lake itself: `created` from the catalogue snapshot that published the file, `hash` from the log of the Run that uploaded it, and `bytes` from the served file's length. A publish that writes a new file gets a new `created`, including one that changes only the descriptor. Everything else is identical, and the [lake check](.github/workflows/lake.yml) holds the stored copy and the embedded copy to each other.

This repository commits no descriptor for a published dataset: the lake stores each one. To get a dataset's full `datapackage.json`, with `bytes`, `hash` and `created`, in one command:

```sh
curl -O https://meridian.online/datasets/census/fips/datapackage.json    # from the website, built from the lake
python scripts/emit_descriptor.py census.fips > datapackage.json        # from a checkout, reading the lake
```

The emitter needs `duckdb` and `pyyaml`, and no credential; `--all --bundle FILE` writes every table's descriptor to one file. In SQL, with the catalogue attached as above, the stored copy is `SELECT descriptor FROM meridian.meta.descriptors WHERE table_name = 'census.fips'`. [`docs/publishing.md`](docs/publishing.md#where-a-descriptor-lives) says where each copy lives.

## Datasets

| Dataset | Rows | License | Source | Readable copy |
|---|---|---|---|---|
| GLEIF — Legal Entity Identifiers | 3.5M | CC0-1.0 | [GLEIF](https://www.gleif.org/) | [lei.parquet](https://openlake.meridian.online/gleif/lei.parquet) |
| SEC EDGAR — Company Tickers | 10K | Public domain | [SEC](https://www.sec.gov/) | [company_tickers_exchange.parquet](https://openlake.meridian.online/sec/company_tickers_exchange.parquet) |
| Companies that file with the SEC, with their SIC codes (up to two weeks behind SEC) | 64K | Public domain | [SEC](https://www.sec.gov/search-filings/edgar-application-programming-interfaces) | [submissions.parquet](https://openlake.meridian.online/sec/submissions.parquet) |
| NAICS — Industry Classification (2022) | 2,125 | Public domain | [U.S. Census Bureau](https://www.census.gov/naics/) | [naics_2022.parquet](https://openlake.meridian.online/census/naics_2022.parquet) |
| NAICS 2017 to 2022 concordance | 1,150 | Public domain | [U.S. Census Bureau](https://www.census.gov/naics/) | [naics_2017_to_2022.parquet](https://openlake.meridian.online/census/naics_2017_to_2022.parquet) |
| NAICS 2022 index — business descriptions coded to industries | 20,373 | Public domain | [U.S. Census Bureau](https://www.census.gov/naics/) | [naics_2022_titles.parquet](https://openlake.meridian.online/census/naics_2022_titles.parquet) |
| EDGAR ↔ GLEIF — company-to-LEI crosswalk | 0.2M | CC0-1.0 | SEC + GLEIF | [edgar_lei.parquet](https://openlake.meridian.online/library/edgar_lei.parquet) |
| HTS — Harmonized Tariff Schedule of the United States | 42,036 | Public domain | [USITC](https://hts.usitc.gov/) | [hts.parquet](https://openlake.meridian.online/usitc/hts.parquet) |
| Schedule B — U.S. Export Classification Codes | 16,727 | Public domain | [U.S. Census Bureau](https://www.census.gov/foreign-trade/schedules/b/index.html) | [schedule_b.parquet](https://openlake.meridian.online/census/schedule_b.parquet) |
| Schedule B 2021 to 2022 obsolete-to-new table | 3,043 | Public domain | [U.S. Census Bureau](https://www.census.gov/foreign-trade/schedules/b/index.html) | [schedule_b_2021_to_2022.parquet](https://openlake.meridian.online/census/schedule_b_2021_to_2022.parquet) |
| FIPS — U.S. State and County Codes | 3,301 | Public domain | [U.S. Census Bureau](https://www.census.gov/library/reference/code-lists/ansi.html) | [fips.parquet](https://openlake.meridian.online/census/fips.parquet) |
| OurAirports — Airports with ICAO codes | 10,734 | Public domain | [OurAirports](https://ourairports.com/data/) | [ourairports.parquet](https://openlake.meridian.online/library/ourairports.parquet) |
| HCPCS Level II — Healthcare Common Procedure Coding System | 8,770 | Public domain | [CMS](https://www.cms.gov/medicare/coding-billing/healthcare-common-procedure-system) | [hcpcs.parquet](https://openlake.meridian.online/cms/hcpcs.parquet) |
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

HTS, Schedule B, HCPCS Level II, the NDC directory and ICD-10-CM are code lists: every level of their hierarchy is a row with its parent, and all five lead with the same ten core columns, which `scripts/check_code_list.py` holds them to. [`docs/code-lists.md`](docs/code-lists.md) is the guide for building the next one: the contract, how a code-list Protocol is laid out, how its release is recorded, and the decisions behind each list.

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

`scripts/check_descriptors.py` reads every descriptor back
against the file at its `resources[].path`, **and reads the description the file
itself carries back against both**, and exits non-zero on any disagreement — a declared field the Parquet does not have, a Parquet column the
descriptor does not declare, a Frictionless `type` the physical type cannot be
read as, a value outside `constraints.pattern` / `minLength` / `maxLength` /
`enum` / `required`, or outside `minimum` / `maximum` on a number, a `primaryKey` naming a column that is not there or holding a
NULL or a repeated value, a wrong `bytes`, a `foreignKey` whose two ends are
declared with incompatible types, or a row count in the catalogue above that
disagrees with the object that row links to. Foreign keys resolve across every package in
this repository, so the cross-package references described above are checked
rather than skipped. A constraint keyword the script does not evaluate is an
error, not a pass. Before each publish, `datapackage_describe@1` holds each descriptor to its staged Parquet (fields, types, constraints and keys) before `parquet_export@1` stamps the footer and measures `bytes` and `hash`, `frictionless_validate@1` validates the finished descriptor through the Frictionless reference implementation, and shared `check:` steps under `contracts/licence/` and `contracts/label_agreement/` enforce the licence rules and cross-package label agreement. The weekly lake check (`scripts/check_descriptors.py`) independently audits every descriptor emitted from the lake against its served object's bytes, hash, and Parquet footer copy.

The self-described half is checked by the same rules: a footer descriptor that
disagrees with the stored copy, declares a field the file does not have,
declares a type its column contradicts, declares a primary key its rows do not
honour, or states the file's own `bytes`, is a disagreement. A difference in prose
alone (a `description`, `title` or `$comment`) is reported as pending and does not
fail: the footer only changes when the object is republished, and a corrected
sentence in an override is not a false claim about the bytes. An object at a
dataset's current address that carries no description is a refusal too: CI runs
the check with `--require-self-description`, because every dataset at its current
address is published through the stamp step.

The same run reads the catalogue table above back against the bytes. Each row's
**Rows** figure is held to `count(*)` over the Parquet that row's descriptor
names — counted from the object, never from a field of the descriptor, so a
descriptor that is itself wrong about its data cannot make the catalogue agree
with it. DuckDB answers that count out of the Parquet's row-group metadata, so it
is a range read of the footer rather than a download.

**A figure is checked at the precision it is written to.** Written in full —
`2,125` — it must match every digit. Written with a `K`, `M` or `B` suffix it is a
rounded form, and must equal the count rounded half-up to the number of decimal
places the figure itself carries: against 3,377,398 rows, `3.38M`, `3.4M` and `3M`
all pass, and `3.36M` does not. Rounding is a presentation choice the rule keeps;
being merely the right order of magnitude is not one. A figure the rule cannot
read counts as a disagreement rather than a skip, so does a published dataset the
table leaves out, and a README with no `Rows` column — or no README at all — exits
2 rather than passing quietly. A row is divided on the pipes that delimit cells and
not on the ones a cell escapes, and a row whose cells do not line up with its header
is refused rather than measured: reading such a row takes its figure out of a
neighbouring cell, which agrees with a number no reader of the rendered table is
shown. `--write-catalogue` corrects each figure from the
measured count, in the form that cell was already written in.

The same run holds the licence of every descriptor in `datasets/` **and in `examples/`**
to one rule, and prints which of the two it read. A descriptor must carry a licence
identifier (`licenses[].name`; a source that asserts none is recorded as `notspecified`),
and one whose identifier carries a NonCommercial clause must have a sentence in its
`description` that pairs a word about commercial use with a word of restriction — naming
the licence does not count. `examples/` descriptors are held to this rule alone, since
their Parquet is built on the machine that runs the Protocol and published nowhere. The
rule asserts internal consistency and compares the identifier against nothing upstream:
a mirror's metadata is not the licensor, and a mirror's tag can be wrong where the
licensor's text is right. It does not read the other direction — a description that
states a restriction its identifier lacks — because a vocabulary check cannot tell
"restricted" from "not restricted".

Rule 10 holds a licence that asks a copy to carry a notice to carrying it. `datasets/licence-notices.json` says, per licence identifier, what that licence asks; a descriptor's `licenses[]` entry then carries the attribution line as `x-attribution`, what Meridian changed as `x-changes` and the licence's text as `x-licence-text`, as its licence requires, and the package `description` repeats the attribution line. It reads every descriptor in `datasets/`, unpublished ones included, so a descriptor stops before it publishes; a licence identifier the table does not list is refused, so a new licence cannot publish unread. For an unpublished descriptor, which rule 9 does not read, it also reports a missing `licenses` and a non-object or nameless entry. The table's `clause` strings are the reading of each licence, not quotations. [`docs/licence-notices.md`](docs/licence-notices.md) is the guide: what each licence asks, where the notice travels and the lines each source carries.

`scripts/publish_dataset.py` reads in the other direction, from a served object back to what describes and made it, and publishes nothing. Each Protocol publishes by its own last step, arc's `ducklake_write@1`, inside the Run (see [`docs/publishing.md`](docs/publishing.md)); the pipeline outside this repository that once uploaded each dataset through this script has stopped, and the subcommands it called (`publish`, `provenance` and `restamp`) were retired with it. Two remain, each a reader's check by a code path apart from the one that wrote the object. `verify` reads `<datasets-dir>/<slug>/datapackage.json`, re-reads in full every object those descriptors name, and refuses when a descriptor and its endpoint disagree on either `bytes` or `hash`. No descriptor is committed under `datasets/`, so point `--datasets-dir` at `DIR/datasets` in a tree `emit_descriptor.py --all --tree DIR` lays out from the lake. It does not read the per-table `<slug>/<table>.datapackage.json` files a multi-table Protocol emits; `lake_check.py --check verify` runs the same measurement over every stored descriptor, those included, by importing it.

`trace URL` names the Run that made a served object. It needs the object's URL and `duckdb` (with the `ducklake` and `httpfs` extensions), with no checkout and no credentials. It attaches `catalog/open.ducklake` at the object's origin (or `--catalog`), finds the snapshot whose commit info (`copies`) or publish report uploaded bytes matching the served SHA-256, fetches the Run record that snapshot names (`run_log` or `run_record`), and prints the run id, the Protocol's `manifest_sha256`, the engine versions and the start and finish times. `trace` exits 0 only when a file the Run produced has the served bytes' sha256 as its `content_hash`. Exit 1 names which link is missing: no catalogue snapshot matches the bytes, which is how an object replaced by hand after its last publish shows up; the snapshot names no record; the record cannot be fetched or read; or the record's hash for the artefact differs from the bytes served.

Each Protocol's stamp step writes the third direction — from the descriptor into
the object. It is arc's `parquet_export@1` run a second time over the built table,
with `descriptor:` set: DuckDB writes the finished descriptor into the footer in the
same `COPY` that writes the rows, less the resource's `bytes` and `hash` and the
package's `created`, so the same rows give the same file on every run.
`descriptor_out` is the finished descriptor beside it, with `bytes` and `hash`
measured off the written file. The `order_by` clause that makes each export
reproducible decides the data bytes, and the footer's `created_by` names the DuckDB
arc links, the one engine that wrote both the staged and the published file.

`scripts/stamp_descriptor.py read` is the consumer's half, and the checks import its
footer reader. Its `stamp` command, which rewrote only the footer of a file another
engine had written, is no longer run by any Protocol.

`scripts/check_protocol_readme.py` reads a fourth direction — from the manifest
into the README beside it. Each `datasets/*/README.md` and `analyses/*/README.md`, and each `examples/*/README.md`
that exists, carries its step list in a generated block, and the check regenerates that block from the parsed
`arcform.yaml` and compares it byte for byte. The sentence about shell steps is
generated too, so it cannot be true when written and false a commit later: adding
a `command:` step rewrites it into one that names the step, and editing a `command:`
step's command line changes the fingerprint printed in its row — the line is never
printed — so the README is regenerated in the same commit. The manifest is parsed
as YAML rather than scanned — `grep -c 'command:' datasets/edgar_gleif/arcform.yaml`
returns 4 for a file with no `command:` step in it. Its `examined N of M` line counts
every `arcform.yaml` in the repository, and lists the ones it held to no README and why,
so a run that covers a subset cannot read as full coverage.

`scripts/check_label_agreement.py` reads the only direction the four above cannot:
between the packages. Each of them judges one package against its own bytes, and
all four can pass while the published descriptors contradict one another — the
`jurisdiction` pattern that failed 371,995 of 3,377,394 rows disagreed with a sibling
package, not with its own data. This groups fields by their shared
`x-finetype-label`, and separately by field name across packages, and reports every
`type`, `format` or `constraints` declaration that differs, naming each value. It
reports rather than blocks: two packages may legitimately differ where their
populations differ, and no check can know which. `datasets/label-agreement.json` is
where a difference that is legitimate is closed by a stated reason — pinned to the
exact values it excuses, so moving one of them makes the entry stale and the check
exits 1 rather than going on excusing a difference nobody has looked at since.

That file holds a second, opposite list. A difference that is a defect rather than a
legitimate one cannot honestly be closed by a reason, and a descriptor is stamped into
the Parquet footer of the object it describes and declares that object's sha256 — so
correcting a published declaration is a republish and not an edit, and no branch can
carry the fix. `corrections` is where that verdict is recorded: which side is wrong,
what the value must become, and the act that lands it. It closes nothing. The
difference goes on being reported and counted and `--strict` goes on failing on it;
what changes is that the answer is held to the packages. Each entry pins a declaration
by a pointer addressed by the `name` its element carries rather than by index, so it
reddens when the declaration moves *and* when the fix arrives, and it can only be
deleted by the thing being true. Pointers reach declarations the comparison never sees
— a field's `description`, a join's `cardinality` — because a copy-pasted caveat
corrected in one descriptor and not its sibling is invisible to a check that
deliberately never compares prose.

`scripts/check_frictionless.py` reads the one direction none of the others do: it asks
the reference implementation whether these packages load at all. Data Package v2's
Table Schema field object is a fifteen-branch `oneOf`, one branch per type, each giving
`constraints` its own properties set, so a keyword beside the wrong `type` is a
whole-package refusal rather than surplus a reader skips — which is why the reference-implementation
job exists and is strict with an empty rejections list. All eight descriptors shipped here are now
accepted by `frictionless==5.19.0`, validating the engine correction. It attributes
each refusal to the field that drew it by re-offering that field on its own, because
`frictionless` names no field in its note and raises the same sentence for every `date`
column; a note the fields do not account for is reported against the package rather
than dropped. `datasets/frictionless-rejections.json` works the same way as
`corrections` above and closes nothing for the same reason: the refusals carried today
are the describing engine's, and the act that lands their fix is a regeneration and a
republish. An entry pins the exact notes and the pointer, and it reddens when the
refusal changes, when the declaration moves and when the fix lands — and a refusal with
no entry reddens too.

`scripts/check_constraint_ratchet.py` reads a package against its own predecessor in git.
A constraint a person decided lives in `descriptor.overrides.json`, and a regeneration
keeps it only while that overlay is applied; if it is not, the descriptor carries
finetype's own constraint instead, looser than the one it replaced and still true of
the bytes, so `check_descriptors.py` has nothing to object to. The ratchet refuses a
constraint the sidecar held at `--base` (default `origin/main`) that the descriptor no
longer carries unless the sidecar was moved to the new value in the same change, and it
lists every field that changed — columns added or removed, each `constraints` key,
`x-finetype-confidence` — whether or not it refuses. It reads the predecessor from git
rather than from the published object's footer because a restamp moves the footer. Before each publish, `datapackage_describe@1` immediately refuses any overrides entry it did not apply (`ignored`) and marks curated constraint keys with `x-curated-constraints`; `ducklake_write@1` under `on_descriptor_change: fail` refuses dropping a marked constraint against the lake's stored descriptor (`replaced`), needing no git history. Each table gains `x-curated-constraints` marks at its next publish under this `arc` revision, so the `replaced` refusal activates per table after that republish; until then the weekly lake check continues running `scripts/check_constraint_ratchet.py` against `HEAD`'s sidecar.

```sh
pip install duckdb pyyaml
pip install frictionless==5.19.0                # the reference implementation
python scripts/emit_descriptor.py --all --tree /tmp/oa-tree --bypass-edge --runs /tmp/oa-runs.json   # every stored descriptor, laid out like datasets/, and each table's Run log
python scripts/lake_check.py --tree /tmp/oa-tree --repo . --runs /tmp/oa-runs.json   # every check above over it, verify included (--check NAME for one)
python scripts/check_descriptors.py --datasets-dir /tmp/oa-tree/datasets --readme README.md --write-catalogue   # rewrite the Rows column from the counted rows
python scripts/test_check_descriptors.py       # the self-test: the check on deliberately broken fixtures
python scripts/test_stamp_descriptor.py        # the self-test: the footer reader, and the script's own stamp
python scripts/test_publish_dataset.py         # the self-test: verify and trace against a scratch object store
python scripts/check_protocol_readme.py        # every README's step list against its manifest
python scripts/check_protocol_readme.py --write  # regenerate each README's step block
python scripts/test_check_protocol_readme.py   # the self-test: the step-list check on broken fixtures
python scripts/publish_dataset.py trace URL    # the Run that made a served object, from its URL alone
python scripts/test_check_label_agreement.py   # the self-test: the cross-package check on broken fixtures
python scripts/test_check_frictionless.py      # the self-test: the conformance check on broken fixtures
python scripts/test_check_constraint_ratchet.py  # the self-test: the ratchet on scratch repositories
```

`scripts/test_self_description_needs_no_repository.py` is the one that cannot be
run casually: it asks a stamped object what it is with `github.com` and
`raw.githubusercontent.com` unreachable, watches the repository copy stop being
fetchable, and asserts the object still answers. It **refuses to run** while a
repository host is still reachable, because a blocked-host demonstration that
quietly ran unblocked would pass forever and prove nothing. CI blackholes those
hosts in `/etc/hosts` after checkout and runs it there.

No pull-request job reads the lake. [`.github/workflows/descriptors.yml`](.github/workflows/descriptors.yml) runs every checker's self-test, `arc test`, the model tests and the README step lists on each pull request. The checks that read a descriptor against the lake run in two places: before each publish, in the Protocol's Run, and in [`.github/workflows/lake.yml`](.github/workflows/lake.yml), weekly and on demand but never on a push, which also runs `verify` over every served object. The lake check fails when the lake contradicts itself, and opens an alert issue labelled `lake-drift`. Where `main` disagrees with the lake, such as a catalogue row count a republish moved, or has merged what is not yet published, it reports in a weekly issue labelled `lake-report` and fails nothing.

## Request a dataset

The catalog grows by request. **[Open a dataset request](../../issues/new?template=dataset-request.yml)**
— tell us what public data you keep reaching for and we'll tell you honestly
whether and when we can ship it.

Found a data error? **[Report it](../../issues/new?template=data-error.yml)** —
corrections are published in place.

[CONTRIBUTING.md](CONTRIBUTING.md) says how to send a fix, and what a source's licence has to allow.

## What's coming here

- Per-dataset build recipes: the pipeline that turns each official source
  release into the published Parquet, so every byte is reproducible.

## License

Code and descriptors in this repository are MIT-licensed. The datasets
themselves are **not** covered by this repository's license — each carries its
own open license, stated in its descriptor and on its dataset page. The
licenses vary (public domain, CC0, and some that ask for a notice to travel
with every copy); [`docs/licence-notices.md`](docs/licence-notices.md) says how
a descriptor carries that notice.
