-- Measure coverage of the two declared x-joins (edgar CIKs and GLEIF LEIs)
-- against the staged build and the fetched upstream snapshots.
WITH edges AS (
  SELECT key_type, key, lei
  FROM read_parquet('build/stage/edgar_gleif.parquet')
),
edgar_ciks AS (
  SELECT DISTINCT CAST(cik AS VARCHAR) AS cik
  FROM read_parquet('build/edgar.parquet')
),
gleif_leis AS (
  SELECT DISTINCT lei
  FROM read_parquet('build/gleif.parquet')
)
SELECT
  count(*) FILTER (WHERE key_type = 'cik') AS edgar_rows,
  count(*) FILTER (
    WHERE key_type = 'cik'
      AND EXISTS (SELECT 1 FROM edgar_ciks e WHERE e.cik = edges.key)
  ) AS edgar_matched,
  count(*) AS gleif_rows,
  count(*) FILTER (
    WHERE EXISTS (SELECT 1 FROM gleif_leis g WHERE g.lei = edges.lei)
  ) AS gleif_matched
FROM edges;
