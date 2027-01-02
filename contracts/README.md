# Contracts

Shared `check:` steps that Protocols run inside their arc Runs. Each rule is a single DuckDB SQL query in its own file that returns the rows breaking the rule (zero rows passes, any returned row fails the step and stops the Run before publishing). `contracts/arcform.yaml` and `contracts/tests.yaml` test every rule with `arc test` against small CSV fixtures and deliberate `break:` mutations per rule.

## `code_list/`: the hosted code-list contract

The calling Protocol's `models/check_inputs_code_list.sql` sets up a view `contract_code_list` over the code-list Parquet the publish step reads (`build/<table>.parquet`, written by the stamp step) and a table `contract_code_list_levels(name VARCHAR, pos INTEGER)` listing the level names at 0-based positions from the top of the ladder down. Ten single-rule check files enforce:

- `core_columns.sql`: the ten core columns (`code, code_display, level, depth, parent_code, description, description_full, release, text_source, corpus`) lead the table in order; extra columns may follow.
- `non_empty.sql`: at least one row.
- `code_unique.sql`: no repeated `code`.
- `required_not_null.sql`: no NULL `code`, `description` or `release`.
- `parent_present.sql`: every non-NULL `parent_code` names a `code` in the same table.
- `parent_null_below_top.sql`: only top-level rows (`pos = 0`) have a NULL `parent_code`.
- `depth_step.sql`: every child row's `depth` is its parent's `depth + 1`.
- `level_set.sql`: every row carries a non-NULL `level` declared in `contract_code_list_levels`.
- `level_depth.sql`: every row's `depth` equals its `level`'s `pos`.
- `single_release.sql`: at most one distinct non-NULL `release`.

## `titles/`: the job-title index contract

The calling Protocol sets up `contract_titles`, `contract_code_list` (with at least `code` and `level`), and `contract_title_level(level VARCHAR)` naming the level the issuer codes titles to. Eight single-rule check files enforce:

- `core_columns.sql`: the seven core columns (`entry_id, title, code, code_description, release, text_source, corpus`) lead the table in order; extra columns may follow.
- `non_empty.sql`: at least one row.
- `level_config.sql`: `contract_title_level` holds exactly one row with a non-NULL `level`.
- `entry_id_unique.sql`: no repeated `entry_id`.
- `required_not_null.sql`: no NULL `entry_id`, `title`, `code` or `release`.
- `code_in_list.sql`: every non-NULL `code` exists in `contract_code_list`.
- `code_level.sql`: every `code` sits at `contract_title_level.level`.
- `single_release.sql`: at most one distinct non-NULL `release`.

## `crosswalk/`: the edition crosswalk contract

The calling Protocol sets up `contract_crosswalk`, `contract_code_list`, and `contract_crosswalk_shape(from_pattern VARCHAR, level VARCHAR)`. Nine single-rule check files enforce:

- `core_columns.sql`: the seven core columns (`from_code, from_description, to_code, to_description, from_edition, to_edition, release`) lead the table in order; extra columns may follow.
- `non_empty.sql`: at least one row.
- `shape_config.sql`: `contract_crosswalk_shape` holds exactly one row with non-NULL `from_pattern` and `level`.
- `pair_unique.sql`: no repeated `(from_code, to_code)` pair.
- `required_not_null.sql`: no NULL `from_code`, `to_code`, `from_edition`, `to_edition` or `release`.
- `to_code_in_list.sql`: every non-NULL `to_code` exists in `contract_code_list`.
- `to_code_level.sql`: every `to_code` sits at `contract_crosswalk_shape.level`.
- `from_code_shape.sql`: every non-NULL `from_code` matches `contract_crosswalk_shape.from_pattern`.
- `single_release.sql`: at most one distinct non-NULL `release`.

## `licence/`: descriptor licence and notice policy (rules 9 and 10)

Every dataset Protocol's `models/check_inputs_licence.sql` sets up `contract_licence_descriptors(package VARCHAR, raw VARCHAR)` over its built descriptor(s) and `contract_licence_notices(raw VARCHAR)` over `datasets/licence-notices.json`. Four single-rule check files enforce:

- `identifier.sql`: every built descriptor is a JSON object with a non-empty `licenses` array of objects, each carrying a non-empty string `name` (record `notspecified` when the source asserts no licence).
- `noncommercial_restriction.sql`: any licence identifier carrying a NonCommercial clause (`NC`, `NonCommercial`, `Non-Commercial`, `non commercial`) has at least one sentence in package `description` pairing a commercial-use word with a restriction word.
- `notices_table.sql`: `datasets/licence-notices.json` is a valid non-empty JSON object carrying only known keys (`clause`, `path`, `names_licence`, `text_marker` as non-empty text; `attribution`, `copyright`, `changes` as booleans) and a non-empty `clause`.
- `notice.sql`: every licence entry names an identifier listed in `datasets/licence-notices.json` and carries every notice its entry requires (`path`, `x-attribution` with optional `names_licence` / `copyright` and verbatim repetition in `description`, `x-changes`, and `x-licence-text` carrying `text_marker`).

## `label_agreement/`: cross-package label agreement

Each Protocol's `models/check_inputs_label_agreement.sql` sets up `contract_label_involving(package VARCHAR)` naming its own packages, `contract_label_packages(package VARCHAR, raw VARCHAR)` overlaying its built descriptors onto `build/lake_descriptors.json` via `datasets/registry.json` (a single-table Protocol's `build/datapackage.json` is the package named by its slug, and each `build/<table>.datapackage.json` of a multi-table Protocol the package named by its table, as the lake's tables are mapped too), and `contract_label_agreement(raw VARCHAR)` over `datasets/label-agreement.json`. `prepare.sql` then derives the shared `contract_label_differences` and `contract_label_reasons` views once, and four single-rule check files enforce:

