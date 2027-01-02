# Hosted code lists

How Meridian structures, builds, checks, and documents hosted code lists, title indexes, and edition crosswalks. Every hosted code list follows a uniform ten-column hierarchy contract so you can query tariffs, occupations, industries, diagnoses, billing codes, drugs, airports, counties, or locations with the same SQL shape instead of parsing issuer PDFs or lookup sites. Read this guide before querying across code lists or adding a new code-list Protocol.

## Query a hosted code list in DuckDB

Attach the open lake in DuckDB 2.0 or later to roll up a hierarchy, search descriptions, or bridge across editions with no account and no API key:

```sql
INSTALL ducklake;
INSTALL httpfs;
ATTACH 'ducklake:https://openlake.meridian.online/catalog/open.ducklake' AS meridian (READ_ONLY);

-- Roll up detailed occupations under a major group (BLS SOC 2018)
SELECT code, level, description, description_full
FROM meridian.bls.soc_2018
WHERE major_code = '15-0000' AND level = 'detailed'
LIMIT 5;

-- Bridge 2017 NAICS codes whose code changed in 2022
SELECT from_code, from_description, to_code, to_description
FROM meridian.census.naics_2017_to_2022
WHERE from_code != to_code
LIMIT 5;
```

## Hosted tables covered by these contracts

Eighteen open-lake tables follow the three contracts documented below: eleven code lists, three title indexes, and four edition crosswalks.

| Address | Contract | Levels or target | Protocol |
|---|---|---|---|
| `usitc/hts` | Code list | `chapter`, `heading`, `subheading`, `tariff_line`, `statistical_line` | [`datasets/hts`](../datasets/hts/README.md) |
| `census/schedule_b` | Code list | `chapter`, `heading`, `subheading`, `commodity` | [`datasets/schedule_b`](../datasets/schedule_b/README.md) |
| `census/schedule_b_2021_to_2022` | Crosswalk | `2021` to `2022` (unhosted target edition) | [`datasets/schedule_b_2021_to_2022`](../datasets/schedule_b_2021_to_2022/README.md) |
| `cms/hcpcs` | Code list | `code` (flat) | [`datasets/hcpcs`](../datasets/hcpcs/README.md) |
| `fda/ndc` | Code list | `labeler`, `product`, `package` | [`datasets/ndc`](../datasets/ndc/README.md) |
| `bls/soc_2018` | Code list | `major`, `minor`, `broad`, `detailed` | [`datasets/soc_2018`](../datasets/soc_2018/README.md) |
| `bls/soc_2018_titles` | Title index | `bls/soc_2018` | [`datasets/soc_2018`](../datasets/soc_2018/README.md) |
| `bls/soc_2010_to_2018` | Crosswalk | `2010` to `2018` (`bls/soc_2018`) | [`datasets/soc_2018`](../datasets/soc_2018/README.md) |
| `ons/soc_2020` | Code list | `major`, `sub_major`, `minor`, `unit` | [`datasets/soc_2020`](../datasets/soc_2020/README.md) |
| `ons/soc_2020_titles` | Title index | `ons/soc_2020` | [`datasets/soc_2020`](../datasets/soc_2020/README.md) |
| `ons/soc_2010_to_2020` | Crosswalk | `2010` to `2020` (`ons/soc_2020`) | [`datasets/soc_2020`](../datasets/soc_2020/README.md) |
| `census/fips` | Code list | `state`, `county` | [`datasets/fips`](../datasets/fips/README.md) |
| `library/ourairports` | Code list | `airport` (flat) | [`datasets/ourairports`](../datasets/ourairports/README.md) |
| `census/naics_2022` | Code list | `sector`, `subsector`, `industry_group`, `naics_industry`, `national_industry` | [`datasets/naics`](../datasets/naics/README.md) |
| `census/naics_2022_titles` | Title index | `census/naics_2022` | [`datasets/naics_2022_titles`](../datasets/naics_2022_titles/README.md) |
| `census/naics_2017_to_2022` | Crosswalk | `2017` to `2022` (`census/naics_2022`) | [`datasets/naics_2017_to_2022`](../datasets/naics_2017_to_2022/README.md) |
| `unece/unlocode` | Code list | `country`, `location` | [`datasets/unlocode`](../datasets/unlocode/README.md) |
| `cdc/icd_10_cm` | Code list | `category`, `subdivision_1` to `subdivision_4` | [`datasets/icd_10_cm`](../datasets/icd_10_cm/README.md) |

## What a hosted code list is

A code list is a ladder of codes, each pointing at its parent: a chapter, the headings in it, the subheadings in those, down to the lines other data carries. Meridian hosts each list so an analyst can join and roll up codes in SQL instead of reading a PDF or clicking through a lookup site.

Every hosted dataset is prepared as a complete analytical table rather than a verbatim mirror of whatever gaps the issuer's file leaves. Shipping Schedule B as Census's ten-digit lines alone, with no headings, would omit the hierarchy analysts roll up to. Preparation runs inside the Protocol, in DuckDB SQL wherever SQL can express it.

Two limits bind that preparation to its sources:

- **Cleared sources only:** a gap is filled only from a source cleared for redistribution. The WCO's HS nomenclature and UN Comtrade are not cleared, so the HS six-digit layer comes from US Government publications only.
- **Explicit provenance:** every value drawn from a second source declares its origin on the row (`text_source`) and in the descriptor. A Schedule B heading whose text came from USITC carries `text_source = 'usitc'` and never reads as Census's own words.

## The contract

Every hosted code list leads with these ten columns, in this order, and adds issuer-specific columns after them.

| Column | Type | Meaning |
|---|---|---|
| `code` | VARCHAR, primary key | The code in the form other data carries it: digits only for HTS and Schedule B (`0101210010`, chapters `01`), hyphenated for US SOC (`11-1011`). |
| `code_display` | VARCHAR | The code as the issuer prints it (`0101.21.00.10` for HTS, `0101.21.0000` for Schedule B; identical to `code` for SOC). |
| `level` | VARCHAR, closed set per list | The level name. |
| `depth` | INTEGER | `0` for the top level, incrementing by one per level down. |
| `parent_code` | VARCHAR | The `code` of the row one level up; `NULL` only at depth `0`. |
| `description` | VARCHAR | The row's own text. |
| `description_full` | VARCHAR | The row's text with its ancestors in front, joined with ` › ` (space, U+203A, space), so a line printed as "Other" reads in context. |
| `release` | VARCHAR, not null | The issuer release this row was built from. |
| `text_source` | VARCHAR, closed set per list | Whose text `description` is. |
| `corpus` | VARCHAR | `description_full` lowercased and accent-stripped, read by in-browser search. |

