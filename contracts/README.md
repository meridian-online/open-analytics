# Contracts

Shared `check:` steps that code-list, title-index and edition-crosswalk Protocols run inside their arc Runs. Each rule is a single DuckDB SQL query in its own file that returns the rows breaking the rule (zero rows passes, any returned row fails the step and stops the Run before publishing). `contracts/arcform.yaml` and `contracts/tests.yaml` test every rule with `arc test` against small CSV fixtures and one deliberate `break:` per rule.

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
