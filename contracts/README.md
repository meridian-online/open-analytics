# Contracts

Shared `check:` steps that Protocols run inside their arc Runs. Each rule is a single DuckDB SQL query in its own file that returns the rows breaking the rule (zero rows passes, any returned row fails the step and stops the Run before publishing). `contracts/arcform.yaml` and `contracts/tests.yaml` test every rule with `arc test` against small CSV fixtures and deliberate `break:` mutations per rule.

## `code_list/`: the hosted code-list contract

The calling Protocol's `models/check_inputs_code_list.sql` sets up a view `contract_code_list` over the exported code-list Parquet and a table `contract_code_list_levels(name VARCHAR, pos INTEGER)` listing the level names at 0-based positions from the top of the ladder down. Ten single-rule check files enforce:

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
