-- Set up what ../../contracts/code_list/*.sql reads for schedule_b.
CREATE OR REPLACE VIEW contract_code_list AS
SELECT * FROM read_parquet('build/stage/schedule_b.parquet');

CREATE OR REPLACE TABLE contract_code_list_levels AS
SELECT * FROM (VALUES
  ('chapter', 0), ('heading', 1), ('subheading', 2), ('commodity', 3)
) AS t(name, pos);
