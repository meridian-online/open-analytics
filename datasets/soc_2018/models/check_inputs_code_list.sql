-- Set up the code list all three shared contracts read.
CREATE OR REPLACE VIEW contract_code_list AS
SELECT * FROM read_parquet('build/stage/soc_2018.parquet');

CREATE OR REPLACE TABLE contract_code_list_levels AS
SELECT * FROM (VALUES ('major', 0), ('minor', 1), ('broad', 2), ('detailed', 3)) AS t(name, pos);
