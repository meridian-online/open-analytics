-- Set up what contracts/crosswalk/*.sql reads besides the code list, which
-- check_inputs_code_list.sql sets up. Run by the `check_inputs_crosswalk` step, after the
-- stamp step has written build/schedule_b_2021_to_2022.parquet. Census pairs ten-digit
-- codes; the 2021 edition is not hosted, so its codes are checked by their shape alone.
CREATE OR REPLACE VIEW contract_crosswalk AS
SELECT * FROM read_parquet('build/schedule_b_2021_to_2022.parquet');

CREATE OR REPLACE TABLE contract_crosswalk_shape AS
SELECT '^[0-9]{10}$' AS from_pattern, 'commodity' AS level;
