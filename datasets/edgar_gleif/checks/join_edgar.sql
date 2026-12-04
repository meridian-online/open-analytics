-- Refuse a build where no CIK edge matches SEC EDGAR's company-ticker table.
WITH edges AS (
  SELECT key
  FROM read_parquet('build/stage/edgar_gleif.parquet')
  WHERE key_type = 'cik'
),
edgar_ciks AS (
  SELECT DISTINCT CAST(cik AS VARCHAR) AS cik
  FROM read_parquet('build/edgar.parquet')
),
counts AS (
  SELECT count(*) AS edgar_rows,
         count(*) FILTER (WHERE EXISTS (SELECT 1 FROM edgar_ciks e WHERE e.cik = edges.key)) AS edgar_matched
  FROM edges
)
SELECT edgar_rows, edgar_matched
FROM counts
WHERE edgar_rows = 0 OR edgar_matched = 0;
