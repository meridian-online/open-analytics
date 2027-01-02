# Publishing into the open lake

Every dataset in this repository publishes itself through its Protocol's final `ducklake_write@1` step into the public DuckLake catalogue at <https://openlake.meridian.online/>, with no external publish pipeline. Read this guide before running a live publish, adding a new publishing Protocol, or diagnosing a lake check finding.

## The open lake

The open lake is a single DuckLake catalogue on Cloudflare R2 (`meridian-open`), served read-only over HTTPS at <https://openlake.meridian.online/>. Attach it in DuckDB 2.0 or later with no account and no credential:

```sql
INSTALL ducklake;
INSTALL httpfs;
ATTACH 'ducklake:https://openlake.meridian.online/catalog/open.ducklake' AS meridian (READ_ONLY);

SELECT code, description
FROM meridian.bls.soc_2018
LIMIT 10;
```

Or read any dataset's single-file readable copy on any version of DuckDB:

```sql
SELECT code, description
FROM read_parquet('https://openlake.meridian.online/census/fips.parquet')
WHERE level = 'state'
LIMIT 5;
```

Each published table stores three artefacts in the lake:

- **DuckLake table data** under `https://openlake.meridian.online/lake/`.
- **Descriptor metadata** in `meta.descriptors` and `meta.fields`, with the package `description` stored as the SQL table comment.
- **A readable copy** as one Parquet file at `https://openlake.meridian.online/<namespace>/<name>.parquet`, carrying the descriptor in its footer for readers who do not attach the catalogue.

Beside `catalog/open.ducklake`, the lake serves a compact discovery index at `https://openlake.meridian.online/catalog/reference-index.json.gz` (ReferenceIndex v1: deduplicated `exact_bloom` filters up to 150,000 keys, `prefix_bloom` filters for `ons/postcodes_gb`, `gleif/lei`, and `fda/ndc`, deterministic ordering, and multi-key entries such as `iso_a3` and `iso_a2` on Natural Earth tables) so desktop clients can match local columns against hosted reference tables without sending local values over the network. Each Run's log is stored under `runs/`, and every snapshot commit records the tables written, its Run log, and the readable copies uploaded.

**DuckDB 2.0 or later is required to attach the catalogue.** DuckDB 2.0 writes DuckLake catalogues in a format DuckDB 1.x cannot open. Readable copies are standard Parquet files readable on any DuckDB version.

## How a Protocol publishes

A Protocol's `name:` field matches the `<name>` segment of its address (`lei` for `gleif/lei`, `company_tickers_exchange` for `sec/company_tickers_exchange`, `naics_2022` for `census/naics_2022`, `edgar_lei` for `library/edgar_lei`). Multi-table Protocols take one table's name (`soc_2018`) or their shared namespace (`naturalearth`). Folders may keep shorter slugs (`datasets/gleif/`). Because `name` serves as a URL segment, SQL identifier, filename, and repository name, `arc` requires `[a-z][a-z0-9_]*` and `contracts/repo/` holds every registered manifest to its address. `datasets/registry.json` also reserves Forgejo built-in usernames (`api`, `admin`, `explore`, `v2`, `report_abuse`, and similar). Demo Protocols under `examples/` use their own held namespaces (`usgs/earthquakes_2025`, `nyc_tlc/yellow_taxi`, `epoch_ai/notable_ai_models`) and publish nothing.

The final step in every publishing Protocol is `publish` (`op: ducklake_write@1`), configured with:

- **Lake endpoints and fallback:** `public_base: https://openlake.meridian.online/`, `catalog: catalog/open.ducklake`, `data_path: lake/`, `runs: runs/`, and `local_catalog: build/lake/open.ducklake`.
- **`tables`:** one entry per table naming the SQL table (`bls.soc_2018`), the stamped Parquet (`build/soc_2018.parquet`), the built uncommitted descriptor (`build/soc_2018.datapackage.json`), and the readable copy key (`bls/soc_2018.parquet`).
- **`on_descriptor_change: fail`:** compares the new descriptor against `meta.descriptors` (ignoring `created`, `bytes`, `hash`, and `x-finetype-confidence`) and aborts before writing if an existing field's `x-finetype-label` moved, appeared, or disappeared without `x-finetype-nominated: true`, or if a curated constraint marked `x-curated-constraints` was dropped. Fix inference drift by nominating the field in `nominations.finetype.json` (or `<table>.nominations.finetype.json`).
- **`credential`:** `type: r2`, `bucket: meridian-open`, and environment variable names `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`, and `R2_ACCOUNT_ID`.

`publish` runs after all stamp and pre-publish check steps. It writes every table named by the Protocol in one atomic snapshot, upserting on each descriptor's `primaryKey` (`code` for code lists, `entry_id` for title indexes, `from_code, to_code` for crosswalks), and commits nothing on failure or unchanged data. Readable copies and extra files upload with `cache-control: public, max-age=60` so CDN edge caches revalidate within a minute. Protocols declare `dotenv: [.env]` alongside an empty `.env.example`; `.gitignore` ignores `.env*`.

### The local fallback

