-- sec/submissions: one row per company that files with the U.S. Securities and Exchange
-- Commission, from its nightly bulk file of filers.
--
-- SEC's ZIP holds one JSON file per filer, CIK##########.json, and overflow files for long
-- filing histories, which extract_submissions leaves out. Only the filers the ZIP lists
-- are read (build/sec/members.json), so a file left in build/ by an earlier run is not.
--
-- COMPANIES ONLY. A person gets a CIK by filing, and SEC does not mark which filers are
-- people, so a filer is kept when all of these hold:
--
--   1. It has a SIC code other than 0000.
--   2. It acts as an issuer: it has a ticker, or SEC's issuer-transactions flag, or its
--      recent filings (`filings.recent`) hold a form outside `not_issuer_forms` below.
--      Those are the forms a person can file, and some an organisation files that do not
--      show it issuing securities. An amendment (/A) counts as its form.
--   3. It is not one of the filers SEC and filing agents made to test EDGAR.
--   4. Its name does not read as a person's. SEC writes a person as LAST FIRST M, but not
--      always with a middle initial, so the test is the other way round: a name is kept
--      only if a word after the first is a company word (company_words.csv), or the filer
--      has a ticker, or the name has been read and listed in companies_reviewed.csv. The
--      first word does not count because SEC writes a surname there, and BANK, BRANDS and
--      HOLDING are surnames. Any other name is left out, and so is a filer with none.
--
-- No row, name or CIK of a dropped filer is kept in a table: the source is read into
-- temporary tables. The names clause 4 dropped are written to build/names_to_review.csv,
-- on this machine only, for the person who runs the build to read. submissions_counts
-- holds the count dropped at each clause.
--
-- Street addresses, phone numbers and former names are not read: a small company's address
-- can be an officer's home, and a former name can be a person's.
--
-- `release` is the latest date the ZIP records on a filer's file: the night SEC built it.
--
-- The run fails on a ZIP that lists no filers, a filer with a ticker and no name, a CIK that
-- is missing, not a number or repeated, a file whose CIK is not the one it is named for, or
-- a SIC code that is not four digits.

CREATE OR REPLACE TEMP TABLE members AS
SELECT member, "date" AS member_date
FROM read_json('build/sec/members.json', columns = {'member': 'VARCHAR', 'date': 'DATE'});

SELECT CASE WHEN count(*) = 0 THEN error('SEC''s submissions ZIP lists no filers') ELSE 1 END
FROM members;

CREATE OR REPLACE TEMP TABLE filers AS
WITH src AS (
  SELECT parse_filename(filename) AS member, * EXCLUDE (filename)
  FROM read_json(
    'build/sec/filers/CIK*.json',
    filename = true,
    maximum_object_size = 33554432,
    columns = {
      'cik': 'VARCHAR', 'name': 'VARCHAR', 'entityType': 'VARCHAR',
      'sic': 'VARCHAR', 'sicDescription': 'VARCHAR', 'category': 'VARCHAR',
      'tickers': 'VARCHAR[]', 'exchanges': 'VARCHAR[]',
      'insiderTransactionForIssuerExists': 'BIGINT',
      'stateOfIncorporation': 'VARCHAR', 'stateOfIncorporationDescription': 'VARCHAR',
      'fiscalYearEnd': 'VARCHAR',
      'filings': 'STRUCT(recent STRUCT(form VARCHAR[], filingDate VARCHAR[]))'
    }
  )
  WHERE parse_filename(filename) IN (SELECT member FROM members)
)
SELECT
  CASE
    WHEN s.cik IS NULL OR NOT regexp_full_match(s.cik, '[0-9]+')
      THEN error('SEC filer whose CIK is not a number, in ' || member)
    WHEN lpad(s.cik, 10, '0') <> substr(member, 4, 10)
      THEN error('SEC filer whose CIK is not the one its file is named for: ' || member)
    WHEN nullif(trim(s."name"), '') IS NULL AND len(list_filter(coalesce(s.tickers, []), lambda t: coalesce(t, '') <> '')) > 0
      THEN error('SEC filer with a ticker and no name: ' || member)
    WHEN coalesce(s.sic, '') <> '' AND NOT regexp_full_match(s.sic, '[0-9]{4}')
      THEN error('SIC code is not four digits, in ' || member)
    ELSE CAST(s.cik AS BIGINT)
  END AS cik,
  -- SEC pads some names with runs of spaces before a suffix such as /FI.
  nullif(trim(regexp_replace(s."name", '\s+', ' ', 'g')), '') AS company_name,
  nullif(s.sic, '') AS sic,
  nullif(trim(s.sicDescription), '') AS sic_description,
  nullif(s.entityType, '') AS entity_type,
  s.category,
  list_filter(coalesce(s.tickers, []), lambda t: coalesce(t, '') <> '') AS tickers,
  list_filter(coalesce(s.exchanges, []), lambda e: coalesce(e, '') <> '') AS exchanges,
  coalesce(s.insiderTransactionForIssuerExists, 0) = 1 AS issuer_flag,
  nullif(upper(trim(s.stateOfIncorporation)), '') AS state_code,
  -- SEC writes a US state's code again as its text, in whichever case the code is in.
  CASE WHEN upper(trim(s.stateOfIncorporationDescription)) = upper(trim(s.stateOfIncorporation))
       THEN nullif(upper(trim(s.stateOfIncorporation)), '')
       ELSE nullif(trim(s.stateOfIncorporationDescription), '') END AS state_text,
  s.fiscalYearEnd AS fiscal_year_end,
  list_distinct(list_transform(coalesce(s.filings.recent.form, []),
                               lambda f: regexp_replace(f, '/A$', ''))) AS forms,
  TRY_CAST(list_max(s.filings.recent.filingDate) AS DATE) AS last_filing_date
