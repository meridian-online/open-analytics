-- Refuse a build where no company's CIK, as text, matches a CIK key in library/edgar_lei.
WITH counts AS (
  SELECT count(*) AS submissions_rows,
         count(*) FILTER (WHERE EXISTS (
           SELECT 1 FROM read_parquet('build/edgar_gleif.parquet') g
           WHERE g.key_type = 'cik' AND g.key = CAST(s.cik AS VARCHAR)
         )) AS edgar_gleif_matched
  FROM read_parquet('build/submissions.parquet') s
)
SELECT submissions_rows, edgar_gleif_matched
FROM counts
WHERE edgar_gleif_matched = 0;
