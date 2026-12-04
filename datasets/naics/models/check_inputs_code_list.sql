-- Set up what ../../contracts/code_list/*.sql reads for naics.
CREATE OR REPLACE VIEW contract_code_list AS
SELECT * FROM read_parquet('build/stage/naics.parquet');

CREATE OR REPLACE TABLE contract_code_list_levels AS
SELECT * FROM (VALUES ('sector', 0), ('subsector', 1), ('industry_group', 2), ('naics_industry', 3), ('national_industry', 4)) AS t(name, pos);