When any of the three R2 environment variables is unset, `arc run` still succeeds: `publish` reports the missing variables and writes to `build/lake/open.ducklake` instead, which can be attached and queried offline. Unlike `arc test`, `arc run` still fetches upstream sources and live lake descriptors, so this fallback lets you run full builds during development and review without publishing credentials.

### Publishing live

**Whenever all three R2 variables are set, any `arc run` publishes live.** `--publish` does not enable publishing; it only makes a missing credential fail instead of falling back locally. Never keep a filled `.env` inside a Protocol folder. Store credentials outside the repository and export them in a subshell for the publish wrapper alone, which runs `arc run --publish` and then regenerates and uploads `catalog/reference-index.json.gz`:

```sh
(set -a; . /path/outside/the/repo/openlake.env; set +a; python3 scripts/reference_index.py publish-protocol datasets/<slug> --check-edge)
```

Pass extra `arc run` flags (such as `--param as_of=YYYY-MM-DD`) after `--`. If `arc` fails, the wrapper stops without touching the reference index. On success, it rebuilds `catalog/reference-index.json.gz` from origin (`--bypass-edge`) and uploads it with `Content-Type: application/gzip`, `Cache-Control: public, max-age=60`, and `x-amz-meta-sha256` (skipping upload if unchanged with short `max-age`). Standalone commands:

```sh
python3 scripts/reference_index.py build --out <file>
python3 scripts/reference_index.py publish
python3 scripts/reference_index.py verify --bypass-edge
```

Prerequisites before running a live publish:

- **Use `arc` at `ARC_VERSION` in `.github/workflows/descriptors.yml` or later.** Download release tarballs from `meridian-online/arcform` Releases.
- **Match `finetype` and `FINETYPE_DUCKDB_EXT` to DuckDB 2.0.** `describe` uses the `finetype` binary on `PATH` (recording `x-finetype-version`); `validate` loads `FINETYPE_DUCKDB_EXT`, which must match DuckDB 2.0.
- **Force a rebuild after an `arc` or DuckDB upgrade.** `arc` skips steps it judges fresh even when the binary changed. Run `arc run --force` with no credentials first to rewrite Parquet files and descriptors locally, then publish.

The lake check verifies every footer's `created_by` against the DuckDB version recorded in the publishing Run log (`run.engine.duckdb`), falling back to `engine_version` only when no run log names one.

## From a branch to the lake

Every Protocol change merges to `main` first and publishes from `main` afterwards. Pull-request CI never reads the live lake, and publishing one dataset never breaks another branch's CI.

One publish-order rule applies when a merged `datasets/label-agreement.json` reason pins new values for an already-published table alongside another table: publish the changed table first so the lake reflects its new values before the second table's check reads it. If both tables changed, stage the reason in two steps (first table new + second table old, then both new).

1. **Build and check locally on the branch.** Run `arc run --force` with no R2 credentials and `FINETYPE_DUCKDB_EXT` pointing at the DuckDB 2.0 extension. Every pre-publish guard runs against the live lake's descriptors and writes to `build/lake/open.ducklake`. Fix any refusal through committed inputs (nominations, overrides, or `datasets/label-agreement.json`); never commit `datapackage.json`.
2. **Verify against a local baseline for existing tables.** `check_row_count_bound` compares each table's row count against the newest successful run in this checkout (within 10%), and `publish` refuses dropped, retyped, or reordered columns against the live table. In a fresh clone, run `arc run --force` on `main` first so a baseline exists. See [`contracts/README.md`](../contracts/README.md) for accepting a deliberate count move past 10%.
3. **Merge once pull-request CI is green.** Include registry entries, README catalogue rows, DuckDB pins, and label-agreement reasons on the branch.
4. **Publish from an up-to-date `main` checkout.** Ensure the checkout holding your step 1/2 run history is at `origin/main` first:

   ```sh
   git fetch origin && git merge --ff-only origin/main
   git status --short
   git rev-parse HEAD origin/main
   ```

   Confirm `git status --short` is empty and `git rev-parse` prints the same SHA twice (nothing inside `arc run` checks git against `origin/main`; a stale checkout would republish an older version). Then run the subshell publish command above (`scripts/reference_index.py publish-protocol datasets/<slug> --check-edge`).
5. **Confirm CDN handover.** `--check-edge` (or standalone `python3 scripts/check_edge.py --reference-index <namespace>/<name>`) compares ranged GET ETags at the edge and origin for each published readable copy, `catalog/open.ducklake`, and `catalog/reference-index.json.gz`. It fails if handover exceeds 120 seconds (`--within`) or if any stable object's origin lacks `max-age <= 60`. On failure, purge the path in Cloudflare and inspect what omitted `cache-control`. Requires no credential (omitting dataset names enumerates all tables from the catalogue and requires `duckdb`).
6. **Trigger the lake check and refresh README row counts if needed.** `.github/workflows/lake.yml` runs weekly and on demand, never automatically on merge or publish:

   ```sh
   gh workflow run lake.yml
   arc lake row-counts --catalog https://openlake.meridian.online/catalog/open.ducklake --readme README.md --write
   ```

   Open a small follow-up pull request if a count moved past its stated rounding precision (`10K`, `0.2M`, `342K`, or exact integers).

