-- Load the contract test fixtures into the views and tables the shared checks read.
-- Uses read_csv with all_varchar = true (plus INTEGER on depth) so column types match
-- the Protocols' Parquet tables while preserving CSV column order for core_columns checks.
CREATE OR REPLACE VIEW contract_code_list AS
SELECT * FROM read_csv('build/code_list.csv', header = true, all_varchar = true, types = {'depth': 'INTEGER'});

CREATE OR REPLACE TABLE contract_code_list_levels AS
SELECT name::VARCHAR AS name, try_cast(pos AS INTEGER) AS pos
FROM read_csv('build/code_list_levels.csv', header = true, all_varchar = true);

CREATE OR REPLACE VIEW contract_titles AS
SELECT * FROM read_csv('build/titles.csv', header = true, all_varchar = true);

CREATE OR REPLACE TABLE contract_title_level AS
SELECT level::VARCHAR AS level
FROM read_csv('build/title_level.csv', header = true, all_varchar = true);

CREATE OR REPLACE VIEW contract_crosswalk AS
SELECT * FROM read_csv('build/crosswalk.csv', header = true, all_varchar = true);

CREATE OR REPLACE TABLE contract_crosswalk_shape AS
SELECT from_pattern::VARCHAR AS from_pattern, level::VARCHAR AS level
FROM read_csv('build/crosswalk_shape.csv', header = true, all_varchar = true);
