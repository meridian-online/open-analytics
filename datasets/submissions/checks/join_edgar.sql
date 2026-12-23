-- Refuse a build where no company's CIK matches sec/company_tickers_exchange.
WITH counts AS (
  SELECT count(*) AS submissions_rows,
         count(*) FILTER (WHERE EXISTS (
           SELECT 1 FROM read_parquet('build/edgar.parquet') e WHERE e.cik = s.cik
         )) AS edgar_matched
  FROM read_parquet('build/submissions.parquet') s
)
SELECT submissions_rows, edgar_matched
FROM counts
WHERE edgar_matched = 0;