A new Protocol ends with the same closing steps as `datasets/fips`: `emit_descriptors` (`lake_descriptor@1`), `stamp_descriptor` (`parquet_export@1` with `descriptor`, `descriptor_out`, and `carry_created_from`), `validate_descriptor` (`frictionless_validate@1`), shared licence and label-agreement `check:` steps, `measure_published_rows` + `check_row_count_bound`, and `publish`. Add `dotenv: [.env]`, `.env.example`, and regenerate the Protocol README step table with `arc protocol readme --write`.

### Before the publish

Every publishing Protocol runs five pre-publish guards through `arc` operators and shared `contracts/` SQL checks before `publish` writes anything (except `datasets/unlocode`, which does not yet run `check_row_count_bound`):

- **Descriptor-to-data conformance and constraint ratchet (`datapackage_describe@1` + `ducklake_write@1`):** checks fields, types, constraints, primary keys, and foreign keys against the staged Parquet, refuses unused overrides (`ignored`), and tags curated constraints with `x-curated-constraints`. `stamp_descriptor` embeds the descriptor in the footer and records `bytes` and `hash`. Under `on_descriptor_change: fail`, `ducklake_write@1` refuses dropping a marked constraint against the lake's stored descriptor (`replaced`), activating per table once republished with marks.
- **Frictionless conformance (`validate_descriptor`, `frictionless_validate@1`):** validates each descriptor with `frictionless==5.19.0`, checked against `datasets/frictionless-rejections.json`.
- **Licence and notice policy (`check_inputs_licence` + `contracts/licence/*.sql`):** enforces non-empty named `licenses[]`, NonCommercial prose restrictions, valid `datasets/licence-notices.json`, and all required notice keys (`path`, `x-attribution`, `names_licence`, `copyright`, verbatim repetition in `description`, `x-changes`, `x-licence-text`).
- **Label agreement (`emit_descriptors` + `check_inputs_label_agreement` + `prepare_label_agreement` + `contracts/label_agreement/*.sql`):** `emit_descriptors` (`lake_descriptor@1`) reads the public catalogue without credentials, writing `build/published/<schema.table>.datapackage.json` and `build/lake_descriptors.json` (multi-table Protocols fetch `all:` on the first table). `check_inputs_label_agreement` overlays built descriptors onto the lake bundle via `datasets/registry.json`, `prepare.sql` computes shared views, and four checks enforce strict agreement against `datasets/label-agreement.json`.
- **Row-count bound (`measure_published_rows` + `contracts/row_count/within_bound.sql`):** counts rows of each table feeding `publish` and refuses moves beyond 10% from the newest successful run in `measure_history` (see [`contracts/README.md`](../contracts/README.md)).

Code-list Protocols also run `check_inputs_code_list` and `contracts/code_list/*.sql` (see [`docs/code-lists.md`](code-lists.md)).

**Table checks read the stamped Parquet that `publish` reads.** Contract checks, `finetype_validate@1`, and declared-join checks run on `build/<table>.parquet` rather than `build/stage/` so `arc lake check --protocols datasets` can substitute the served Parquet and rerun downstream checks without fetching upstream sources. Declared joins (`edgar_gleif`, `submissions`, `schedule_b`, `naics_2017_to_2022`) fetch the target table's readable copy via `http_fetch@1`, which `arc lake check` replaces with the copy it already downloaded. `poa` publishes both sides of its join and checks both built files directly.

Seven check categories stay outside `arc lake check`:

