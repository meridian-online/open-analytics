-- Set up the code list contracts/titles/*.sql holds the index's codes to.
--
-- The code list is `naics`, built in this Run from Census's descriptions workbook by
-- census/naics_2022's own model, so the index is held to the codes of that list and
-- never to an earlier publish. It is a step apart from check_inputs_titles, so the rules
-- that read only the published index can run without the workbook.
CREATE OR REPLACE VIEW contract_code_list AS
SELECT code, level FROM naics;