FROM src s;

SELECT CASE WHEN count(*) <> count(DISTINCT cik) THEN error('SEC''s submissions repeat a CIK') ELSE 1 END
FROM filers;

SELECT CASE WHEN (SELECT count(*) FROM filers) <> (SELECT count(*) FROM members)
            THEN error('SEC filers read are not the filers the ZIP lists') ELSE 1 END;

CREATE OR REPLACE TEMP TABLE not_issuer_forms AS
SELECT unnest([
  '3', '4', '5', '144',
  'SC 13D', 'SC 13G', 'SCHEDULE 13D', 'SCHEDULE 13G', '13F-HR', '13F-NT',
  'SC TO-T', 'SC TO-C', 'SC 14D9',
  'ID', 'D', 'REGDEX', 'X-17A-5', 'TA-1', 'MA-I', 'U-12-IA', 'U-12-IB',
  'DFAN14A', 'DEFC14A', 'PREC14A', 'PRRN14A', 'DEFN14A', 'PREN14A', 'DFRN14A'
]) AS form;

CREATE OR REPLACE TEMP TABLE judged AS
WITH named AS (
  SELECT
    *,
    string_split(trim(regexp_replace(strip_accents(upper(company_name)), '[^A-Z0-9]+', ' ', 'g')), ' ')[2:]
      AS later_words
  FROM filers
),
words AS (
  SELECT list(word) AS company_words
  FROM read_csv('company_words.csv', header = true, all_varchar = true)
),
issuer_forms AS (
  SELECT list(form) AS not_issuer FROM not_issuer_forms
)
SELECT
  n.*,
  CASE
    WHEN n.sic IS NULL OR n.sic = '0000'
      THEN 'no_sic'
    WHEN len(n.tickers) = 0 AND NOT n.issuer_flag
         AND len(list_filter(n.forms, lambda f: NOT list_contains(i.not_issuer, f))) = 0
      THEN 'not_an_issuer'
    WHEN regexp_matches(n.company_name,
           '(?i)swat\s*c?n?test|smoketest|^gtest\d|\btest(ing)? (co|llc)( |$)|^form id test$|^test case\d|^change applicant name$|^company name one\b|^abcd co$|^fee tagging$|^glm-\d|^mactoon abs filer$')
      THEN 'edgar_test'
    WHEN n.company_name IS NULL
      THEN 'name_not_a_company'
    WHEN len(n.tickers) = 0
         AND NOT coalesce(list_has_any(n.later_words, w.company_words), false)
         AND v.cik IS NULL
      THEN 'name_not_a_company'
    ELSE 'kept'
  END AS verdict
FROM named n
CROSS JOIN words w
CROSS JOIN issuer_forms i
LEFT JOIN read_csv('companies_reviewed.csv', header = true,
                   columns = {'cik': 'BIGINT', 'company_name': 'VARCHAR'}) v
  ON v.cik = n.cik AND v.company_name = n.company_name;

CREATE OR REPLACE TABLE submissions_counts AS
SELECT
  count(*) AS filers,
  count(*) FILTER (WHERE verdict = 'no_sic') AS dropped_no_sic,
  count(*) FILTER (WHERE verdict = 'not_an_issuer') AS dropped_not_an_issuer,
  count(*) FILTER (WHERE verdict = 'edgar_test') AS dropped_edgar_test,
  count(*) FILTER (WHERE verdict = 'name_not_a_company') AS dropped_name_not_a_company,
  count(*) FILTER (WHERE verdict = 'kept') AS kept,
  count(*) FILTER (WHERE verdict = 'kept' AND len(tickers) > 0) AS kept_with_ticker
FROM judged;

COPY (
  SELECT cik, company_name, sic, forms
  FROM judged
  WHERE verdict = 'name_not_a_company'
  ORDER BY cik
) TO 'build/names_to_review.csv' (HEADER);

CREATE OR REPLACE TABLE submissions_out AS
WITH kept AS (
  SELECT * FROM judged WHERE verdict = 'kept'
),
-- SEC leaves the description off a few filers' codes; another filer's row has it.
sic_text AS (
  SELECT sic, mode(sic_description ORDER BY sic_description) AS sic_description
  FROM kept
  WHERE sic_description IS NOT NULL
  GROUP BY sic
)
SELECT
  k.cik,
  k.company_name,
  k.sic,
  coalesce(k.sic_description, t.sic_description) AS sic_description,
  nullif(array_to_string(k.tickers, ','), '') AS tickers,
  nullif(array_to_string(list_sort(list_distinct(k.exchanges)), ','), '') AS exchanges,
  k.entity_type,
  -- SEC joins a filer's categories with <br>, sometimes with an empty or repeated one.
  nullif(array_to_string(
    list_filter(string_split(k.category, '<br>'),
                lambda c, i: trim(c) <> '' AND list_position(string_split(k.category, '<br>'), c) = i),
    '; '), '') AS filer_category,
  k.state_code AS state_of_incorporation,
  k.state_text AS state_of_incorporation_description,
  -- MMDD, as SEC writes it; a value that is not a day of the year is left out.
  CASE WHEN regexp_full_match(k.fiscal_year_end, '[0-9]{4}')
            AND try_strptime('2000' || k.fiscal_year_end, '%Y%m%d') IS NOT NULL
       THEN k.fiscal_year_end END AS fiscal_year_end,
  k.last_filing_date,
  (SELECT max(member_date) FROM members)::VARCHAR AS release,
  lower(strip_accents(concat_ws(' ', k.company_name, nullif(array_to_string(k.tickers, ' '), ''), k.sic,
                                coalesce(k.sic_description, t.sic_description)))) AS corpus
FROM kept k
LEFT JOIN sic_text t USING (sic);