Choosing `code` follows one rule: match the form that downstream data carries when joining. Trade data carries HTS and Schedule B codes both dotted and as digits, and digits join without rewriting, so `code` is digits only. US occupation data (BLS OEWS wages, O*NET's `11-1011.00`, Department of Labor filings) carries BLS's hyphen, so `bls/soc_2018` keeps `11-1011` (`Census ACS` carries `X` placeholders that match neither form, so it does not settle the choice). UK occupation data carries ONS's plain digits, so `ons/soc_2020` stores `1111` as text. `code` is always `VARCHAR` so leading zeroes and hyphens are never lost.

A descriptor declares itself a code list with a package-level key in `descriptor.overrides.json` naming its levels from depth `0` down:

```json
"x-meridian-code-list": {"levels": ["chapter", "heading", "subheading", "commodity"]}
```

Shared single-rule `check:` SQL files under `contracts/code_list/` enforce the contract inside every code-list Protocol (after `check_inputs_code_list` exposes the published Parquet and its declared level ladder). They fail the run on: empty tables; missing or misordered core columns; repeated or `NULL` `code`; a `parent_code` absent from `code`; a `NULL` `parent_code` below depth `0`; a child whose `depth` is not `parent.depth + 1`; a `depth` disagreeing with `level`'s declared position; an undeclared `level`; a `NULL` `release` or more than one distinct `release`; or a `NULL` `description`.

The weekly lake check (`.github/workflows/lake.yml`) reruns those same checks on every code list the lake serves. `contracts/arcform.yaml` and `contracts/tests.yaml` test every rule with `arc test`.

## The job-title index contract

A job-title index (or business-description index) maps free-text titles to codes in a hosted code list, for coding job postings, HR extracts, or survey responses. It leads with these seven columns in order, followed by issuer-specific columns.

| Column | Type | Meaning |
|---|---|---|
| `entry_id` | VARCHAR, primary key | The issuer's entry identifier where one exists (ONS's `UNIQUE ID`); otherwise `<code>\|<title>` (BLS and NAICS). |
| `title` | VARCHAR, not null | The title as the issuer prints it. |
| `code` | VARCHAR, not null | The target code, in the code list's own `code` form. |
| `code_description` | VARCHAR | That code's `description` in the code list, so a lookup needs no second join. |
| `release` | VARCHAR, not null | The index release. One distinct value per file. |
| `text_source` | VARCHAR | Whose text `title` is. |
| `corpus` | VARCHAR | The title plus any issuer qualifiers, lowercased, accent-stripped, and whitespace-collapsed for search. |

A descriptor marks the table with the code list it targets in its overrides:

```json
"x-meridian-title-index": {"codeList": "bls/soc_2018"}
```

Shared single-rule `check:` SQL files under `contracts/titles/` enforce the contract inside the Run: non-empty table; exact seven leading columns; unique non-null `entry_id`; non-null `title`, `code`, and `release`; every `code` present in the code list built in the same Run; every `code` sitting at the level the issuer codes titles to (`detailed` for BLS, `unit` for ONS, `national_industry` for NAICS); and one distinct `release`.

## The edition crosswalk contract

An edition crosswalk carries the issuer's official pairings between two editions of a code list so you can bridge historical data forward. It leads with these seven columns in order, followed by issuer-specific columns such as ONS's transition shares.

| Column | Type | Meaning |
|---|---|---|
| `from_code` | VARCHAR, not null | A code from the earlier edition. |
| `from_description` | VARCHAR | Its title as printed in the crosswalk. |
| `to_code` | VARCHAR, not null | A code from the later edition, in the hosted code list's `code` form. |
| `to_description` | VARCHAR | Its title as printed in the crosswalk. |
| `from_edition` | VARCHAR, not null | The earlier edition (for example `2010`). |
| `to_edition` | VARCHAR, not null | The later edition (for example `2018` or `2020`). |
| `release` | VARCHAR, not null | The crosswalk release. One distinct value per file. |

`(from_code, to_code)` is the primary key. A descriptor declares the editions and target code list:

```json
"x-meridian-crosswalk": {"from": "2010", "to": "2018", "toCodeList": "bls/soc_2018"}
```

`toCodeList` is included only when a hosted table holds the `to` edition. `census/schedule_b_2021_to_2022` omits `toCodeList` because `census/schedule_b` holds the current year's schedule (from which many 2022 codes have since retired), not a frozen 2022 edition.

Shared single-rule `check:` SQL files under `contracts/crosswalk/` fail the run on: empty tables; missing or misordered core columns; repeated `(from_code, to_code)` pairs; `NULL` required columns; a `to_code` absent from the code list built in the same Run or at the wrong level (`detailed` for BLS, `unit` for ONS, `national_industry` for NAICS, `commodity` for Schedule B); a `from_code` failing the earlier edition's regex shape; or more than one `release`. Because the earlier edition is not hosted, `from_code` is checked by shape alone.

Every crosswalk row is an official pairing published by the issuer. Meridian never infers a crosswalk from overlapping job titles, which would read like an official concordance without being one.

### How a Protocol runs the shared contracts

Each contract is a folder of single-rule DuckDB SQL queries under `contracts/` (`code_list/`, `titles/`, `crosswalk/`), invoked as `check:` steps by relative path (for example `check: ../../contracts/titles/code_in_list.sql`) after the Protocol's `check_inputs_*` models register the tables they inspect:

- **`check_inputs_code_list`** creates view `contract_code_list` over the stamped Parquet (`build/<table>.parquet`) and, for code-list Protocols, `contract_code_list_levels(name, pos)` listing the ladder from depth `0` down.
- **Standalone index or crosswalk Protocols** (`census/naics_2022_titles`, `census/naics_2017_to_2022`) build the code list in the same Run via `run_protocol@1` on the code list's inner Protocol (`../naics/code_list`) and point `contract_code_list` at that output. Keeping `check_inputs_code_list` as its own step ensures rules that inspect only the published file do not depend on the code list's raw source.
- **`check_inputs_titles`** creates view `contract_titles` over the published index (`build/<index>.parquet`) and one-row table `contract_title_level(level)`.
- **`check_inputs_crosswalk`** creates view `contract_crosswalk` over the published crosswalk (`build/<crosswalk>.parquet`) and one-row table `contract_crosswalk_shape(from_pattern, level)`: the earlier edition's regex (`^[0-9]{2}-[0-9]{4}$` for BLS, `^[0-9]{4}$` for ONS, `^[0-9]{6}$` for NAICS 2017, `^[0-9]{10}$` for Schedule B 2021) and the required level of `to_code`.

