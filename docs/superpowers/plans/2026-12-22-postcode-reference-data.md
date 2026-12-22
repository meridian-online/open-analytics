# Plan: postcode reference data

Implements `docs/superpowers/specs/2026-12-22-postcode-reference-data.md`. Read `docs/publishing.md` ("From a branch to the lake", "Before the publish", "Under `arc test`") and `docs/licence-notices.md` first.

## Ground rules for every task

- **No publish.** Run with `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY` and `R2_ACCOUNT_ID` unset and no `.env` in the folder. Never pass `--publish`.
- A Protocol reads nothing outside its folder but `contracts/` and the four policy files under `datasets/`.
- Models: a multi-table Protocol follows `datasets/naturalearth` (per-table `describe_<table>`, `emit_<table>`, `stamp_<table>`, `<table>.overrides.json`, `<table>.nominations.finetype.json`, `<table>.schema.finetype.json`); a single-table one follows `datasets/fips` less its code-list steps. Every Protocol ends as `datasets/fips` does: `emit_descriptors`, stamp, `validate_descriptor`, the licence checks, the label-agreement checks, `measure_published_rows` with `check_row_count_bound`, `publish`.
- Fetches send `User-Agent: "Meridian Protocol (open-analytics; research@meridian.online)"`.
- Fixtures are cut down from the real files, keep the source's member names and header, and stay under about 200 KB each. `testdata/README.md` says how each was cut.
- A new Protocol's table is not in the lake, so `testdata/lake_descriptors.json` is a copy of another Protocol's current one, and each new table gets a placeholder `testdata/published/<schema.table>.datapackage.json` naming its one resource with no `hash` or `created`, as `datasets/geoboundaries/testdata/` does. Every test fixtures both at their `build/` paths, since `arc test` refuses a fetching step with no fixture and a step with only some of its outputs fixtured.
- `datasets/label-agreement.json` is shared by all four Protocols, so tasks 1 to 4 do not edit it. A test's own row checks run after every Protocol step, so a test stopped at `check_label_agreement_open_differences` has checked no rows. Where a Protocol needs new reasons, tasks 1 to 4 prove their tests in a scratch tree laid out as the `protocol-tests` job lays it out (the Protocol's folder, `contracts/` and the four policy files), with the proposed reasons added to the scratch copy of `label-agreement.json`: every test passes there. The task reports those reasons, and task 5 commits them one Protocol at a time.
- The README's step list is generated: `python scripts/check_protocol_readme.py --write`.

## Tasks

Tasks 1 to 4 are independent of each other, up to the label-agreement reasons their pre-publish pass cases may need. Task 5 follows each of them and closes those. Task 6 follows 5. Task 7 is last.

### 1. `datasets/zcta`: `census/zcta_2020` and `census/acs_zcta`

Fetch the Gazetteer ZIP and the eleven ACS table files; `load.sql` builds both tables with the spec's refusals; export, describe, validate, stamp and check each table.

Verify: `cd datasets/zcta && arc test` passes every test (seconds to a few minutes, no network), in the repository or, where reasons are needed, in the scratch tree the ground rule describes.

### 2. `datasets/postcodes_gb`: `ons/postcodes_gb`

Fetch the ONSPD ZIP, extract the national CSV and the country, region and local authority lookup files, and build the table with the three guards against Northern Ireland and Crown Dependency rows.

Verify: `cd datasets/postcodes_gb && arc test` passes, including the pass case's check that no `BT`, `GY`, `JE` or `IM` row is in the output and the two guard refusals, in the repository or, where reasons are needed, in the scratch tree the ground rule describes.

### 3. `datasets/imd_england`: `mhclg/imd_england`

Fetch File 7 and build the table, reading columns by position against the expected header.

Verify: `cd datasets/imd_england && arc test` passes, in the repository or, where reasons are needed, in the scratch tree the ground rule describes.

### 4. `datasets/poa`: `abs/poa_2021` and `abs/seifa_poa_2021`

Fetch the allocation workbook and the SEIFA workbook (ABS answers 403 to an empty User-Agent), build both tables, and run the cross-checks between them.

Verify: `cd datasets/poa && arc test` passes, in the repository or, where reasons are needed, in the scratch tree the ground rule describes.

### 5. Register each Protocol

For each Protocol as it lands: its entries in `datasets/registry.json` (new `mhclg` and `abs` namespaces, schemas and reserved names; a fresh `uid` per table), its row in the `protocol-tests` matrix of `.github/workflows/descriptors.yml`, its addresses and catalogue rows in `README.md`, its name in the list in `docs/publishing.md` ("Under `arc test`"), its addresses in the Dataset dropdown of `.github/ISSUE_TEMPLATE/data-error.yml` (keeping "other / not sure"), and each reason `datasets/label-agreement.json` needs for its pre-publish pass case.

Verify: `arc test` in the Protocol's folder passes every test, with no label-agreement exception left (minutes); then, from the repository root (each a few seconds):

- `python scripts/test_registry.py`
- `python scripts/check_protocol_readme.py`
- `python scripts/test_manifest_one_writer.py`
- `python scripts/check_lambda_syntax.py`
- `python scripts/test_check_uv_digests.py`

### 6. Run each Protocol in full against its source

`arc run --force` in each folder with no credential and `FINETYPE_DUCKDB_EXT` set to the extension built for DuckDB 2.0. It fetches the real files (about 430 MB for ACS, 254 MB for ONSPD, 20 MB for ABS, 10 MB for MHCLG), runs every check and publishes into `build/lake/` only. Record each table's row count, and replace the spec's "about" counts in the README and the descriptors with the measured ones. Where finetype labels the full table differently from the fixture, nominate the label and refresh `testdata/*.described.json`.

Verify: each run ends green and prints that it published locally, naming the missing credential variables; `arc test` still passes in each folder.

### 7. Fold the spec into the docs

`docs/postcode-reference-data.md` takes the spec's decisions and their reasons, with a line for it in the README's list of guides; `docs/licence-notices.md` takes each source's lines and the Canada finding. Delete this plan and the spec.

Verify: the five commands of task 5, and `arc test` in each of the four folders.
