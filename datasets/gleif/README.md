# `gleif.lei` — GLEIF Legal Entity Identifiers

The Global Legal Entity Identifier Foundation's public register of legal entities —
every entity with its 20-character LEI, legal name, country, jurisdiction and
registration status. This directory holds the dataset's three orthogonal facets:

| File | Facet | Answers |
|---|---|---|
| `arcform.yaml` (+ `models/`) | **Protocol** — how it's made | run `arc run` → produces the Dataset |
| `build/datapackage.json` | **Descriptor** — what it is (built by `arc run`, not committed: the open lake holds the published copy) | schema, finetype labels |
| `../registry.json` (this dataset's entry) | **Address** — how it's found | stable `uid`, `gleif.lei` (alias `source.gleif`), catalogue pointer |

## The Protocol

`arc run` (arcform) executes `arcform.yaml`. One **Run** → one Dataset version — the
freshness lever. The step DAG:

1. **fetch** (`http_fetch` and `archive_extract`) — download the latest GLEIF
   golden-copy full CSV (~510 MB zip) from the fixed address that redirects to the
   day's file, and unzip it. The golden copy is republished daily; a re-run on the same
   day downloads nothing.
2. **load / normalise** (`models/load.sql`) — read the 338-column golden copy as
   text and project the published 10-field schema (`lei`, `legal_name`, `country`,
   `city`, `jurisdiction`, `legal_form`, `entity_status`, `registration_status`,
   `initial_registration`, `next_renewal`); slice the two ISO timestamps to plain
   dates. The register's own values pass through verbatim. Only the newest CSV is
   read, since unzipping a later day's file leaves the earlier one beside it.
3. **package** (`models/package.sql`) — add the search `corpus`; `export_gleif` writes
   the staged zstd Parquet and `stamp_descriptor` the published one, both sorted by
   `lei`, so a lookup of one LEI over https reads one row group rather than the whole
   `lei` column (about 5.6 MB against 55.9 MB, at the cost of a file about 16% larger
   and no row-group pruning on `country`).
4. **search** (`models/search.sql`) and **export_search** — build the search index the website's typeahead reads: one row per word token of each entity's legal name and city, with the entity's identity columns, written sorted by token in 20,000-row groups so a prefix scan reads about one group.
5. **check before publishing** — `validate` (`finetype_validate@1`) holds the published Parquet, once stamped, to the drift contract in `schema.finetype.json`; `emit_descriptors` (arc's `lake_descriptor@1`) reads the open lake: every published table's descriptor to `build/lake_descriptors.json`, and this Protocol's own to `build/published/`, which the stamp reads to keep the lake's `created` when it writes the object the lake already serves. `validate_descriptor` (`frictionless_validate@1`) validates the built descriptor through the Frictionless reference implementation, and shared `check:` steps under `contracts/licence/` and `contracts/label_agreement/` enforce the licence rules and strict label agreement against the lake bundle. Data-to-descriptor checks and overrides enforcement already ran in `describe`, and `publish` under `on_descriptor_change: fail` refuses dropping a curated constraint. A failing check stops the run before publish.
6. **publish** — upsert `gleif.lei` into the open lake on `lei`, with its descriptor in the lake's `meta` schema, the readable copy at `gleif/lei.parquet` and the search index at `gleif/lei/search.parquet` (see *Publish*).

Produces `build/gleif.parquet` and its search index, `build/gleif_search.parquet`.

## Tests

`tests.yaml` holds the Protocol's tests, which `arc test` runs from this folder against a cut-down copy of GLEIF's golden copy in `testdata/` (see `testdata/README.md`): each test runs the real steps in a copy of the Protocol, with the fixture in place of the fetch and the publish left out. One case builds the fixture and holds the table and its search index to inline checks (14 rows, one per `lei`, the eleven columns in order with the two dates as dates and the rest text, GLEIF's values, the calendar day of a timestamp whatever its offset, the string `NULL` as a status and an empty jurisdiction as missing, the search corpus, and each entity's words in the index). One gives `load` two days' CSVs and shows only the newest is read. Two show a refusal: a registration status the register does not define, by `validate`, and an LEI on two rows, by `describe`. The last runs the check before publish for real, holding the published Parquet's columns, types and row order too. CI runs them in the `protocol-tests` job.

## Publish

The last step publishes `gleif.lei` into the open lake (<https://openlake.meridian.online/>), a DuckLake catalog on R2 that readers attach over https without a credential, and writes its readable copy, one Parquet file at <https://openlake.meridian.online/gleif/lei.parquet>. Each publish upserts the table on `lei`: entities the golden copy adds are inserted, changed rows updated, and entities it no longer carries deleted, all in one snapshot a reader can time-travel back through. The same step uploads the search index to <https://openlake.meridian.online/gleif/lei/search.parquet>, after the catalogue holds the snapshot; the website finds it from the publishing Run's log. The index is a file beside the lake, not a table in it.

With all three of `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY` and `R2_ACCOUNT_ID` set, from a `.env` here (`cp .env.example .env`, fill it in; `.env` and its variants are gitignored) or from the environment, every `arc run` publishes into the live lake. `arc run --publish` only makes a missing credential fail the run instead of falling back. With any of the three unset, a plain `arc run` still succeeds: the step says it published locally, names the missing variables, and writes a lake into `build/lake/open.ducklake` that attaches and reads back offline. For local work, keep `.env` absent and the variables unset. Better still, keep the credential in a file outside the Protocol folder and export it only for the publishing command, in a subshell: `(set -a; . /path/outside/repo/openlake.env; set +a; arc run --publish)`. Readers need DuckDB 2.0 or later. An unchanged rebuild commits nothing.

`gleif.lei` is already in the lake, so `publish` refuses a rebuild that dropped, retyped or reordered one of the live table's columns, and `check_row_count_bound` refuses a row count more than 10% from the last successful run's in this checkout ([`contracts/README.md`](../../contracts/README.md) says what it compares with, and when it has nothing to compare). [`docs/publishing.md`](../../docs/publishing.md) says what else a publisher needs first.

## Run

Needs the `arc` binary, `duckdb`, `uv` (for `frictionless_validate@1`), and `finetype` with its DuckDB extension (`FINETYPE_DUCKDB_EXT`): `arc run`.

## The step list

<!-- protocol-steps: generated from arcform.yaml by scripts/check_protocol_readme.py — do not edit this block by hand -->

All 26 steps are `sql:` models, `check:` or `measure:` steps, or typed `op:` operators from the arcform catalog. This Protocol runs no opaque `command:`/shell step.

| # | Step | How it runs |
|---|---|---|
| 1 | `fetch_gleif` | `op: http_fetch@1` |
| 2 | `extract_gleif` | `op: archive_extract@1` |
| 3 | `load` | `sql: models/load.sql` |
| 4 | `package` | `sql: models/package.sql` |
| 5 | `export_gleif` | `op: parquet_export@1` |
| 6 | `describe` | `op: datapackage_describe@1` |
| 7 | `emit_descriptors` | `op: lake_descriptor@1` |
| 8 | `stamp_descriptor` | `op: parquet_export@1` |
| 9 | `validate` | `op: finetype_validate@1` |
| 10 | `search` | `sql: models/search.sql` |
| 11 | `export_search` | `op: parquet_export@1` |
| 12 | `validate_descriptor` | `op: frictionless_validate@1` |
| 13 | `check_inputs_licence` | `sql: models/check_inputs_licence.sql` |
| 14 | `check_licence_identifier` | `check: ../../contracts/licence/identifier.sql` |
| 15 | `check_licence_noncommercial_restriction` | `check: ../../contracts/licence/noncommercial_restriction.sql` |
| 16 | `check_licence_notices_table` | `check: ../../contracts/licence/notices_table.sql` |
| 17 | `check_licence_notice` | `check: ../../contracts/licence/notice.sql` |
| 18 | `check_inputs_label_agreement` | `sql: models/check_inputs_label_agreement.sql` |
| 19 | `prepare_label_agreement` | `sql: ../../contracts/label_agreement/prepare.sql` |
| 20 | `check_label_agreement_inputs_valid` | `check: ../../contracts/label_agreement/inputs_valid.sql` |
| 21 | `check_label_agreement_open_differences` | `check: ../../contracts/label_agreement/open_differences.sql` |
| 22 | `check_label_agreement_stale_reasons` | `check: ../../contracts/label_agreement/stale_reasons.sql` |
| 23 | `check_label_agreement_corrections` | `check: ../../contracts/label_agreement/corrections.sql` |
| 24 | `measure_published_rows` | `measure: measures/published_rows.sql` |
| 25 | `check_row_count_bound` | `check: ../../contracts/row_count/within_bound.sql` |
| 26 | `publish` | `op: ducklake_write@1` |

<!-- /protocol-steps -->