- `inputs_valid.sql`: non-empty package set, valid descriptor structure with unique field names per package, and valid `reasons` / `corrections` schema (with `key` / `key[name=value]` pointers and no index form).
- `open_differences.sql`: strict mode scoped to `contract_label_involving` — every concept difference (fields sharing `x-finetype-label`, excluding NULL and `unknown`, differing on `type`, `format`, or `constraints.*`) and every field-name difference across packages (differing on `x-finetype-label`) in `contract_label_differences` must be closed by an exact or awaiting pinned reason in `contract_label_reasons`.
- `stale_reasons.sql`: every non-awaiting reason in `contract_label_reasons` involving `contract_label_involving` must match a current difference in `contract_label_differences` at its exact pinned values, with each difference consuming at most one reason.
- `corrections.sql`: every correction naming a package in `contract_label_involving` resolves its pointer and stays live (`declared`), failing when the target is missing, moved, or landed.

## `row_count/`: the row-count bound before a publish

Every publishing Protocol except `datasets/unlocode` runs two steps just before `publish` (`datasets/unlocode` does not yet run the row-count bound). `measure_published_rows` (`measures/published_rows.sql`) counts the rows of each table the publish step's Parquet is exported from (the `input:` of the stamp that writes it), one column per published table named by the table with its `.` as `_` (`fda_ndc`, `naturalearth_countries_50m`), so arc records `measure_published_rows.<column>` in the run record. `within_bound.sql` then compares each of those with the same measure from the newest successful run in `measure_history`, and fails the run when the count moved more than 10% either way. `contracts/arcform.yaml` measures the fixture code list in place of a published Parquet, and `contracts/tests.yaml` proves the bound with history CSVs standing in for earlier runs: equal and within-10% counts pass, the newest run is the one compared, and a 3-row fixture against a previous count of 4 (a quarter drop) and a fixture broken to gain a third of its rows are refused.

What the bound compares against, and when it has nothing to compare:

- **History is the run records in the Protocol's `build/.arcform/runs/`**, as arc keeps them: successful runs only, with the same parameters as this run, the newest 30. The hosted runner restores up to 100 published records before a run. A checkout with no earlier records, such as a fresh clone, has an empty history, and the bound passes without comparing.
- **A parameter that changes on every run empties the history.** `edgar_gleif` takes a new `as_of` each run, so its bound has nothing to compare until arc can compare runs across a parameter. `schedule_b`'s `year` moves once a year, so the first run of a new year passes and later runs compare with it.
- **A last count of 0 is not a baseline**, so a table first filled after an empty run passes.
- **A refused run is not a baseline.** History holds only successful runs, so a refused count is compared with the last good one again on the next run.

**Accepting a real move.** When a count moved past the bound for a reason a person has checked, such as a new edition or an upstream that grew, set the Protocol's `check_row_count_bound` step to `severity: warn` in a pull request, publish from `main`, then take the line out in a second pull request. The warned run succeeds, so it becomes the baseline the next run is compared with, and its run record counts the warning in `run.checks`.

## `repo/`: repository-level policy checks

`contracts/repo/` is a Protocol of its own that runs repository-wide SQL checks across `datasets/registry.json`, every shipped Protocol manifest and overrides file, every committed `examples/*/datapackage.json`, every Protocol's `testdata/lake_descriptors.json`, and every shipped `.sql` file under `datasets/`, `contracts/`, `examples/` and `analyses/`. Run `arc run --force` in `contracts/repo/` to check the real repository, and `arc test` to exercise every rule against small fixtures and one deliberate `break:` mutation per rule:

- `checks/registry_structure.sql`: top-level `datasets/registry.json` structure, UID uniqueness, unique `reserved` list, every schema and namespace in `reserved`, namespace `kind` / `claimed` / `issuer` rules, and public-repository hygiene.
- `checks/registry_addresses.sql`: `<namespace>/<name>` address format, namespace membership, address uniqueness, and `<schema>.<name>` alias schema and reservation rules.
- `checks/registry_lifecycle.sql`: allowed entry keys, lifecycle `status` values, required and disallowed lifecycle fields, `YYYY-MM-DD` date validity, 90-day notice and 365-day snapshot windows, and valid `successor` addresses.
- `checks/protocol_names.sql`: every Protocol manifest named in `datasets/registry.json` exists and declares a `name:` matching its dataset address (or shared namespace for a multi-table Protocol).
- `checks/protocol_dependents.sql`: every registry entry's `dependents` matches the exact set of other Protocols in the repository that read its published dataset or declare a join to it.
- `checks/join_links.sql`: every `x-joins` entry under `datasets/*/*overrides.json` points to a published table's `meridian.online` descriptor address, names the right `reference.resource`, and names columns present in both tables' overrides files.
- `../licence/identifier.sql` and `../licence/noncommercial_restriction.sql`: reused directly over every committed `examples/*/datapackage.json`.
- `checks/lake_fixtures_agree.sql`: every `datasets/*/testdata/lake_descriptors.json` copy hashes to the same SHA-256.
- `checks/lambda_syntax.sql`: every root (`datasets`, `contracts`, `examples`, `analyses`) holds shipped `.sql` files and none sets, resets or pragmas DuckDB's deprecated `lambda_syntax` option (after blanking comments and string literals, and skipping `build/` directories).
