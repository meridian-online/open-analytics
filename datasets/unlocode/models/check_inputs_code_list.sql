-- Set up what ../../contracts/code_list/*.sql reads for unlocode.
CREATE OR REPLACE VIEW contract_code_list AS
SELECT * FROM read_parquet('build/stage/unlocode.parquet');

CREATE OR REPLACE TABLE contract_code_list_levels AS
SELECT * FROM (VALUES ('country', 0), ('location', 1)) AS t(name, pos);
