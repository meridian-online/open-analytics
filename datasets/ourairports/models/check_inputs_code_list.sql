-- Set up what ../../contracts/code_list/*.sql reads for ourairports.
CREATE OR REPLACE VIEW contract_code_list AS
SELECT * FROM read_parquet('build/stage/ourairports.parquet');

CREATE OR REPLACE TABLE contract_code_list_levels AS
SELECT * FROM (VALUES ('airport', 0)) AS t(name, pos);
