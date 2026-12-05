-- Set up what ../../contracts/code_list/*.sql reads for hts.
CREATE OR REPLACE VIEW contract_code_list AS
SELECT * FROM read_parquet('build/stage/hts.parquet');

CREATE OR REPLACE TABLE contract_code_list_levels AS
SELECT * FROM (VALUES
  ('chapter', 0), ('heading', 1), ('subheading', 2), ('tariff_line', 3), ('statistical_line', 4)
) AS t(name, pos);
