-- Set up what ../../contracts/code_list/*.sql reads for ndc.
CREATE OR REPLACE VIEW contract_code_list AS
SELECT * FROM read_parquet('build/stage/ndc.parquet');

CREATE OR REPLACE TABLE contract_code_list_levels AS
SELECT * FROM (VALUES
  ('labeler', 0), ('product', 1), ('package', 2)
) AS t(name, pos);
