-- Measure coverage of the declared NAICS join on commodity rows against census/naics_2022.
WITH commodities AS (
  SELECT naics
  FROM read_parquet('build/stage/schedule_b.parquet')
  WHERE level = 'commodity'
),
naics_codes AS (
  SELECT DISTINCT code
  FROM read_parquet('build/naics_2022.parquet')
)
SELECT
  count(*) AS commodity_rows,
  count(*) FILTER (WHERE EXISTS (SELECT 1 FROM naics_codes n WHERE n.code = commodities.naics)) AS naics_matched
FROM commodities;
