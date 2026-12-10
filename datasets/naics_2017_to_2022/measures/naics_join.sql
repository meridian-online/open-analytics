-- Measure coverage of the declared join from to_code to census/naics_2022's code, against
-- the code list this Run builds from the same Census descriptions workbook.
SELECT
  count(*) AS crosswalk_rows,
  count(*) FILTER (WHERE EXISTS (SELECT 1 FROM naics n WHERE n.code = x.to_code)) AS naics_matched
FROM read_parquet('build/stage/naics_2017_to_2022.parquet') x;
