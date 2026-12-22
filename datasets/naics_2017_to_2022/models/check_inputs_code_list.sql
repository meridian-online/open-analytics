-- Set up the code list contracts/crosswalk/*.sql holds the crosswalk's 2022 codes to.
--
-- The code list is `naics`, built in this Run from Census's descriptions workbook by
-- census/naics_2022's own model, so the crosswalk's 2022 codes are held to the codes of
-- that list and never to an earlier publish. It is a step apart from
-- check_inputs_crosswalk, so the rules that read only the published crosswalk can run
-- without the workbook.
CREATE OR REPLACE VIEW contract_code_list AS
SELECT code, level FROM naics;
