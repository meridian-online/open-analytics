-- Set up what ../../contracts/code_list/*.sql reads for icd_10_cm.
CREATE OR REPLACE VIEW contract_code_list AS
SELECT * FROM read_parquet('build/icd_10_cm.parquet');

CREATE OR REPLACE TABLE contract_code_list_levels AS
SELECT * FROM (VALUES
  ('category', 0), ('subdivision_1', 1), ('subdivision_2', 2),
  ('subdivision_3', 3), ('subdivision_4', 4)) AS t(name, pos);