Every check returns offending rows: zero rows passes, and any returned row stops the Run before publishing. See [`contracts/README.md`](../contracts/README.md) for the exact interface.

## How a code-list Protocol is laid out

A code-list Protocol sits in `datasets/<slug>/` with `arcform.yaml`, `models/`, `README.md` (carrying its generated step table), `descriptor.overrides.json`, `nominations.finetype.json`, and `schema.finetype.json`. Every publishing Protocol follows the one-writer-per-file layout: export and describe write to `build/stage/`, and `stamp_descriptor` alone writes the published `build/<table>.parquet` and `build/datapackage.json`.

Standard step order:

1. **Fetch with release metadata:** `http_fetch@1` for the issuer's source files and any release metadata, sending the Meridian `User-Agent`.
2. **Shared source parsing (only when shared):** for USITC's outline, `outline` runs `datasets/hts/outline/models/outline.sql` directly in HTS and via `run_protocol@1` in Schedule B (see [When SQL is shared between lists](#when-sql-is-shared-between-lists)).
3. **`load` (`models/load.sql`):** parses the issuer's files, builds the parent ladder, text, `description_full`, and `release`, and fails via DuckDB `error()` on any condition that would publish a wrong release or malformed text.
4. **`package` (`models/package.sql`):** inserts `corpus` after `text_source` and writes the terminal table.
5. **Stage export:** `parquet_export@1` with `zstd` compression and `order_by: code` into `build/stage/` so pre-stamp bytes are deterministic.
6. **`describe`:** `datapackage_describe@1` infers types with FineType and applies nominations and overrides to write `build/stage/described.json`.
7. **`emit_descriptors`:** fetches stored descriptors from the open lake into `build/lake_descriptors.json` and `build/published/` (see [Before the publish](publishing.md#before-the-publish)).
8. **`stamp_descriptor`:** writes the finished descriptor into the Parquet footer and `build/datapackage.json`, preserving the lake's `created` timestamp when bytes match the live table.
9. **Contract checks:** `check_inputs_code_list` and the ten `check_code_list_*` checks under `contracts/code_list/` on the stamped Parquet.
10. **`validate`:** `finetype_validate@1` checking rows against `schema.finetype.json`.
11. **Pre-publish policy checks:** `validate_descriptor` (`frictionless_validate@1`), `check_inputs_licence` plus `contracts/licence/*.sql`, `check_inputs_label_agreement` plus `contracts/label_agreement/*.sql`, and `measure_published_rows` plus `contracts/row_count/within_bound.sql` (except `datasets/unlocode`, which does not yet run the row-count bound).
12. **`publish`:** `ducklake_write@1` into the open lake.

### Dataset-specific variations

- **HTS (`datasets/hts/`):** brackets `fetch_hts` with `fetch_release_before` and `fetch_release_after`, runs `outline`, reads chapter and section titles from committed `chapters.csv`, derives subchapters from the outline, and inherits rates onto ten-digit statistical lines from the nearest printed ancestor.
- **Schedule B (`datasets/schedule_b/`):** fetches Census's ZIP (`extract_schedule_b` recording `econcord.txt`'s zip date), Census's index page for chapter and section titles, the published `census/naics_2022` Parquet, and USITC's three fetches; runs `../hts/outline` via `run_protocol@1`; and checks NAICS join coverage (`measure_naics_join`, `check_naics_join`) after stamping.
- **HCPCS (`datasets/hcpcs/`):** flat one-level list (`code`, depth `0`, `NULL` parent, `description_full = description`). Parses CMS's fixed-width file using the layout shipped in CMS's quarterly ZIP, and runs `measure_licence_counts` plus six data-licence checks on the staged file before `describe` (see [When a source carries text that is not cleared](#when-a-source-carries-text-that-is-not-cleared)).
- **NDC (`datasets/ndc/`):** parses openFDA's JSON ZIP of finished drugs into three levels (`labeler`, `product`, `package`). `code` is the eleven-digit HIPAA 5-4-2 zero-padded form (5 digits for labeler, 9 for product, 11 for package) so parents follow by prefix; `code_display` keeps FDA's hyphenated ten-digit form.
- **SOC 2018 (`datasets/soc_2018/`):** multi-table Protocol reading three BLS workbooks (`definitions`, `titles`, `crosswalk`) via DuckDB's `excel` extension and writing `bls/soc_2018`, `bls/soc_2018_titles`, and `bls/soc_2010_to_2018`. Four levels (`major`, `minor`, `broad`, `detailed`) keeping BLS's hyphen. Because SOC codes are not pure prefixes (`11-3110` sits under `11-3000`, `15-1210` under `15-1200`, `29-1221` under `29-1210`), `code_list` derives each parent by highest preceding group code and cross-checks it against sheet order. Adds ancestor columns (`major_code`, `minor_code`, `broad_code`) and `definition` (detailed rows only). Titles carry boolean `illustrative`; crosswalk retains `(#)` and `(##)` markers.
- **SOC 2020 (`datasets/soc_2020/`):** multi-table Protocol reading ONS Volume 1, Volume 2 coding index, and 2010 to 2020 relationship tables into fixed paths under `build/ons/`, writing `ons/soc_2020`, `ons/soc_2020_titles`, and `ons/soc_2010_to_2020`. Four levels (`major`, `sub_major`, `minor`, `unit`, 1 to 4 digits; parent drops the last digit) with ancestor columns (`major_code`, `sub_major_code`, `minor_code`), `group_description`, `entry_routes`, and list columns `tasks` and `related_job_titles`. The title index keys on ONS's `UNIQUE ID`, puts qualifiers into columns and `corpus`, drops cross-references without a code, and carries historical SOC and ISCO-08 mappings. The crosswalk carries ONS's four transition shares and pivots each 2010 group's "Total sample" row into `*_base` columns. Published under `OGL-UK-3.0`.
- **FIPS (`datasets/fips/`):** combines Census's 2020 ANSI state and county lists (base, including Island Areas and class/functional-status codes) with the 2026 Gazetteer county file (which adds Connecticut's nine planning regions `09110` to `09190` with `text_source = 'census_gazetteer'` and sets `current` to `true` for listed codes, `false` for Connecticut's eight retired counties `09001` to `09015`, and `NULL` outside Gazetteer coverage). Two levels (`state`, `county`). Fails if both files disagree on a county's name or GNIS code.
- **OurAirports (`datasets/ourairports/`):** flat one-level list (`airport`) covering airports with a four-letter ICAO code (10,734 on 2026-11-16), taken strictly from `icao_code` rather than `ident`. Brackets the CSV fetches with GitHub's commits API and trees API, verifying git blob SHA-1s in DuckDB (`verify`). Fails if fewer than 5% of rows carry an ICAO code, or on malformed IDs, duplicate ICAO codes, invalid coordinates, or unknown countries/regions. Drops `iata_code` and `keywords`.
- **NAICS (`datasets/naics/`):** five levels (`sector`, `subsector`, `industry_group`, `naics_industry`, `national_industry`). Keeps Census's range sectors (`31-33`, `44-45`, `48-49`), matching subsectors by range and deeper levels by dropping the last digit. Strips superscript `T` from titles into `description` and `title`, stores Census's prose paragraph in `definition` (`NULL` on 154 of 308 industry groups), and adds ancestor columns (`sector_code`, `subsector_code`, `industry_group_code`, `naics_industry_code`). Its `load.sql` sits in `datasets/naics/code_list/` so the index and concordance can invoke it via `run_protocol@1`.
- **NAICS index (`datasets/naics_2022_titles/`):** standalone title index that runs `../naics/code_list` via `run_protocol@1` so the contract checks `code` against the freshly built code list. Carries the seven core columns only (20,373 entries across 1,010 of 1,012 national industries on 2026-11-17), drops Census's 25 `******` cross-references, and validates sheet headers and code shapes without relying on scan order.
- **NAICS concordance (`datasets/naics_2017_to_2022/`):** standalone edition crosswalk using `../naics/code_list` plus a join check (`check_naics_join`) against published `census/naics_2022`. Carries the seven core columns only (1,150 pairings from 1,057 2017 codes to all 1,012 2022 national industries on 2026-11-17), keeping Census's text verbatim (including `excpet` in `531120`) and failing if unexpected data appears in columns E to Z. One table serves both directions. The 2017 edition itself is not hosted as a code list.
- **Schedule B obsolete-to-new (`datasets/schedule_b_2021_to_2022/`):** standalone crosswalk reading Census's PDF through a SHA-256-pinned `uv@1` script (`scripts/obsolete_to_new.py`) that emits one CSV record per printed line while `load.sql` parses groups, footnotes, units, and page headers. Holds `to_code` against Census's 2022 `econcord.txt` (`code_list.sql`, 9,662 codes) rather than current `census/schedule_b`. Emits the Cartesian product within each change group with `group_number` (3,043 pairings across 400 groups from 534 retired to 812 new codes), explicitly excluding `2844400020` paired with itself (absent from the 2022 schedule) and failing if that exclusion stops holding. Any future January 2028 HS crosswalk will be a separate Protocol with its own copies of these files.
- **UN/LOCODE (`datasets/unlocode/`):** two levels (`country`, 249 rows including `XZ`, and `location`, 116,086 rows in release `2025-1`). `code` omits the space (`USNYC`); `code_display` keeps it (`US NYC`). Reads headerless 12-column CSV parts, drops `=` reference lines and the IATA column, and resolves the 139 multi-line codes by change mark, date, and name, folding other lines' names into `alternative_names` and `corpus` (failing if tied lines disagree on non-name fields). Parses function booleans, `YYMM` dates, and coordinates (rejecting runs where over 1% of present subdivisions, IATA codes, or coordinates are malformed; keeping 278 unparseable coordinates as printed with `NULL` lat/lon in `2025-1`). Published under `CC-BY-4.0` (see [`docs/licence-notices.md`](licence-notices.md)).
- **ICD-10-CM (`datasets/icd_10_cm/`):** five position-based levels (`category`, `subdivision_1` to `subdivision_4`) built from NCHS's order file, cross-checked against NCHS's codes file, with chapter and block metadata parsed from NCHS's tabular XML in SQL. `code` omits dots (`code_display` keeps them), `billable` flags claim-valid codes, and each row's parent is the longest prefix code present in the file (handling `X`-padded seventh-character codes such as `T07XXXA` directly under `T07`). Includes CDC's required reuse credit, non-endorsement notice, and list of Meridian-added columns in `description`, verified by `tests.yaml`.

### Tests a Protocol carries itself

Every tested Protocol carries `tests.yaml` beside `arcform.yaml` and runs through `arc test` (arc 0.3.0 or later; CI pins `ARC_VERSION` in `.github/workflows/descriptors.yml`) inside CI's `protocol-tests` matrix, with no external Python self-test harness.

Each test runs the Protocol's real steps in an isolated copy with checked-in fixtures replacing network fetches and `publish` skipped:

- **Fixtures (`testdata/`):** cut-down copies of the issuer's files with a `README.md` stating what was kept, using extensions `arc test` can mutate via SQL (`.csv`, `.tsv`, `.json`, `.xlsx`; pipe-delimited `.txt` sources are stored as `.csv` and mounted at their `.txt` target paths). ZIP sources are fixtured as ZIPs so `archive_extract@1` runs; tests mutating an extracted file also fixture the extract output.
- **Pass assertions:** inline `checks:` SQL queries over the terminal table using `IS DISTINCT FROM` so `NULL` never passes accidentally, alongside an existence check for every row the assertions reference.
- **Refusal tests (`break:`):** mutate a fixture in SQL before running and assert `load`'s `error()` message or a `check:` step failure. `arc test` reruns each break without the mutation to prove the failure comes from the break.
- **CI integration:** add one entry to `protocol-tests` in `.github/workflows/descriptors.yml`. CI runs `arc test --junit` with FineType, its DuckDB extension, `uv`, and the DuckDB CLI.

### Describing, registering and publishing a list

Beside `arcform.yaml`, `models/`, and `tests.yaml`, a new code-list Protocol needs:

- **`descriptor.overrides.json`:** curated package metadata overlaid on FineType's inference: `name`, `title`, `description`, `licenses` (for US Government works, `other-pd` linking to the issuer's terms page; for licences requiring notices, see [`docs/licence-notices.md`](licence-notices.md)), `sources` (including any second source), `contributors`, a `description` on every field stating origin and `NULL` meaning, `primaryKey: ["code"]`, `x-meridian-code-list`, and curated `constraints` wherever a column's shape is narrower than FineType's inference.
- **`nominations.finetype.json`:** semantic type declarations only where FineType cannot infer the right label from values alone, each with a factual reason. For example, HTS and Schedule B nominate `code` as `geography.transportation.hs_code` because two-digit chapters and ten-digit lines share no uniform pattern.
- **`schema.finetype.json`:** the drift contract enforced by `validate`, matching the published shapes and lengths.
- **`x-joins`:** package-root declarations for cross-package joins (`cardinality`, `evidence`, `package` pointing at `https://meridian.online/datasets/<namespace>/<name>/datapackage.json`, and optional `where` filter), rather than `schema.foreignKeys` when coverage is partial (such as Schedule B's `naics` join to `census/naics_2022`). Measure and check join coverage inside the Run (`measure_*` and `check_*`).
- **`datasets/registry.json`:** new entry with unique `uid`, `schema`, `name`, `title`, catalogue URL, and `protocol` path. A new issuer adds a held namespace (`kind: held`, unclaimed) to `namespaces`, `schemas`, and `reserved`. Verified by `contracts/repo/`.
- **`README.md`:** a row in the Datasets table (`Dataset`, `Address`, `Rows`, `Licence`, `Source`, `Readable copy`), with the `<namespace>/<name>` address in the `Address` column.
- **`datasets/label-agreement.json`:** explanations only for real cross-package differences (different populations, storage types, or overloaded column names such as `code`). Tighten loose constraints rather than excusing them.

**Publishing path:** no publishing Protocol commits `datapackage.json`; the stamp writes `build/datapackage.json` and the open lake stores it (see [Where a descriptor lives](publishing.md#where-a-descriptor-lives)). Build and check locally on a branch with `arc run --force` and no credential so strict label agreement runs inside the Run, merge with the registry entry, README row, and any label-agreement reasons, then publish from `main` using `scripts/reference_index.py publish-protocol` (see [From a branch to the lake](publishing.md#from-a-branch-to-the-lake)). After the 2026-11-14 cutover, the four earlier code lists (`fda/ndc`, `cms/hcpcs`, `usitc/hts`, and `census/schedule_b`) moved onto `ducklake_write@1` on 2026-11-15, and every hosted code list now publishes through `ducklake_write@1`.

## A Protocol that writes several tables

When one issuer supplies a code list, a title index, and an edition crosswalk, one Protocol builds and publishes all three (as `datasets/soc_2018` and `datasets/soc_2020` do). Each source file is fetched and loaded once, one model builds each table, and `arc` skips unchanged tables on refresh.

- **Per-table files:** prefix descriptor inputs and outputs with the table name: `<table>.overrides.json`, `<table>.nominations.finetype.json`, `<table>.schema.finetype.json`, and (uncommitted) `build/<table>.datapackage.json`. Name export, describe, stamp, and validate steps per table.
- **One writer per file:** exports write `build/stage/<table>.parquet`, describes write `build/stage/<table>.described.json`, and each table's `stamp_<table>` alone writes `build/<table>.parquet` and `build/<table>.datapackage.json` (with `carry_created_from: build/published/<schema.table>.datapackage.json`). `arc protocol check` enforces this in CI.
- **Releases as explicit SQL inputs:** `load` writes a one-row release table (`bls_release`, `ons_release`), and each table model `CROSS JOIN`s it rather than reading it in a scalar subquery. That way `arc`'s SQL parser sees the dependency and rebuilds downstream steps when only a release string changes.
- **Shared contract setup:** `check_inputs_code_list` creates `contract_code_list` once from the freshly stamped Parquet; `check_inputs_titles` and `check_inputs_crosswalk` set up only their own table and configuration rows, holding every table to the code list built in the same Run.
- **Parseable DuckDB SQL:** `arc` parses `sql:` steps to track inputs and outputs. Three DuckDB constructs broke parsing during the SOC build (`(DESCRIBE ...)` subqueries, `E'...'` strings, and `[*COLUMNS(*)]`), so contracts use `information_schema.columns`, ONS's `load.sql` uses `chr(10)`, `list_value(...)`, and `lambda x: ...` (which originally required `engine_version: ">=1.3"`; all publishing Protocols now declare `engine_version: ">=2.0"`). Every parsed `load` declares its staging tables in `produces:`; a Protocol is clean when `arc run` prints no parse warnings and a second run skips every step.
- **Workbook row order:** BLS's `load` and ONS's `load` use `row_number() OVER ()` over `read_xlsx` to track sheet row order. DuckDB does not guarantee scan order across vectors, so this holds only because all populated rows sit within the first 2,048-row vector (1,447 populated rows ending at row 1,455 for BLS; 1,083 rows for ONS; verified at 1, 4, and 8 threads against `openpyxl` on 2026-11-03, with BLS's test asserting row 68 for `15-1210`). Larger sheets (such as NAICS's) must not rely on unordered `row_number()`.
- **Per-table checks:** pre-publish checks and `arc lake check` validate each `build/<table>.datapackage.json` independently, with label agreement naming each package by its table name (`soc_2018_titles.code`). Each Protocol's `tests.yaml` verifies that every overrides file matches its table's columns, primary key, contract key, release quote, and fetched source URLs.

## How a release is recorded

Every row carries a non-null `release` so a pinned snapshot records the exact issuer revision it holds. How `release` is derived depends on the issuer:

- **USITC revision bracket (`usitc/hts`, `census/schedule_b`):** USITC serves only the current revision. The Protocol fetches `currentRelease` (for example `2026HTSRev22`) before and after `fetch_hts` and fails if they differ. HTS stores that string in `release`; Schedule B stores it in `hts_release`.
- **Schedule B year and zip date (`census/schedule_b`):** Census serves each year under `/schedules/b/<year>/`. `release` combines the year and `econcord.txt`'s zip-directory date (`2026/2026-07-27`), captured via `archive_extract@1`'s `dates:` option (avoiding local-timezone shifts from extended timestamps). Changing the year updates four literals (`year` param default, `fetch_schedule_b` URL, `fetch_index` URL, and the index source in overrides), checked by `tests.yaml`; `load` also refuses an index page title naming a different year. Around a January HS rollover, `load` fails if `hts_release`'s year disagrees with `year` or if USITC names fewer than 99% of Schedule B's headings or subheadings outside chapter 98.
- **CMS quarter and file date (`cms/hcpcs`):** `release` combines the quarter parsed from the extracted filename (`HCPC2027_JAN_ANWEB.txt`, dropping the built-date suffix from January 2027) and the zip-recorded date (`2027-01/2026-11-24`). A new quarter updates three literals in `arcform.yaml` and the source entry in overrides, verified by `tests.yaml`. Quarters publish on or after their effective date.
- **openFDA last-updated date (`fda/ndc`):** parsed from `meta.last_updated` (`2026-10-30`); `load` fails if the date is invalid or the record count disagrees with `meta`. URLs never change. Because openFDA updates daily and Meridian refreshes fortnightly, the README states the row count rounded to the nearest thousand with a `K` suffix (just as GLEIF's is rounded with an `M` suffix).
- **BLS title-block date (`bls/soc_2018`):** parsed from cell A4 of each workbook (`2018/2020-04-15` for definitions and titles, failing if their update dates disagree; `2017-11` for the crosswalk). URLs do not change.
- **Census vintage filenames (`census/fips`):** parsed from `national_state2020.txt`, `national_county2020.txt`, and `2026_Gaz_counties_national.txt` into `ANSI 2020, Gazetteer 2026`. Fails if state and county ANSI vintages differ.
- **Schedule B PDF page heading (`census/schedule_b_2021_to_2022`):** parsed from every page's printed header into `2022-01/2022-03-01`; fails if pages disagree or name another month.
- **NAICS fixed edition (`census/naics_2022`, `naics_2022_titles`, `naics_2017_to_2022`):** Census's workbooks carry no revision block (only Excel save timestamps and web-server redeploy headers), so `release` is the fixed edition `2022`. NAICS 2027 will be new tables.
- **OurAirports commit and git blob verification (`library/ourairports`):** brackets the git tree API fetch and three `raw.githubusercontent.com` CSV fetches between two commits API fetches. `verify` computes each CSV's git blob SHA-1 and the tree hash in DuckDB and fails if the two commits differ, the tree hash disagrees with `commit.tree.sha`, or any CSV blob mismatches (catching stale CDN cache right after a nightly commit). `release` is the commit's UTC date (`2026-11-16`).
- **ONS sidecar URL (`ons/soc_2020`):** workbooks download to fixed local paths; `load` reads the `url:` line of each `.arcmeta` sidecar to build `2020/2026-08-27` (code list), `v14/2026-08-27/v4` (coding index, combining cell B2 of `INFO`, file date, and filename revision suffix so same-day reissues stay distinct), and `2021-07` (crosswalk). A refresh updates URLs, overrides sources/quotes, and `tests.yaml` / `testdata/*.arcmeta`.
- **UNECE release URL (`unece/unlocode`):** UNECE links each half-yearly official release ZIP as a GitLab job artefact (`…/-/jobs/artifacts/2025-1/download?job=package-release`). `load` parses `release` from the `.arcmeta` sidecar `url:` and refuses runs whose year disagrees with the latest entry date in the files or whose URL points at the unversioned pre-release ZIP.
- **NCHS fiscal year and zip date (`cdc/icd_10_cm`):** parsed from the order filename (`icd10cm-order-2027.txt`) and its zip-recorded date into `2027/2026-06-03`, cross-checked against the codes filename and tabular XML `<version>`. NCHS posts files in June for 1 October effect; mid-year 1 April updates use different filenames and require explicit review.

## When a source carries text that is not cleared

An official file can include third-party material the issuer does not own. CMS's HCPCS file is a US Government work except for the American Dental Association's CDT codes (D series) and American Medical Association CPT citations in cross-references and long descriptions. Every list with mixed clearance follows four rules:

- **Drop uncleared rows and references at load:** `load` drops D-series rows and any CPT or D cross-references immediately.
- **Redact cleared rows rather than dropping them:** a cleared Level II code whose CMS description cites a CPT code stays in the table with each CPT-shaped number replaced by `[CPT code]` and `text_source = 'cms_cpt_redacted'`.
- **Verify on the staged file before `describe`:** `measure_licence_counts` and six `check:` steps under `datasets/hcpcs/checks/` fail on an empty file, any D code, malformed code/cross-reference shapes, or any residual CPT or D code in text before anything is described or stamped.
- **Keep uncleared content out of test fixtures:** HCPCS fixtures replace real CPT numbers with synthetic placeholders (`00000`, `0000T`) and a synthetic dental record.

## When SQL is shared between lists

SQL is shared across Protocols for two reasons only: shared contracts (`contracts/code_list/`, `contracts/titles/`, `contracts/crosswalk/`) and a shared source quirk between two Protocols.

Currently one source quirk is shared: USITC's indented HTS outline. Both HTS and Schedule B need it, so `datasets/hts/outline/models/outline.sql` sits in a small child Protocol (`datasets/hts/outline`) that takes USITC's JSON (`hts_json`) and outputs two Parquet tables (`hts_outline` and `hts_levels`). HTS runs the file directly; Schedule B invokes `../hts/outline` via `run_protocol@1`, keeping Schedule B isolated from HTS's folder. HTS-only logic (such as subchapters) stays in HTS's own `load.sql`.

Two alternatives were declined: a shared library of DuckDB macros (hides behaviour outside each Protocol) and generic `nest-by-indent` / `nest-by-prefix` arcform operators (indent nesting serves HTS alone, and prefix rules vary too widely across NAICS ranges, SOC groups, and FIPS widths to justify public operators).

## The decisions, and why

### Tariff lists (HTS and Schedule B)

- **Rates kept verbatim as text:** USITC mixes ad valorem percentages, specific duties, and compound forms. Field descriptions note that rates are printed verbatim and that chapter 99 provisions (Sections 301, 232, and others) can add duties even when footnotes omit them.
- **Every implied level present as a row:** single-subdivision headings such as `0409` (printed only as `0409.00.00`, "Natural honey") get explicit rows so roll-ups never break.
- **Digits-only `code` beside dotted `code_display`:** digits join without rewriting.
- **Parents by prefix; indent for `description_full` only:** `parent_code` always sits one level up; USITC indentation builds `description_full` (chapter title, subchapter where present, and defining outline chain, keeping repeated "Other:" levels).
- **Sections as columns, not rows:** `section` and `section_title` sit on every row because Roman numerals are not join keys.
- **Committed HTS chapter titles (`datasets/hts/chapters.csv`):** USITC's TOC has no stable export URL, so chapter titles are committed with source date and refreshed at each HS edition (next effective 1 January 2027). Schedule B fetches its chapter titles from Census's stable index page.
- **Schedule B fetches USITC directly:** avoids coupling Schedule B's build to the published `usitc/hts` table and records `hts_release`.
- **Derived level text and fallback labels:** a synthesised level takes the lowest outline node covering all rows under its prefix and none outside (`text_source = 'usitc_derived'` in HTS, `'usitc'` in Schedule B). Where no node belongs exclusively to the prefix (mostly chapters 98 and 99, plus cases such as `8424.89`), it takes a synthetic label (`"Heading 9903"`, `text_source = 'meridian_label'`) rather than copying a first child.
- **Rate inheritance:** lines printing none of the three rates inherit all three from their nearest printed ancestor with a general rate, recorded in `rate_from_code` (`rate_from_code = code` on lines printing their own).
- **Schedule B chapter 98 uses Census text:** USITC chapter 98 covers import provisions while Schedule B chapter 98 covers export provisions, so Schedule B derives text from Census lines (`census_derived`) and labels multi-line levels (`meridian_label`).
- **Edition guard at 99% per level:** headings and subheadings are checked separately so a shortfall in one cannot hide behind the other.
- **`agricultural = true` for `'0'`:** Census's layout leaves `0`/`1` undocumented; chapters 1, 2, and 4 are all `0` while chapter 3 (fish, excluded from USDA's agricultural definition) is all `1`. `load` refuses any other value.
- **`indent` is `NULL` on rows USITC does not print:** chapters, derived levels, and synthetic labels carry no indent.

### HCPCS

- **Flat single level, no letter rows:** CMS publishes no letter-group titles (commercial code books are not cleared), and `left(code, 1)` already groups by letter.
- **Terminated codes kept:** 1,322 of 8,770 rows in October 2026 (1,364 of 8,929 in January 2027) carry a `termination_date`, needed for historical claims joins (`NULL` while active).
- **Modifiers excluded:** the 384 Level II modifiers (`A1`, `AM`, ...) do not sit on the code ladder and belong in a separate table if needed.
- **CPT citations redacted, codes preserved:** 15 descriptions in October 2026 (16 in January 2027, including prolonged-service codes `G0316` to `G0318`) cite CPT numbers; redacting keeps the cleared Level II codes usable.
- **Repeated CMS fields stored as lists:** pricing indicators (up to 4), type of service (5), lab certification codes (8), and cross-references (5) are DuckDB lists (`NULL` when empty); manual/statute references, MOG, and anaesthesia fields are omitted.

### NDC directory

- **openFDA JSON over FDA Windows-1252 text files:** openFDA provides UTF-8 listings with embedded `last_updated` and record count under CC0, avoiding runtime download of DuckDB's `encodings` extension. Its `openfda` enrichment block (RxNorm, UNII) is ignored because it carries third-party terms.
- **Finished drugs only:** unfinished bulk listings (21,645 on 2026-10-30) reuse product NDCs across firms and are excluded from claims joins.
- **Three levels with eleven-digit 5-4-2 `code`:** aligns with HIPAA claims billing and gives prefix-based hierarchy (`load` refuses colliding padded codes).
- **Deduplicating multi-listing products and packages:** for the 903 product NDCs with multiple listings, the product row takes the latest certification, then latest marketing start, then lowest `product_id`, recording `listing_count`; package rows keep their own listing fields (taking the earlier start date for the four packages listed twice in one listing).
- **Labeler name by modal spelling:** each labeler row takes the most frequent name across its listings (names varied on 1,273 of 5,395 labelers on 2026-10-30); product and package rows keep their own listing's `labeler_name`.
- **Composed product `description`:** brand name, generic name in brackets where distinct, and dosage form, keeping `text_source = 'fda'`.

### SOC 2018 and SOC 2020

- **Code forms follow downstream data:** `bls/soc_2018` keeps BLS's hyphen (`11-1011`); `ons/soc_2020` uses ONS's plain digits (`1111`).
- **Three tables in one Protocol per issuer:** code list, title index, and official edition crosswalk only (no inferred crosswalks).
- **Ancestor columns on both code lists:** enable single-pass `GROUP BY` roll-ups without recursive joins.
- **ONS 2010 to 2020 unit-group sheet only:** forward mapping for unit groups; reverse and higher-level sheets remain separate future work.
- **ONS cross-references dropped:** 231 "see" rows point at titles rather than codes; any other uncoded entry fails `load`.
- **BLS parent derivation verified by sheet order:** handles non-prefix parents such as `29-1221` under `29-1210` across all 1,424 non-major rows (verified against `soc_structure_2018.xlsx`), accepting the limitation that a completely omitted group would require `soc_structure_2018.xlsx` as a second source.
- **Repeated titles kept across levels in `description_full`:** `"Chief Executives › Chief Executives"` preserves distinct hierarchy levels.
- **BLS crosswalk markers kept in text:** `(#)` (42 2010 occupations splitting to multiple 2018 codes) and `(##)` (31 2018 occupations merging from multiple 2010 codes) stay in titles and are documented in field descriptions.
- **Internal whitespace collapsed in `corpus` only:** preserves BLS's verbatim text on the nine titles carrying double spaces.
- **ONS index keyed by `UNIQUE ID`:** avoids relying on text uniqueness.
- **Omitted third-party / separate items:** O*NET (CC BY with trademark and modification rules) and the ILO ISCO-08 framework sheet of ONS's index (only ONS's own ISCO-08 code mapping per entry is kept). Until FineType adds a hyphenated SOC type, US SOC code columns nominate `representation.identifier.numeric_code` with curated `^[0-9]{2}-[0-9]{4}$` overrides.

### FIPS

- **2020 ANSI base + 2026 Gazetteer overlay:** ANSI covers Island Areas and class/status codes; Gazetteer adds Connecticut's 2022 planning regions and populates `current` (`true` if in Gazetteer, `false` for Connecticut's eight retired counties, `NULL` where Gazetteer has no coverage). Disagreements on name or GNIS code fail the run.
- **No Gazetteer areas or internal points:** kept out of a pure code list.

### OurAirports

- **`iata_code` and `keywords` dropped:** IATA's code list is proprietary, and `keywords` embeds IATA codes on 58 airports in free text that cannot be cleanly separated.
- **`local_code` kept:** holds public national authority identifiers (such as FAA LIDs on US airports), even where IATA adopted the same string (1,712 of 7,823 ICAO airports with a `local_code` on 2026-11-16, 1,525 in the US); documented as not an IATA code.
- **Country and region names from OurAirports' own CSVs:** avoids external dependencies.
- **ICAO airports only, flat level (`airport`):** 10,734 of 86,368 rows on 2026-11-16; avoids mixing country codes into `code` (`iso_country` joins to country lists).
- **Fetched from `raw.githubusercontent.com`:** enables git blob SHA-1 verification against the commit tree (unlike the Pages site).

### NAICS

- **Range sectors kept as printed (`31-33`, `44-45`, `48-49`):** matches County Business Patterns, QCEW, and FineType's NAICS pattern; no synthetic single-sector rows invented.
- **`description` holds title, `title` kept, paragraph moved to `definition`:** aligns with the code-list contract and `bls/soc_2018` while preserving `title` for backwards compatibility. Moved onto the contract in snapshot 19 on 2026-11-18 using a one-time `on_schema_change: replace` publish (then removed).
- **`corpus` indexes `description_full` only:** free-text business descriptions live in `census/naics_2022_titles`.

### UN/LOCODE

- **Official releases only (`2025-1`):** pre-releases are unversioned and mutable.
- **Country rows above locations:** two-level ladder giving every location a parent and country name in `description_full`.
- **Single row per code:** resolves multi-line codes by change mark, date, and name, keeping alternate names in `alternative_names` and `corpus`.
- **Reference (`=`) rows and IATA column dropped:** keeps UNECE's own adopted location codes while omitting proprietary IATA mappings.
- **Entries marked for deletion or under review kept:** preserves historical join coverage alongside `change_indicator`.
- **Malformed coordinates and subdivisions kept as printed:** unparseable values produce `NULL` derived fields rather than guessed fixes.
- **Per-function booleans beside `function_code`:** enables filtering ports or border crossings without positional string indexing.
- **Two-digit year pivots at 50:** `>= 50` maps to the 1900s (UN/LOCODE dates begin in the 1980s).

### ICD-10-CM

- **All order-file rows included, separated by `billable`:** keeps non-billable headings so every billable code has a category and ancestor chain.
- **Position-based levels (`subdivision_1` to `subdivision_4`):** avoids breaking `depth` on `X`-padded seventh-character codes.
- **Chapters and blocks as columns, not rows:** ranges are not join keys.
- **Coding instruction notes and alphabetic index omitted:** separate reference tables if needed.
- **Chapter and block titles keep trailing code ranges (`(A00-A09)`):** satisfies CDC's verbatim-text reuse terms.

## Measured builds

### 2026-12-23 (ICD-10-CM)

Measured against NCHS fiscal year 2027 files (`2027/2026-06-03`) before its first publish on 2026-12-23 (snapshot 48): `cdc/icd_10_cm`, 98,403 rows (74,879 billable) across 1,921 categories and 10,301 / 18,069 / 27,678 / 40,434 subdivision rows; 22 chapters and 285 blocks; 47,025 nested codes matching prefix parents; two letter-second-character categories (`QA0`, `QA1`).

### 2026-11-18 (NAICS 2022)

Built against Census's 2022 NAICS workbook and published as snapshot 19: `census/naics_2022`, 2,125 rows (20 sectors including 3 ranges, 96 subsectors, 308 industry groups, 689 NAICS industries, 1,012 national industries). Schedule B's NAICS join matched 9,464 of 9,779 commodity lines.

### 2026-11-16 (FIPS)

Built against Census 2020 ANSI lists and 2026 Gazetteer before first publish: `census/fips`, 3,301 rows (57 states/equivalents, 3,244 counties/equivalents: 3,235 ANSI + 9 Gazetteer). ANSI and Gazetteer agreed on name and GNIS code for all 3,213 shared counties; `current` is `true` on 52 states and 3,222 counties, `false` on 8 Connecticut counties, and `NULL` on 5 states and 14 counties.

### 2026-11-03 (SOC 2018 and SOC 2020)

- **`bls/soc_2018`** (`2018/2020-04-15`): 1,447 rows (23 major, 98 minor, 459 broad, 867 detailed); all 1,424 non-major parents matched `soc_structure_2018.xlsx`.
- **`bls/soc_2018_titles`**: 6,520 titles across 864 detailed occupations (2,408 illustrative; 9 with internal double spaces; 3 occupations with no titles: `11-9039`, `19-2099`, `51-9199`).
- **`bls/soc_2010_to_2018`** (`2017-11`): 900 pairings from 840 2010 occupations to all 867 2018 occupations (`42` with `(#)`, `31` with `(##)`).
- **`ons/soc_2020`** (`2020/2026-08-27`): 551 rows (9 major, 26 sub-major, 104 minor, 412 unit).
- **`ons/soc_2020_titles`** (`v14/2026-08-27/v4`, counts unchanged from v3 on 2026-11-15): 32,439 coded entries out of 32,670 across all 412 unit groups (231 cross-references excluded; 2,689 additional qualifiers; 10,662 industry qualifiers).
- **`ons/soc_2010_to_2020`** (`2021-07`): 714 pairings from 369 2010 unit groups to 412 2020 unit groups (191 splitting to multiple 2020 groups; no all-zero share rows).

### 2026-11-01 to 2027-01-01 (HTS, Schedule B, HCPCS, NDC)

- **`usitc/hts` (`2026HTSRev22`) and `census/schedule_b` (`2026/2026-07-27`):** 42,036 HTS rows; 16,727 Schedule B rows. Outside chapter 98, USITC named 1,228 of 1,229 headings (all but `8800`) and 5,610 of 5,612 subheadings (all but `880000` and `842489`). NAICS join matched 9,464 of 9,779 commodity lines.
- **`cms/hcpcs`:** October 2026 (`2026-10/2026-09-23`, 2026-11-02): 8,770 rows, 0 D codes, 42 CPT cross-references dropped, 15 descriptions redacted. January 2027 (`2027-01/2026-11-24`, built locally 2027-01-01): 8,929 rows (1,364 terminated; 159 added, 0 removed, 49 descriptions changed), 0 D codes, 42 CPT cross-references dropped, 16 descriptions redacted; `short_description` and `betos` nominated after FineType inference shifted on the new file.
- **`fda/ndc` (`2026-10-30`, 2026-11-02):** 339,885 rows (5,395 labelers, 115,367 products, 219,123 packages) from 116,528 finished listings.

## Known gaps

- **FineType `hs_code` pattern before 0.6.70:** the 0.6.69 pin in CI admits 6-, 8-, and 10-digit forms but not 2-digit chapters or 4-digit headings, so `describe` widens it and overrides declare the exact shapes.
- **FineType `ndc` pattern:** admits 10-digit hyphenated and 11-digit package forms but not 5-digit labelers or 9-digit products, so overrides declare the exact shapes.
- **FineType `icd10` pattern:** admits only dotted forms, excluding `U` codes and second-character letters (`QA0`, `QA1`), so overrides declare the exact shapes.
- **Manual NDC refresh:** refreshes run manually via `arc run --force` and `scripts/reference_index.py publish-protocol`, so the fortnightly cadence is not yet automated.
- **Omitted BLS parent groups:** a miscoded or misplaced group fails `load`, but a minor or broad group deleted outright from BLS's definitions sheet would reassign its children to the preceding group; detecting that requires adding `soc_structure_2018.xlsx` as a second source.
- **Shared fetch cache in older `arc`:** `arc 0.2.1` could answer fetches from its shared cache even under `--force`; on 2026-11-03 fresh `curl` checks confirmed all six SOC URLs by SHA-256.
- **FIPS `current` depends on Gazetteer coverage:** a state with no counties in a future Gazetteer would read `NULL` rather than `false`.
- **Quoted releases and counts in SOC overrides:** `tests.yaml` checks quoted release strings and fetched source URLs, but does not verify narrative row counts quoted in field descriptions on a refresh.
