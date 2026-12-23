-- Rows of the exported Parquet that the company-only rule should have left out: no SIC
-- code, or a name with no company word, no ticker and no entry in companies_reviewed.csv.
-- models/load.sql applies the rule to SEC's file; this reads the file that is described,
-- stamped and published. It returns the CIK and not the name, since a run's log is kept.
WITH rows_read AS (
  SELECT
    cik, company_name, sic, tickers,
    list_filter(
      string_split(regexp_replace(strip_accents(upper(company_name)), '[^A-Z0-9]+', ' ', 'g'), ' '),
      lambda word: word <> ''
    ) AS name_words
  FROM read_parquet('build/stage/submissions.parquet')
)
SELECT cik
FROM rows_read r
WHERE sic IS NULL
   OR sic = '0000'
   OR (tickers IS NULL
       AND len(name_words) > 1
       AND NOT list_has_any(name_words, (SELECT list(word) FROM read_csv('company_words.csv', header = true, all_varchar = true)))
       AND NOT EXISTS (
         SELECT 1
         FROM read_csv('companies_reviewed.csv', header = true, columns = {'cik': 'BIGINT', 'company_name': 'VARCHAR'}) v
         WHERE v.cik = r.cik AND v.company_name = r.company_name));