- **Run-built code-list membership checks** (`*_to_code_in_list`, `*_to_code_level`, `check_titles_code_in_list`, `check_titles_code_level` in `naics_2022_titles`, `naics_2017_to_2022`, and `schedule_b_2021_to_2022`), which check against freshly built issuer files (`check_naics_join` still checks `naics_2017_to_2022` against published `census/naics_2022`).
- **HCPCS staged data-licence checks** (`check_licence_*` on staged rows before `describe`; see [`docs/code-lists.md`](code-lists.md#when-a-source-carries-text-that-is-not-cleared)).
- **`postcodes_gb` excluded-row guard** (`check_no_excluded_rows` on staged rows; see [`docs/postcode-reference-data.md`](postcode-reference-data.md)).
- **`submissions` company-only guard** (`check_companies_only` on staged rows; see [`datasets/submissions/README.md`](../datasets/submissions/README.md)).
- **`edgar_gleif` `check_lei_mod97`**, which runs before export using its own model macro.
- **`check_row_count_bound`**, which requires local run history.
- **Unpublished overrides edits**, which take effect on the next publish (`describe` and `publish` enforce them then).

### Under `arc test`

Pull-request CI runs `arc test` with no network access across `contracts/`, all 27 tested dataset Protocols, and `analyses/naive_match_trap`:

- **Fixturing lake reads:** `emit_descriptors` is fixtured by output path (`testdata/published/<schema.table>.datapackage.json` and `testdata/lake_descriptors.json`), just like HTTP fetches.
- **Real stamp steps:** stamp steps always execute for real so downstream checks read actual `build/<table>.parquet` files.
- **Handling small-fixture FineType drift:** because FineType can infer different labels on tiny fixtures than on full tables, passing tests use one of three patterns:
  - Run `describe` live against the full bundle (`naics_2017_to_2022`, `schedule_b_2021_to_2022`, `zcta`).
  - Run `describe` live against an empty bundle (`testdata/lake_descriptors_none.json`) for table-build tests, paired with a pre-publish pass test using fixtured `testdata/described.json` against the full bundle (`edgar`, `gleif`, `naics`, `naics_2022_titles`, `ourairports`, `naturalearth`, `geoboundaries`, `icd_10_cm`, `imd_england`, `poa`, `postcodes_gb`, `poa_2021_outlines`, `submissions`, `wimd`, `zcta_2020_outlines`).
  - Fixture `describe` (`testdata/described.json` or `testdata/<table>.described.json`) against the full bundle where small fixtures cause label disagreement (`edgar_gleif`, `fips`, `hcpcs`, `ndc`, `unlocode`, `hts`, `schedule_b`, `soc_2018`, `soc_2020`; `soc_2020`'s fixture also makes FineType infer `code` as integer).
- **End-to-end refusal coverage:** `datasets/fips` exercises all three pre-publish gates end to end (`lake_descriptors_disagreeing.json`, `described_bad_frictionless.json`, `described_bad_licence.json`), `soc_2018` exercises multi-table label disagreement, and `contracts/tests.yaml` tests every shared SQL rule individually with pass and break cases.

### What a Protocol reads from outside its folder

Each dataset Protocol is self-contained inside its folder, with exactly two permitted external reads:

- **Meridian policy inputs:** shared `check:` SQL under `contracts/` and four policy files under `datasets/` (`registry.json`, `label-agreement.json`, `licence-notices.json`, `frictionless-rejections.json`). Copying a Protocol to run independently outside Meridian simply drops those policy checks.
- **Child Protocols invoked via `run_protocol@1`:** `schedule_b` invokes `../hts/outline`, and `naics_2017_to_2022` and `naics_2022_titles` invoke `../naics/code_list`. `arc` runs each child in an isolated workspace under `build/.arcform/subflows/` and refuses any child that reads outside its own folder.

Public open-lake URLs read over HTTPS count as ordinary network reads. CI's `protocol-tests` job copies each Protocol into an isolated scratch tree containing only its folder, `contracts/`, the four policy files, and any declared `shares` child folder, failing if any step reaches elsewhere.

### The lake check

`.github/workflows/lake.yml` runs `arc lake check` weekly and on manual dispatch (`gh workflow run lake.yml`) using the same `ARC_VERSION` as `descriptors.yml`. It never blocks pull requests or push runs on `main`.

`arc` downloads each readable copy once from origin (bypassing CDN cache) and verifies:

- **`verify`:** byte length and SHA-256 against the publishing Run log.
- **`footer` and `data`:** footer descriptor matches `meta.descriptors`, and rows match schema types, constraints, and keys.
- **`engine`:** Parquet `created_by` matches the publishing Run's DuckDB version.
- **`row_counts`:** `README.md` counts match at stated precision (exact integers match every digit; `K`, `M`, `B` suffixes round half-up to the stated decimals, so against `3,377,398` rows, `3.38M`, `3.4M`, and `3M` pass while `3.36M` fails).
- **`protocol_checks`:** downstream `check:` and `frictionless_validate@1` steps rerun on the served Parquet without fetching or publishing.

Run the commands directly:

```sh
arc lake check --catalog https://openlake.meridian.online/catalog/open.ducklake --protocols datasets --readme README.md
arc lake row-counts --catalog https://openlake.meridian.online/catalog/open.ducklake --readme README.md --write
arc object verify --catalog https://openlake.meridian.online/catalog/open.ducklake <url>
arc object trace --catalog https://openlake.meridian.online/catalog/open.ducklake <url>
```

See [arcform's `docs/LAKE_CHECK.md`](https://github.com/meridian-online/arcform/blob/main/docs/LAKE_CHECK.md) for the full reference.

Findings fall into three categories:

- **Drift (fails workflow, opens or updates `lake-drift` issue):** the lake contradicts itself (hash/byte mismatch, footer vs catalogue mismatch, wrong DuckDB engine, broken code-list contract, failed declared join, or unreadable check). The next green run closes the issue.
- **Main disagrees (green, logged to `lake-report` issue):** lake disagrees with a repository file that has not changed since publish (for example, a README count moved past rounding). Includes the `arc lake row-counts --write` command when counts move.
- **Awaiting publish (green, logged to `lake-report` issue):** repository file changed after the table's last publish, or table not yet published. Dates come from full `git log` history (per line for README counts; whole file for shared policy JSONs).

## Where a descriptor lives

No publishing Protocol commits `datapackage.json`. The open lake stores the canonical Data Package descriptor (demo Protocols under `examples/` keep committed descriptors because they publish nothing). Read any table's descriptor through four routes:

- **In DuckDB (`meta.descriptors` and `meta.fields`):**

  ```sql
  INSTALL ducklake;
  INSTALL httpfs;
  ATTACH 'ducklake:https://openlake.meridian.online/catalog/open.ducklake' AS meridian (READ_ONLY);

  SELECT descriptor
  FROM meridian.meta.descriptors
  WHERE table_name = 'census.fips';
  ```

- **In the Parquet footer** under key `datapackage.json`, via `arc object descriptor https://openlake.meridian.online/census/fips.parquet` or DuckDB's `parquet_kv_metadata`.
- **Through `arc` CLI** (no credential required):

  ```sh
  arc lake descriptor census.fips --catalog https://openlake.meridian.online/catalog/open.ducklake
  arc lake descriptor --all --catalog https://openlake.meridian.online/catalog/open.ducklake --out <file>
  ```

- **On meridian.online** at `https://meridian.online/datasets/<namespace>/<name>/datapackage.json`, generated from the lake at site deploy time:

  ```sh
  curl -O https://meridian.online/datasets/census/fips/datapackage.json
  ```

The catalogue and footer copies omit `created`, `bytes`, and `hash` because a Parquet file cannot embed its own byte length or digest. `lake_descriptor@1` and `arc lake descriptor` populate all three from the latest snapshot Run that uploaded the readable copy (`created` from snapshot commit time in UTC, `hash` from the Run log, and `bytes` verified via a one-byte ranged GET matching the logged size). `scripts/lake_catalogue.py` uses the same walk for the reference index; full content re-hashing runs in `arc lake check`.

### How a descriptor is built

Each publishing Protocol generates its descriptor from the staged Parquet rather than hand-editing JSON. `datapackage_describe@1` runs `finetype profile` to infer `type`, `format`, `x-finetype-label`, `x-finetype-confidence`, and observed constraints, overlays `descriptor.overrides.json`, and writes `build/stage/described.json`. `stamp_descriptor` (`parquet_export@1`) is the sole writer of `build/<table>.parquet` and `build/datapackage.json`, embedding the descriptor in the footer and measuring `bytes` and `hash`.

Columns with declared semantic types live in `nominations.finetype.json` (or `<table>.nominations.finetype.json`). Nominated fields carry `"x-finetype-nominated": true`, inherit the label's constraints unless overridden, and omit `x-finetype-confidence`. `datapackage_describe@1` refuses `type`, `x-finetype-label`, or `x-finetype-confidence` overrides on nominated columns and fails if `primaryKey` or `foreignKeys` names a missing column.

Structured cross-package relationships take three forms:

- **`x-joins` (package root):** general joins carrying `fields`, `reference`, `package`, `cardinality`, and `evidence`, used when left-hand values need not all exist in the target table (and for same-Run full-containment joins such as `abs/seifa_poa_2021` to `abs/poa_2021` and `census/naics_2017_to_2022` to `census/naics_2022`). `contracts/repo/` checks every `x-joins` entry's columns against both tables' overrides on every pull request.
- **Contract target links:** `x-meridian-title-index.codeList` on title indexes and `x-meridian-crosswalk.toCodeList` on crosswalks whose target edition is hosted (`census/schedule_b_2021_to_2022` omits `toCodeList`; see [`docs/code-lists.md`](code-lists.md)).
- **`schema.foreignKeys` with `x-package`:** currently used solely on `census/acs_zcta.zcta` -> `census/zcta_2020.zcta`. Other cross-table joins (such as `ons/postcodes_gb` to England and Wales deprivation indices, and outlines to base tables; see [`docs/postcode-reference-data.md`](postcode-reference-data.md)) are documented in descriptor prose.

### What `created` means

`created` records when the published Parquet file was produced. `stamp_descriptor` preserves the lake's existing `created` (`carry_created_from: build/published/<schema.table>.datapackage.json`) whenever the stamped file is byte-identical to what the lake already serves. Any change to rows or embedded descriptor metadata produces a new file and a new `created` timestamp.

### The address a join links to

Crosswalk `x-joins.joins[].package` links point to `https://meridian.online/datasets/<namespace>/<name>/datapackage.json` rather than git paths, because descriptors are no longer committed. Every live descriptor uses the website address; older test fixtures in `testdata/` retain the URLs captured when those fixtures were cut.

## Publishing decisions

Key architectural decisions recorded during the November 2026 cutover:

- **One open-lake catalogue from day one (2026-11-14):** SOC published directly into the rebased live catalogue rather than an interim catalogue so readers attach once.
- **Rehearsal under a test prefix before live writes (2026-11-14):** `arc lake rebase` and both SOC publishes were rehearsed under `lake-test/`, verified including an idempotent rerun and uptime monitor check, and cleaned up before touching `catalog/open.ducklake`.
- **No committed `datapackage.json` for publishing Protocols (2026-11-17):** keeping descriptors in both git and the lake broke pull requests whenever another dataset republished or edge caches lagged. The lake is now the single source of truth, emitted on demand as standard Data Package JSON.
- **Pull-request CI checks only what the branch can break (2026-11-17 to 2026-11-18):** cross-repo and live-lake comparisons run on schedule in `lake.yml` as drift reports (`lake-report`), failing only on reader-visible lake drift (`lake-drift`).
- **Website serves descriptors at `/datasets/<namespace>/<name>/datapackage.json` (2026-11-17):** built from the lake at deploy time so readers can fetch standard descriptors from Meridian's own domain without attaching DuckLake or cloning the repository.
- **Descriptor diff lives inside `ducklake_write@1` (2026-11-17):** `on_descriptor_change: fail` checks inference drift alongside schema change checks inside `publish` rather than as an external script.
- **`library/edgar_lei` remains a published dataset (2026-10-10):** keeps its stable URL, catalogue table, and compatibility views alongside serving as a reference Protocol.

## Cutover and dataset publish history

The records below document the November 2026 cutover from the previous external publish pipeline to `ducklake_write@1` and the first publishes of each dataset. Earlier notes about committed descriptors and two-PR migrations are historical only; current work follows [From a branch to the lake](#from-a-branch-to-the-lake).

### The cutover of 2026-11-14

Before 2026-11-14, an external publish pipeline uploaded files, rebuilt the catalogue with a local data path, updated the legacy lake manifest, and garbage-collected old versions. Because DuckLake cannot change a catalogue's data path in place, the cutover proceeded in four steps:

1. **External pipeline frozen:** the external publish and version-collection scripts were disabled so nothing overwrote `arc`-managed files, and the uptime monitor moved to DuckDB 2.0.
2. **DuckDB 2.0 requirement announced:** website `ATTACH` snippets noted the DuckDB 2.0 requirement before the rebase.
3. **Catalogue rebased onto HTTPS:** `arc lake rebase` rewrote the live catalogue's data path to `https://openlake.meridian.online/lake/` across the eight existing datasets and eight compatibility views, uploaded conditionally using `If-Match` on the S3 API ETag, and verified over HTTPS.
4. **First Protocol publishes (`soc_2018`, `soc_2020`):** committed snapshots 2 and 3 (six tables, descriptors in `meta.descriptors` / `meta.fields`, ONS attribution in UK table comments). Legacy flat files stayed frozen in place alongside compatibility views (`source.gleif`, `source.edgar`, `source.naics`, `crosswalk.edgar_gleif`).

### NDC

`datasets/ndc` (`fda/ndc`) moved onto `ducklake_write@1` on 2026-11-15 in snapshot 4 (`+1,647 ~338,546 -1,339`, leaving 340,193 rows), moving its readable copy to `fda/ndc.parquet`. Three lessons from that first upsert shaped the current pipeline: schema stability (`on_schema_change: fail`, later paired with `check_row_count_bound`), nominating columns whose FineType inference shifted under DuckDB 2.0 (`depth`, `marketing_category`), and setting `cache-control: public, max-age=60` on readable copies (added in arcform PR 173 after headerless copies lingered at the Cloudflare edge for up to two hours).

### HCPCS

`datasets/hcpcs` (`cms/hcpcs`) moved on 2026-11-15 in snapshot 5 over the unchanged October 2026 file (`2026-10/2026-09-23`), populating `meta` and moving its readable copy to `cms/hcpcs.parquet` on DuckDB 2.0 with no label nominations needed.

### HTS

`datasets/hts` (`usitc/hts`) moved on 2026-11-15 in snapshot 6 (`2026HTSRev22` to `2026HTSRev23`), updating all 42,036 rows (`release` changed; seven chapter 99 rows changed text). HTS later adopted the one-writer `build/stage/` layout and uncommitted descriptors.

### Schedule B

`datasets/schedule_b` (`census/schedule_b`) moved on 2026-11-15 in snapshot 7 (16,727 rows updated from `2026HTSRev22` to `2026HTSRev23` in `hts_release`), completing the migration of the original four code lists. Snapshot 8 (`+0 ~0 -0`) updated only the stored descriptor when FineType's `sitc` locale annotation varied across builds (`HR`, `IT`, `EN_US`); on 2026-12-23 under `arc 0.3.0`, six forced rebuilds produced identical SHA-256 digests with no `x-finetype-locale` on `sitc`.

### FIPS

`datasets/fips` (`census/fips`) was the first list built on `ducklake_write@1` from the start and the first merged before publishing (2026-11-16): snapshot 10 (`+3,301 ~0 -0`), followed by snapshot 11 (`+0 ~0 -0`) after nominating `description`, `description_full`, and `corpus` as `representation.text.plain_text` to match the other code lists. This prompted running strict label agreement inside every Protocol Run before merge.

### NAICS

`datasets/naics` (`census/naics_2022`) moved onto DuckDB 2.0 in snapshot 12 on 2026-11-16 (run `20261116-112113-34e8bd20`, `2,125` rows unchanged, `bytes` 349,871 to 349,873), then moved onto the ten-column code-list contract in snapshot 19 on 2026-11-18.

### OurAirports

`datasets/ourairports` (`library/ourairports`) published on 2026-11-16 in snapshot 13 (`+10,734 ~0 -0`, 917,037 bytes), after running strict label agreement pre-merge. Its `latitude_deg` and `longitude_deg` bounds led to adding numeric `minimum`/`maximum` evaluation to descriptor checks.

### NAICS concordance and index

`datasets/naics_2017_to_2022` (`census/naics_2017_to_2022`) published on 2026-11-17 in snapshot 17 (`+1,150 ~0 -0`, 41,203 bytes), and `datasets/naics_2022_titles` (`census/naics_2022_titles`) in snapshot 18 (`+20,373 ~0 -0`, 723,019 bytes).

### EDGAR

`datasets/edgar` (`sec/company_tickers_exchange`) moved onto DuckDB 2.0 on 2026-11-17 in snapshot 14 (run `20261116-235544-3146cab8`, `+106 ~70 -132`, 10,404 rows). Its README count is rounded to `10K` so routine daily SEC updates do not trigger README churn.

### GLEIF

`datasets/gleif` (`gleif/lei`) moved onto DuckDB 2.0 on 2026-11-17 in snapshot 15 (run `20261117-000353-143d8c90`, `+15,493 ~107,110 -0`, 3,495,364 rows). In the same move, its website typeahead token index moved from an external shell script into the Protocol's `search` and `export_search` steps, uploaded via `publish`'s `files:` list as a single 427 MB Parquet file at `gleif/lei/search.parquet` (16,750,254 rows in 818 20,000-row groups, `cache-control: public, max-age=60`, replacing the old 260 MB split parts).

### edgar_gleif

`datasets/edgar_gleif` (`library/edgar_lei`) was the last existing dataset to move, publishing on 2026-11-17 in snapshot 16 (run `20261117-013652-1dc191a8`, `as_of=2026-11-17`, `+1,401 ~211,632 -687`, 213,033 rows) after EDGAR and GLEIF republished, re-running Splink resolution over ~100 million candidate pairs in six minutes (GLEIF join 213,033/213,033; EDGAR join 6,357/189,204). Compatibility views `crosswalk.edgar_gleif` and `main.edgar_gleif` continued reading through unchanged.

### Natural Earth

`datasets/naturalearth` was the first Protocol to read shapefiles with DuckDB's core `spatial` extension and publish GeoJSON text outlines:

- **`countries_110m` and `country_names`:** every country gets an `iso_a3` key (using Natural Earth's `ADM0_A3` for `CYN`, `SOL`, `KOS` where ISO has none); name keys resolve by source rank (Meridian aliases, codes/English names, other languages, `SOVEREIGNT`), dropping ties; both ISO columns nominate `geography.location.country_code`.
- **`countries_50m` (242 countries, ~1 MB):** same schema as 1:110m; territories sharing a sovereign's `ISO_A3_EH` (`AUS` on Indian Ocean Territories and Ashmore and Cartier Islands) take their `ADM0_A3` (`IOA`, `ATC`) with `NULL` `iso_a2`.
- **`countries_10m` (258 countries, ~6.6 MB) and `land_50m` (1,420 polygons):** same key rule covers 10 ISO-less places and 4 more shared-code territories; `countries_10m` raises the `geom` drift bound to 4,000,000 characters (Canada is 2,683,183); `land_50m` keys polygons by 1-based `land_id` under Natural Earth release `4.1.0`.
- **`states_provinces_10m` (4,596 divisions across 251 countries, ~16.4 MB):** keyed on `adm1_code` (60 ISO 3166-2 codes repeat across 155 rows; 189 rows carry Natural Earth placeholders, stored as `NULL` in `iso_3166_2`), joining to `countries_10m` on `iso_a3`. Longest outline (Nunavut) is ~1.5 million characters.
- **`country_names` expanded to 1:50m (3,875 to 5,330 keys):** reaches all 242 `countries_50m` rows; four newly tied keys dropped (`san martin`, `sao martinho`, `αγιος μαρτινος`, `टग`); published with a one-time `severity: warn` on `check_row_count_bound` for the 38% growth.

### UN/LOCODE

`datasets/unlocode` (`unece/unlocode`) first published on 2026-12-16 in snapshot 30 (run `20261216-081922-20c71530`, `+116,335 ~0 -0`, 5,104,169 bytes, `sha256:a43e0240dcebcade678715dccff3d25b02611c30ae135cc1845bb539117a1502`, DuckDB 2.0.1, FineType 0.6.69), creating the `unece` schema under `CC-BY-4.0`.

### geoBoundaries

`datasets/geoboundaries` (`geoboundaries/adm2_simplified`, `geoboundaries/adm3_simplified`) first published on 2026-12-16 in snapshot 39 (`+36,677` ADM2 divisions across 133 countries, ~81 MB; `+45,831` ADM3 divisions across 57 countries, ~47 MB; DuckDB 2.0.1, FineType 0.6.69). Only attribution-at-most licences are hosted (`licences.json` excludes ODbL, CC BY-SA, Singapore Open Data Licence v1.0, "Other - Direct Permission", and CGAZ). A SHA-256-pinned `uv@1` script (`scripts/fetch_boundaries.py`) verifies ~440 per-country files against geoBoundaries release 8.0's manifest. Keyed on `shape_id`, with a 16-million-character `geom` bound (simplified Nunavut is ~8 million).

### Schedule B obsolete-to-new

`datasets/schedule_b_2021_to_2022` (`census/schedule_b_2021_to_2022`) first published on 2026-12-11 in snapshot 23 (run `20261211-222449-287957e8`, `+3,043 ~0 -0`, 57,166 bytes, `sha256:dceab1215fd58bdbaf1051741304022a0b6eb102a3d981cf65ebac7b5effe700`, DuckDB 2.0.1, FineType 0.6.69).

### ZCTA and Postal Area outlines

`census/zcta_2020_outlines` and `abs/poa_2021_outlines` first published on 2026-12-22 in snapshots 42 (run `20261222-125533-28316208`, `+33,791`, 39,879,455 bytes, `sha256:5f3ea29141f5a35b5fccf1eeb97e0a9c2f6991fcb955907725badc9d636995f5`) and 43 (run `20261222-125723-07f1c488`, `+2,641`, 53,443,681 bytes, `sha256:ba9155c52d0186ef4e7e3d882661af6a213de25f96ad5f730f97d3fe232306d1`), with `x-finetype-version` 0.6.71 (all labels nominated) and 0.6.69 validation extension.

### Postcode reference tables

Published on 2026-12-22 (DuckDB 2.0.1, `finetype` 0.6.71 binary, 0.6.69 validation extension; `ons/postcodes_gb` verified free of `BT`, `GY`, `JE`, and `IM`):

| Snapshot | Run | Table | Rows | Bytes | SHA-256 of readable copy |
|---|---|---|---|---|---|
| 44 | `20261222-134758-226a2e40` | `census.zcta_2020` | 33,791 | 1,029,813 | `22db3e4c1044cf5313e2ac5904a4e8326fd3395f31472e83803dc8b5503fd190` |
| 44 | `20261222-134758-226a2e40` | `census.acs_zcta` | 33,772 | 1,683,830 | `2da95ca66ef111ea06a695a21b987360bf46ceca6e5ebb293117cfebe868e669` |
| 45 | `20261222-213216-38127630` | `mhclg.imd_england` | 33,755 | 3,219,071 | `525d03f83501cdbde0c0a8bc9611b9288cf71cb8f294555d38047eca06fd85ad` |
| 46 | `20261222-213332-00feab50` | `abs.poa_2021` | 2,641 | 43,506 | `6acab51d0be015573746ac7c583e65bc175cfeb7d683779c3ccda0826565b506` |
| 46 | `20261222-213332-00feab50` | `abs.seifa_poa_2021` | 2,641 | 385,414 | `f4426f1cbc7cf4522fee4496bd72684c00f26587c8f9e0ae28aa1c04aeaf74a1` |
| 47 | `20261222-213558-11924698` | `ons.postcodes_gb` | 2,655,278 | 55,437,374 | `c588495b8b2637b29adf1a85fe466a3945f265e2fd9f9cc33987f7d051ab98e3` |

### ICD-10-CM

`datasets/icd_10_cm` (`cdc/icd_10_cm`) first published on 2026-12-23 in snapshot 48 (run `20261223-203000-0b5b8050`, `+98,403 ~0 -0`, 3,932,734 bytes, `sha256:eea8f98c5099f7342bd2bf5f017572ef31c39bee5eee0851ba5d90c28b4d4a87`, DuckDB 2.0.1, FineType 0.6.69), creating the `cdc` schema. Note: an `arc` built from source must link a DuckDB library capable of loading extensions (`emit_descriptors` loads `ducklake`).

### SEC submissions

`datasets/submissions` (`sec/submissions`, see [`datasets/submissions/README.md`](../datasets/submissions/README.md)) first published on 2026-12-24 in snapshot 49 (run `20261223-234053-1b04bf80`, `+64,121 ~0 -0` from 998,452 SEC filers as of 2026-12-23, 1,981,106 bytes, `sha256:2b170a9e68da5ee703849e05bfa309a2c3dd776084f604f52f704c4631acc941`, DuckDB 2.0.1, `finetype` 0.6.72 binary, 0.6.69 validation extension).

### WIMD

`datasets/wimd` (`welsh_government/wimd`) first published on 2026-12-24 (UTC 2026-12-23) in snapshot 50 (run `20261223-235900-27af0ec0`, `+1,917 ~0 -0`, 127,271 bytes, `sha256:622de2a2df6d316f16e4a5b4c2d5489ea8a863dd93e992741cb5c438c7706f1d`, DuckDB 2.0.1, `finetype` 0.6.72 binary, 0.6.69 validation extension; all labels nominated; all 1,917 codes join to `ons/postcodes_gb.lsoa21_code`). Note: on macOS, an `arc` built with `cargo install` may require `DYLD_FALLBACK_LIBRARY_PATH` passed directly on the command line or via `/usr/bin/env` arguments because `/usr/bin` strips inherited `DYLD_*` variables.

## Current status

- **All open Protocols publish via `ducklake_write@1`:** every dataset publishes through `arc run --publish` on DuckDB 2.0, with `arc lake check` holding footers to their publishing engine.
- **Legacy lake manifest retired:** the website, lake check, `lake_descriptor@1`, `scripts/check_edge.py`, and uptime monitoring all read the DuckLake catalogue directly.
- **Lake checks run through `arc`:** `lake.yml` runs `arc lake check`; standalone object checks use `arc object verify`, `arc object trace`, and `arc object descriptor`.
