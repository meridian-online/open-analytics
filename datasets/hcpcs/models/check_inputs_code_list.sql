-- Set up what ../../contracts/code_list/*.sql reads for hcpcs.
CREATE OR REPLACE VIEW contract_code_list AS
SELECT * FROM read_parquet('build/stage/hcpcs.parquet');

CREATE OR REPLACE TABLE contract_code_list_levels AS
SELECT * FROM (VALUES ('code', 0)) AS t(name, pos);
