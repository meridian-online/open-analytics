-- Rows of the exported Parquet that two clauses of the company-only rule should have left
-- out: no SIC code, or a name with no company word after the first, no ticker and no entry in
-- companies_reviewed.csv. models/load.sql applies the whole rule to SEC's file; this reads
-- the file that is described, stamped and published, which holds neither the forms nor the
-- issuer flag, so it cannot test the issuer clause. A missing name, or an empty word list,
-- fails. It returns the CIK and not the name, since a run's log is kept.
WITH rows_read AS (
  SELECT
    cik, company_name, sic, tickers,
    string_split(trim(regexp_replace(strip_accents(upper(company_name)), '[^A-Z0-9]+', ' ', 'g')), ' ')[2:]
      AS later_words
  FROM read_parquet('build/stage/submissions.parquet')
)
SELECT cik
FROM rows_read r
WHERE sic IS NULL
   OR sic = '0000'
   OR nullif(trim(company_name), '') IS NULL
   OR (tickers IS NULL
       AND NOT coalesce(list_has_any(later_words, (SELECT list(word) FROM read_csv('company_words.csv', header = true, all_varchar = true))), false)
       AND NOT EXISTS (
         SELECT 1
         FROM read_csv('companies_reviewed.csv', header = true, columns = {'cik': 'BIGINT', 'company_name': 'VARCHAR'}) v
         WHERE v.cik = r.cik AND v.company_name = r.company_name));
