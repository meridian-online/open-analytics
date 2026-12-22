-- Set up what contracts/titles/*.sql reads besides the code list, which
-- check_inputs_code_list.sql sets up. Run by the `check_inputs_titles` step, after the
-- stamp step has written build/naics_2022_titles.parquet. Census codes its index entries
-- to six-digit national industries.
CREATE OR REPLACE VIEW contract_titles AS
SELECT * FROM read_parquet('build/naics_2022_titles.parquet');

CREATE OR REPLACE TABLE contract_title_level AS SELECT 'national_industry' AS level;
