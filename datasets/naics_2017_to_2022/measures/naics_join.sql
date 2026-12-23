-- Measure coverage of the declared join from to_code to census/naics_2022's code, against
-- that table's readable copy as the open lake serves it.
SELECT
  count(*) AS crosswalk_rows,
  count(*) FILTER (WHERE EXISTS (
    SELECT 1 FROM read_parquet('build/naics_2022.parquet') n WHERE n.code = x.to_code
  )) AS naics_matched
FROM read_parquet('build/naics_2017_to_2022.parquet') x;
