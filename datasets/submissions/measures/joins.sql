-- Measure coverage of the two declared joins: how many companies in the published file have
-- a row in the lake's copy of sec/company_tickers_exchange, and of library/edgar_lei.
SELECT
  count(*) AS submissions_rows,
  count(*) FILTER (WHERE EXISTS (
    SELECT 1 FROM read_parquet('build/edgar.parquet') e WHERE e.cik = s.cik
  )) AS edgar_matched,
  count(*) FILTER (WHERE EXISTS (
    SELECT 1 FROM read_parquet('build/edgar_gleif.parquet') g
    WHERE g.key_type = 'cik' AND g.key = CAST(s.cik AS VARCHAR)
  )) AS edgar_gleif_matched
FROM read_parquet('build/submissions.parquet') s;
