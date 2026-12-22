-- Set up the code list contracts/crosswalk/*.sql holds the crosswalk's 2022 codes to.
--
-- The code list is `schedule_b_2022_codes`, Census's 2022 schedule read in this Run
-- (models/code_list.sql), so the crosswalk's 2022 codes are held to the codes of that
-- edition and never to census/schedule_b, which publishes the current year's. Census pairs
-- ten-digit codes, census/schedule_b's `commodity` level. It is a step apart from
-- check_inputs_crosswalk, so the rules that read only the published crosswalk can run
-- without the schedule.
CREATE OR REPLACE VIEW contract_code_list AS
SELECT code, 'commodity' AS level FROM schedule_b_2022_codes;
