-- Set up the code list all three shared contracts read.
CREATE OR REPLACE VIEW contract_code_list AS
SELECT * FROM read_parquet('build/stage/soc_2020.parquet');

CREATE OR REPLACE TABLE contract_code_list_levels AS
SELECT * FROM (VALUES ('major', 0), ('sub_major', 1), ('minor', 2), ('unit', 3)) AS t(name, pos);
