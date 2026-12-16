# `sec.company_tickers_exchange` — SEC EDGAR company tickers

The U.S. Securities and Exchange Commission's company-tickers file from its EDGAR
system: one row per ticker symbol, with the Central Index Key (CIK), EDGAR conformed
company name and exchange it is associated with. A company with several listed
securities has several rows — 1RT Acquisition Corp. (CIK 2054272) has ONCH, ONCHU and
ONCHW — so the key is (`cik`, `ticker`), not `cik`. The SEC updates the file to support
EDGAR searches and [does not guarantee its accuracy or
scope](https://www.sec.gov/search-filings/edgar-search-assistance/accessing-edgar-data):
it is a ticker list, not a register of every company with securities registered with
the SEC. A clean **information-retrieval** dataset: the EDGAR ↔ GLEIF
entity-resolution join is *not* done here — it lives in the `library.edgar_lei`
Protocol. This directory holds the dataset's three orthogonal facets:

| File | Facet | Answers |
|---|---|---|
| `arcform.yaml` (+ `models/`) | **Protocol** — how it's made | run `arc run` → produces the Dataset |
| `build/datapackage.json` | **Descriptor** — what it is (built by `arc run`, not committed: the open lake holds the published copy) | schema, finetype labels |
| `../registry.json` (this dataset's entry) | **Address** — how it's found | stable `uid`, `sec.company_tickers_exchange` (alias `source.edgar`), catalogue pointer |

## The Protocol

`arc run` (arcform) executes `arcform.yaml`. One **Run** → one Dataset version — the
freshness lever. The step DAG:

1. **fetch** — download the SEC's `company_tickers_exchange.json` (the SEC requires a
   User-Agent carrying contact info). Refreshed daily upstream.
2. **load / normalise** (`models/load.sql`) — the file is columnar (a `fields` header
   plus positional `data` rows); flatten it to the 4-field schema (`cik`,
   `company_name`, `ticker`, `exchange`). CIK is cast to an integer: the SEC file
   carries it unpadded already, and the cast refuses anything non-numeric rather
   than letting it through.
3. **package** (`models/package.sql`) — add the search `corpus`. `export_edgar`
   (arc's `parquet_export@1`) then writes a staged zstd Parquet sorted by
   `company_name`, `cik` and `ticker`, which `describe` and `validate` read, and
   `stamp_descriptor` writes `build/edgar.parquet` in the same order with the
   descriptor in its footer.
4. **check before publishing** — `emit_descriptors` (arc's `lake_descriptor@1`) reads the open lake: every published table's descriptor to `build/lake_descriptors.json`, and this Protocol's own to `build/published/`, which the stamp reads to keep the lake's `created` when it writes the object the lake already serves. `validate_descriptor` (`frictionless_validate@1`) validates the built descriptor through the Frictionless reference implementation, and shared `check:` steps under `contracts/licence/` and `contracts/label_agreement/` enforce the licence rules and strict label agreement against the lake bundle. Data-to-descriptor checks and overrides enforcement already ran in `describe`, and `publish` under `on_descriptor_change: fail` refuses dropping a curated constraint. A failing check stops the run before publish.
5. **publish** — upsert `sec.company_tickers_exchange` into the open lake on (`cik`, `ticker`), with its descriptor in the lake's `meta` schema and the readable copy at `sec/company_tickers_exchange.parquet` (see *Publish*).

Produces `build/edgar.parquet`.

### `cik` is an integer, in the build and in the served object

**`cik` is a Parquet integer (`INT64`, DuckDB `BIGINT`) in what this Protocol builds,
in the object served at `openlake.meridian.online/sec/company_tickers_exchange.parquet`, and in
its descriptor and `descriptor.overrides.json`.** Step 2 once ended
`CAST(… AS BIGINT)::VARCHAR` — a cast to integer thrown away immediately — so it built
text while the descriptor declared an integer, and the served object carried that text
column until it was republished from the corrected Protocol. A model change that turns it
back to text fails this Protocol's `tests.yaml` on the pull request (see *Tests*), and after
a publish the weekly lake check's `scripts/check_descriptors.py` holds the copy of the
descriptor the object carries in its own footer to the served column type.

Republishing this package does not have to republish the crosswalk.
`datasets/edgar_gleif`'s `x-joins` records, as `measuredAgainst`, the hash of the
`edgar` object its `coverage` was measured on. Once `edgar` declares a different
hash, `declared joins run against the published bytes` reports that join as due a
rebuild rather than failing it, and the crosswalk catches up at its own next run.
A crosswalk descriptor that records no `measuredAgainst` is still measured against
the served `edgar`, so until the crosswalk's next build writes one, republishing
`edgar` reddens that check as it did before.

Neither representation loses information — no published CIK carries a leading zero
and the text/integer round trip is exact, measured in `datasets/edgar_gleif` — so the
choice is settled by what the descriptor already declares rather than by the data.

## Tests

`tests.yaml` holds the Protocol's tests, which `arc test` runs from this folder against a cut-down copy of the SEC's file in `testdata/` (see `testdata/README.md`): each test runs the real steps in a copy of the Protocol, with the fixture in place of the fetch and the publish left out. One case builds the fixture and holds the table to inline checks (13 rows, one per `cik` and `ticker`, the five columns in order with `cik` a `BIGINT` and the rest text, in the table and in the exported Parquet, the SEC's values, a NULL exchange, the search corpus); one gives `load` a CIK that is not a number and shows the cast refuses it; and one runs the check before publish for real, holding the published Parquet's column types too. A model change that renames, moves or retypes a column fails the pull request rather than the publish after the merge. CI runs them in the `protocol-tests` job.

## Publish

The last step publishes `sec.company_tickers_exchange` into the open lake (<https://openlake.meridian.online/>), a DuckLake catalog on R2 that readers attach over https without a credential, and writes its readable copy, one Parquet file at <https://openlake.meridian.online/sec/company_tickers_exchange.parquet>. Each publish upserts the table on (`cik`, `ticker`): tickers the SEC adds are inserted, changed rows updated, and tickers it no longer lists deleted, all in one snapshot a reader can time-travel back through. With all three of `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY` and `R2_ACCOUNT_ID` set, from a `.env` here (`cp .env.example .env`, fill it in; `.env` and its variants are gitignored) or from the environment, every `arc run` publishes into the live lake. `arc run --publish` only makes a missing credential fail the run instead of falling back. With any of the three unset, a plain `arc run` still succeeds: the step says it published locally, names the missing variables, and writes a lake into `build/lake/open.ducklake` that attaches and reads back offline. For local work, keep `.env` absent and the variables unset. Better still, keep the credential in a file outside the Protocol folder and export it only for the publishing command, in a subshell: `(set -a; . /path/outside/repo/openlake.env; set +a; arc run --publish)`. Readers need DuckDB 2.0 or later. An unchanged rebuild commits nothing.

`sec.company_tickers_exchange` is already in the lake, so `publish` refuses a rebuild that dropped, retyped or reordered one of the live table's columns, and `check_row_count_bound` refuses a row count more than 10% from the last successful run's in this checkout ([`contracts/README.md`](../../contracts/README.md) says what it compares with, and when it has nothing to compare). [`docs/publishing.md`](../../docs/publishing.md) says what else a publisher needs first.

## Run

Needs the `arc` binary, `duckdb`, `uv` (for `frictionless_validate@1`), and `finetype` with its DuckDB extension (`FINETYPE_DUCKDB_EXT`), plus `curl` for the fetch: `arc run`.

## The step list

<!-- protocol-steps: generated from arcform.yaml by scripts/check_protocol_readme.py — do not edit this block by hand -->

All 23 steps are `sql:` models, `check:` or `measure:` steps, or typed `op:` operators from the arcform catalog. This Protocol runs no opaque `command:`/shell step.

| # | Step | How it runs |
|---|---|---|
| 1 | `fetch_edgar` | `op: http_fetch@1` |
| 2 | `load` | `sql: models/load.sql` |
| 3 | `package` | `sql: models/package.sql` |
| 4 | `export_edgar` | `op: parquet_export@1` |
| 5 | `describe` | `op: datapackage_describe@1` |
| 6 | `validate` | `op: finetype_validate@1` |
| 7 | `emit_descriptors` | `op: lake_descriptor@1` |
| 8 | `stamp_descriptor` | `op: parquet_export@1` |
| 9 | `validate_descriptor` | `op: frictionless_validate@1` |
| 10 | `check_inputs_licence` | `sql: models/check_inputs_licence.sql` |
| 11 | `check_licence_identifier` | `check: ../../contracts/licence/identifier.sql` |
| 12 | `check_licence_noncommercial_restriction` | `check: ../../contracts/licence/noncommercial_restriction.sql` |
| 13 | `check_licence_notices_table` | `check: ../../contracts/licence/notices_table.sql` |
| 14 | `check_licence_notice` | `check: ../../contracts/licence/notice.sql` |
| 15 | `check_inputs_label_agreement` | `sql: models/check_inputs_label_agreement.sql` |
| 16 | `prepare_label_agreement` | `sql: ../../contracts/label_agreement/prepare.sql` |
| 17 | `check_label_agreement_inputs_valid` | `check: ../../contracts/label_agreement/inputs_valid.sql` |
| 18 | `check_label_agreement_open_differences` | `check: ../../contracts/label_agreement/open_differences.sql` |
| 19 | `check_label_agreement_stale_reasons` | `check: ../../contracts/label_agreement/stale_reasons.sql` |
| 20 | `check_label_agreement_corrections` | `check: ../../contracts/label_agreement/corrections.sql` |
| 21 | `measure_published_rows` | `measure: measures/published_rows.sql` |
| 22 | `check_row_count_bound` | `check: ../../contracts/row_count/within_bound.sql` |
| 23 | `publish` | `op: ducklake_write@1` |

<!-- /protocol-steps -->
