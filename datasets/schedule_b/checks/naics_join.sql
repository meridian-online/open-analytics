-- Refuse a build where no Schedule B commodity line matches census/naics_2022.
WITH commodities AS (
  SELECT naics
  FROM read_parquet('build/stage/schedule_b.parquet')
  WHERE level = 'commodity'
),
naics_codes AS (
  SELECT DISTINCT code
  FROM read_parquet('build/naics_2022.parquet')
),
counts AS (
  SELECT count(*) AS commodity_rows,
         count(*) FILTER (WHERE EXISTS (SELECT 1 FROM naics_codes n WHERE n.code = commodities.naics)) AS naics_matched
  FROM commodities
)
SELECT commodity_rows, naics_matched
FROM counts
WHERE commodity_rows = 0 OR naics_matched = 0;
