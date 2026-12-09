-- Set up what contracts/crosswalk/*.sql reads. Run by the `check_inputs` step, after
-- the export step has written build/stage/schedule_b_2021_to_2022.parquet.
--
-- The code list is `schedule_b_2022_codes`, Census's 2022 schedule read in this Run
-- (models/code_list.sql), so the crosswalk's 2022 codes are held to the codes of that
-- edition and never to census/schedule_b, which publishes the current year's. Census pairs
-- ten-digit codes, census/schedule_b's `commodity` level; the 2021 edition is not hosted,
-- so its codes are checked by their shape alone.
CREATE OR REPLACE VIEW contract_code_list AS
SELECT code, 'commodity' AS level FROM schedule_b_2022_codes;

CREATE OR REPLACE VIEW contract_crosswalk AS
SELECT * FROM read_parquet('build/stage/schedule_b_2021_to_2022.parquet');

CREATE OR REPLACE TABLE contract_crosswalk_shape AS
SELECT '^[0-9]{10}$' AS from_pattern, 'commodity' AS level;
