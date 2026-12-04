-- Refuse a build where no edge matches GLEIF's LEI register.
WITH edges AS (
  SELECT lei
  FROM read_parquet('build/stage/edgar_gleif.parquet')
),
gleif_leis AS (
  SELECT DISTINCT lei
  FROM read_parquet('build/gleif.parquet')
),
counts AS (
  SELECT count(*) AS gleif_rows,
         count(*) FILTER (WHERE EXISTS (SELECT 1 FROM gleif_leis g WHERE g.lei = edges.lei)) AS gleif_matched
  FROM edges
)
SELECT gleif_rows, gleif_matched
FROM counts
WHERE gleif_rows = 0 OR gleif_matched = 0;
