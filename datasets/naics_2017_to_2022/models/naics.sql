-- The NAICS 2022 code list, as the code_list Protocol in ../naics/code_list built it from
-- the Census workbook this Run fetched (the `load_naics` step). The contract checks read
-- `code`, `level` and `title` from it.
CREATE OR REPLACE TABLE naics AS
SELECT * FROM read_parquet('build/naics_code_list.parquet');
