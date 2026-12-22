-- Set up what contracts/crosswalk/*.sql reads besides the code list, which
-- check_inputs_code_list.sql sets up. Run by the `check_inputs_crosswalk` step, after
-- the stamp step has written build/naics_2017_to_2022.parquet. Census pairs six-digit
-- national industries; the 2017 edition is not hosted, so its codes are checked by their
-- shape alone.
CREATE OR REPLACE VIEW contract_crosswalk AS
SELECT * FROM read_parquet('build/naics_2017_to_2022.parquet');

CREATE OR REPLACE TABLE contract_crosswalk_shape AS
SELECT '^[0-9]{6}$' AS from_pattern, 'national_industry' AS level;
