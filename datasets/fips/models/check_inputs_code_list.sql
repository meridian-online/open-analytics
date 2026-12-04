-- Set up what ../../contracts/code_list/*.sql reads for fips.
CREATE OR REPLACE VIEW contract_code_list AS
SELECT * FROM read_parquet('build/stage/fips.parquet');

CREATE OR REPLACE TABLE contract_code_list_levels AS
SELECT * FROM (VALUES ('state', 0), ('county', 1)) AS t(name, pos);
