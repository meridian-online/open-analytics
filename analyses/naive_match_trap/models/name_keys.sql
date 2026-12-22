-- Each rule compares a looser reading of the name than the one before it:
--   1  the exact text
--   2  ignoring upper and lower case
--   3  ignoring accents and punctuation too, with letters of every script kept, so a
--      Chinese name holding "ABB" does not become "abb"
--   4  ignoring legal suffixes at the end too (Inc, Ltd, SA and the others listed below)
-- A rule only adds matches to the one before it, so an LEI record that shares no rule 4
-- key with a listed company matches nothing and is dropped here.
CREATE OR REPLACE TABLE name_keys AS
WITH names AS (
  SELECT 'company' AS side, CAST(cik AS VARCHAR) AS id, company_name AS name, NULL AS registration_status FROM listed_companies
  UNION ALL
  SELECT 'lei', lei, legal_name, registration_status FROM read_parquet('build/lei.parquet')
),
plain AS (
  SELECT *,
         trim(regexp_replace(regexp_replace(lower(strip_accents(name)),
           '[^\p{L}\p{N}\s]', '', 'g'), '\s+', ' ', 'g')) AS key_plain
  FROM names
),
keyed AS (
  SELECT side, id, name, registration_status,
         name AS key_exact,
         lower(name) AS key_case,
         key_plain,
         regexp_replace(key_plain,
           '( (inc|incorporated|corp|corporation|co|company|ltd|limited|llc|lp|plc|sa|nv|ag))+$', '') AS key_suffix
  FROM plain
)
SELECT * FROM keyed
WHERE side = 'company'
   OR key_suffix IN (SELECT key_suffix FROM keyed WHERE side = 'company' AND key_suffix <> '')
ORDER BY side, id;
