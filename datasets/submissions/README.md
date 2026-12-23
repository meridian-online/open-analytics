# `sec/submissions` - companies that file with the SEC, with their SIC codes

One row per company that files with the U.S. Securities and Exchange Commission (SEC), keyed on its Central Index Key (`cik`), with its name, Standard Industrial Classification (SIC) code and description, tickers, exchanges, entity type, filer category, state or country of incorporation, fiscal year end and latest filing date. It answers "what is this company's SIC code?" and "which companies are in this industry?".

**It can be up to two weeks behind.** SEC rebuilds its file every night, and Meridian refreshes this table fortnightly. `release` is the date of the file the table was built from.

| File | Facet | Answers |
|---|---|---|
| `arcform.yaml` (+ `models/`) | **Protocol**: how it's made | run `arc run` → produces the Dataset |
| `build/datapackage.json` | **Descriptor**: what it is (built by `arc run`, not committed: the open lake holds the published copy) | schema, finetype labels, the licence |
| `../registry.json` (this dataset's entry) | **Address**: how it's found | stable `uid`, `sec/submissions`, catalogue pointer |

## Companies only

SEC gives a CIK to everyone who files, including the people who report trades in their own company's shares, and does not mark which filers are people. This table does not host people's records, in whole or in part. `models/load.sql` keeps a filer only when all of these hold:

1. **It has a SIC code** other than `0000`.
2. **It acts as an issuer of securities:** it has a ticker, or SEC's issuer-transactions flag, or its recent filings hold a form outside a list of those a person can file or that do not show an issuer (ownership reports, tender offers and proxy contests by others, and the like). The list is `not_issuer_forms` in the model.
3. **It is not a test filer**, of the kind SEC and filing agents make to try EDGAR.
4. **Its name reads as a company's.** SEC writes a person's name as `LAST FIRST M`, but some have no middle initial or a full middle name, and a few people have a SIC code and an issuer's form. So a name is kept only when a word after the first is in `company_words.csv` (`INC`, `BANK`, `HOLDINGS`), or the filer has a ticker, or the filer is in `companies_reviewed.csv`, a list of organisations whose names have been read. The first word does not count because SEC writes a surname there, and `BANK` and `BRANDS` are surnames. `company_words.csv` was read word by word on 2026-12-23 to take out words that are also given names, such as `ASPEN` and `SOLANA`; do not add one.

Anything else is left out, so the rule errs towards losing a company over keeping a person. `check_companies_only` holds the exported file to the SIC and name clauses again before it is described. The file has neither the forms nor the issuer flag, so the issuer clause is tested by the load and the tests alone.

The build of SEC's file of 2026-12-23:

| Filers | Count |
|---|---|
| In SEC's file | 998,452 |
| Left out: no SIC code, or `0000` | 930,445 |
| Left out: does not act as an issuer | 3,825 |
| Left out: test filer | 27 |
| Left out: name does not read as a company's | 34 |
| **Kept** | **64,121** |
| Kept, with a ticker | 6,919 |

`measure_filer_counts` records these for every run.

**When a build drops a company by name.** `build/names_to_review.csv` lists the filers left out at the fourth clause. It can hold people's names, so it stays on the machine that ran the build and is never committed. To admit a company, add its CIK and name to `companies_reviewed.csv`. An entry holds for that name only, so a filer that changes its name is read again. Do not add a filer that might be a person: leave it out.

`build/` holds SEC's records of people as well as companies. Delete it after a build.

## The Protocol

`arc run` (arcform) executes `arcform.yaml`. One **Run** → one Dataset version. The step DAG:

1. **fetch and extract** - the lake's copies of the two tables this one joins to (see Joins), and SEC's nightly `submissions.zip`, once per build, with a User-Agent that names Meridian, as SEC asks. It is about 1.6 GB and unpacks to about a million small files, 6 GB of JSON, so a build needs 10 GB free and is quickest on a disk nothing else is using.
2. **load** (`models/load.sql`) - read the filers, apply the rule above, and build one row per company.
3. **export** and **check** - write the zstd Parquet to `build/stage/`, ordered by `cik`, and hold it to the company-only rule; record the counts kept and dropped.
4. **describe**, **emit_descriptors** and **stamp_descriptor** - emit the descriptor, typed by finetype with `nominations.finetype.json` and `descriptor.overrides.json` applied; read the open lake's descriptors; then write the published `build/submissions.parquet` with the finished descriptor in its footer, and `build/datapackage.json` beside it.
5. **checks before publishing** - the two joins, measured and checked on the published Parquet; the published Parquet against `schema.finetype.json`, the descriptor against the Frictionless reference implementation, the licence and label-agreement rules under `contracts/`, and the row count against the last successful run's.
6. **publish** - write `sec.submissions` into the open lake, with its readable copy at `sec/submissions.parquet`.

Produces `build/submissions.parquet`.

<!-- protocol-steps: generated from arcform.yaml by scripts/check_protocol_readme.py — do not edit this block by hand -->

All 30 steps are `sql:` models, `check:` or `measure:` steps, or typed `op:` operators from the arcform catalog. This Protocol runs no opaque `command:`/shell step.

| # | Step | How it runs |
|---|---|---|
| 1 | `fetch_submissions` | `op: http_fetch@1` |
| 2 | `extract_submissions` | `op: archive_extract@1` |
| 3 | `fetch_edgar` | `op: http_fetch@1` |
| 4 | `fetch_edgar_gleif` | `op: http_fetch@1` |
| 5 | `load` | `sql: models/load.sql` |
| 6 | `export_submissions` | `op: parquet_export@1` |
| 7 | `check_companies_only` | `check: models/check_companies_only.sql` |
| 8 | `measure_filer_counts` | `measure: measures/filer_counts.sql` |
| 9 | `describe` | `op: datapackage_describe@1` |
| 10 | `emit_descriptors` | `op: lake_descriptor@1` |
| 11 | `stamp_descriptor` | `op: parquet_export@1` |
| 12 | `measure_joins` | `measure: measures/joins.sql` |
| 13 | `check_join_edgar` | `check: checks/join_edgar.sql` |
| 14 | `check_join_edgar_gleif` | `check: checks/join_edgar_gleif.sql` |
| 15 | `validate` | `op: finetype_validate@1` |
| 16 | `validate_descriptor` | `op: frictionless_validate@1` |
| 17 | `check_inputs_licence` | `sql: models/check_inputs_licence.sql` |
| 18 | `check_licence_identifier` | `check: ../../contracts/licence/identifier.sql` |
| 19 | `check_licence_noncommercial_restriction` | `check: ../../contracts/licence/noncommercial_restriction.sql` |
| 20 | `check_licence_notices_table` | `check: ../../contracts/licence/notices_table.sql` |
| 21 | `check_licence_notice` | `check: ../../contracts/licence/notice.sql` |
| 22 | `check_inputs_label_agreement` | `sql: models/check_inputs_label_agreement.sql` |
| 23 | `prepare_label_agreement` | `sql: ../../contracts/label_agreement/prepare.sql` |
| 24 | `check_label_agreement_inputs_valid` | `check: ../../contracts/label_agreement/inputs_valid.sql` |
| 25 | `check_label_agreement_open_differences` | `check: ../../contracts/label_agreement/open_differences.sql` |
| 26 | `check_label_agreement_stale_reasons` | `check: ../../contracts/label_agreement/stale_reasons.sql` |
| 27 | `check_label_agreement_corrections` | `check: ../../contracts/label_agreement/corrections.sql` |
| 28 | `measure_published_rows` | `measure: measures/published_rows.sql` |
| 29 | `check_row_count_bound` | `check: ../../contracts/row_count/within_bound.sql` |
| 30 | `publish` | `op: ducklake_write@1` |

<!-- /protocol-steps -->

## The columns

- **`sic`** is text, so `0100` keeps its zero. SEC's description of a code is missing on a few filers and is filled from another with the same code; two codes, 6025 and 6120, have none on any filer. `SELECT DISTINCT sic, sic_description` gives the codes in use, so there is no separate table of them.
- **`tickers`** and **`exchanges`** are comma-separated lists. [`sec/company_tickers_exchange`](../edgar) has one row per ticker.
- **`state_of_incorporation`** is SEC's own code, which matches the postal abbreviation for a US state and nothing else: `E9` is the Cayman Islands.
- **`filer_category`** joins SEC's categories with a semicolon. SEC writes some categories two ways (`Large accelerated filer`, `Large Accelerated`), and both are kept as written.
- **`fiscal_year_end`** is NULL where SEC's value is not a day of the year.
- **Left out:** street addresses, phone numbers and former names, since a small company's can be a person's.

## Joins

`cik` joins [`sec/company_tickers_exchange`](../edgar) as an integer, and [`library/edgar_lei`](../edgar_gleif) as text against `key`, where `key_type` is `cik`. Neither join is complete. Measured on 2026-12-23, 6,832 of the 7,944 companies with a ticker there have a row here (the other 1,112 have no SIC code), and 24,088 of the companies here have a row in `library/edgar_lei`. Every run fetches the lake's copy of both tables, records how many companies have a row in each (`measure_joins`), and fails if a join matches nothing (`check_join_edgar`, `check_join_edgar_gleif`). `arc lake check` runs the same steps on the published tables (see [`docs/publishing.md`](../../docs/publishing.md)).

**What fails the run.** A ZIP that lists no filers; a CIK that is missing, not a number, repeated or not the one its file is named for; a SIC code that is not four digits; a filer with a ticker and no name; a row in the exported file with no SIC code or with a name that does not read as a company's; an exchange or entity type SEC has not used before; a declared join that no company matches.

## Licence

SEC says information on its site is public and can be copied or distributed without its permission, and asks to be cited as the source ([privacy and security policy](https://www.sec.gov/about/privacy-information)), so the licence is `other-pd`. The description cites SEC and says it does not endorse the table. SEC's name is used only to say where the data comes from, and its seal is not used.

## Tests

`tests.yaml` holds the Protocol's tests, which `arc test` runs from this folder with the fixtures in `testdata/` (see `testdata/README.md`): a pass case over eight companies and fifteen invented filers the rule leaves out, the checks before publish over the full table's descriptor, two exported files, one with a person's row and one with a row that has no name, five refusals, each a ZIP with one change, and two joined tables that no company matches.

## Publish

The last step, `publish` (arc's `ducklake_write@1`), writes `sec.submissions` into the open lake as one snapshot. With `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY` and `R2_ACCOUNT_ID` set, every `arc run` publishes live; otherwise into `build/lake/`, and `arc run --publish` fails instead. Build and check on a branch with `arc run --force` and no credential; publish from `main` after the merge (see [`docs/publishing.md`](../../docs/publishing.md)).
