-- ICD-10-CM: one row per category, subdivision and billable code, from the release files
-- of CDC's National Center for Health Statistics (NCHS).
--
-- Three NCHS files are read, all of one fiscal year:
--   * the order file (icd10cm-order-<year>.txt), the source of every row: a five-digit
--     order number, the code without its dot, 1 for a code valid on HIPAA transactions
--     or 0 for a header, a short description and a long one, at the fixed positions
--     NCHS's icd10OrderFiles.pdf gives;
--   * the codes file (icd10cm-codes-<year>.txt), the billable codes and their long
--     descriptions alone. No value comes from it: the run fails unless it holds exactly
--     the order file's billable codes with the same text, so a cut-off file is refused;
--   * the tabular list (icd10cm-tabular_-<year>.xml), for the chapter and block NCHS
--     files each three-character category under, and their titles.
--
-- A code's second character is a digit in all but two categories, QA0 (which NCHS added
-- for fiscal year 2026) and QA1 (2027), so a letter is admitted there.
--
-- Codes and descriptions are NCHS's, unchanged. The ladder is Meridian's reading of the
-- codes: a row's parent is the longest code in the file that begins it. NCHS pads a
-- short code with X before a seventh character (S0000XA is under S0000, T07XXXA under
-- T07) and lists no row for the padded forms, so a level is a position in the ladder and
-- not a code length: `category`, then `subdivision_1` to `subdivision_4`.
--
-- release is the fiscal year, from the order file's name, and the date NCHS's zip records
-- for it: `2027/2026-06-03`. The run fails if a file is missing or repeated, if the names
-- or the tabular list's <version> give different years, if a line does not hold the
-- layout, if order numbers do not run 1, 2, 3 in the file, if a code repeats, has no
-- category or sits deeper than the ladder, if a billable code has codes under it or a
-- header has none, and if the tabular list does not put every category in one block.

CREATE OR REPLACE TABLE icd_10_cm AS
WITH order_raw AS (
  SELECT line, filename
  FROM read_csv('build/nchs/codes/*/icd10cm-order-*.txt',
                columns = {'line': 'VARCHAR'}, delim = chr(1), quote = '', escape = '',
                header = false, filename = true)
),
codes_raw AS (
  SELECT line, filename
  FROM read_csv('build/nchs/codes/*/icd10cm-codes-*.txt',
                columns = {'line': 'VARCHAR'}, delim = chr(1), quote = '', escape = '',
                header = false, filename = true)
),
tabular AS (
  SELECT content, filename FROM read_text('build/nchs/tabular/*/icd10cm-tabular*.xml')
),
file_counts AS (
  SELECT (SELECT count(DISTINCT filename) FROM order_raw) AS orders,
         (SELECT count(DISTINCT filename) FROM codes_raw) AS codes,
         (SELECT count(*) FROM tabular) AS tabulars
),
files AS (
  SELECT CASE WHEN orders <> 1 OR codes <> 1 OR tabulars <> 1
              THEN error('expected one NCHS order, codes and tabular file in build/nchs, found '
                         || orders || ', ' || codes || ' and ' || tabulars)
              ELSE (SELECT any_value(filename) FROM order_raw) END AS order_file,
         (SELECT any_value(filename) FROM codes_raw) AS codes_file,
         (SELECT any_value(content) FROM tabular) AS xml
  FROM file_counts
),
years AS (
  -- regexp_extract gives an empty string, not NULL, when nothing matches.
  SELECT regexp_extract(order_file, 'icd10cm-order-([0-9]{4})\.txt$', 1) AS order_year,
         regexp_extract(codes_file, 'icd10cm-codes-([0-9]{4})\.txt$', 1) AS codes_year,
         regexp_extract(xml, '<version>([0-9]{4})</version>', 1) AS tabular_year,
         regexp_extract(order_file, '[^/]+/[^/]+$') AS member
  FROM files
),
file_date AS (
  SELECT count(*) AS n, any_value(date) AS date
  FROM read_json('build/nchs_dates.json', columns = {member: 'VARCHAR', date: 'VARCHAR'}, format = 'array')
  WHERE member = (SELECT member FROM years)
),
release AS (
  SELECT CASE WHEN order_year = ''
              THEN error('NCHS order file name does not parse as icd10cm-order-<year>.txt: ' || member)
              WHEN codes_year <> order_year OR tabular_year <> order_year
              THEN error('NCHS files are of different years: order ' || order_year
                         || ', codes ' || codes_year || ', tabular ' || tabular_year)
              WHEN n <> 1 OR date IS NULL OR TRY_CAST(date AS DATE) IS NULL
                   OR NOT regexp_full_match(date, '[0-9]{4}-[0-9]{2}-[0-9]{2}')
              THEN error('build/nchs_dates.json holds no one ISO date for ' || member || ': '
                         || coalesce('"' || date || '"', 'null'))
              ELSE order_year || '/' || date END AS release
  FROM years CROSS JOIN file_date
),
checked_lines AS (
  SELECT CASE WHEN regexp_full_match(line,
                '[0-9]{5} [A-Z][0-9A-Z][0-9A-Z]([0-9A-Z]{4}|[0-9A-Z]{3} |[0-9A-Z]{2}  |[0-9A-Z]   |    ) [01] [^ ].{59} [^ ].*')
              THEN line
              ELSE error('NCHS order file line does not hold the layout: ' || line) END AS line
  FROM order_raw
),
entries AS (
  SELECT substr(line, 1, 5)::INTEGER AS order_number,
         rtrim(substr(line, 7, 7)) AS code,
         substr(line, 15, 1) = '1' AS billable,
         rtrim(substr(line, 17, 60)) AS short_description,
         substr(line, 78) AS description
  FROM checked_lines
),
numbering AS (
  SELECT count(*) AS n, count(DISTINCT order_number) AS numbers, min(order_number) AS lo,
         max(order_number) AS hi, count(DISTINCT code) AS codes
  FROM entries
),
billable_differences AS (
  -- Rows one file has and the other does not, or gives other text for.
  SELECT count(*) AS n, min(coalesce(o.code, c.code)) AS example
  FROM (SELECT code, description FROM entries WHERE billable) o
  FULL JOIN (SELECT rtrim(substr(line, 1, 7)) AS code, substr(line, 9) AS description
             FROM codes_raw) c ON c.code = o.code
  WHERE o.description IS DISTINCT FROM c.description
),
file_checks AS (
  SELECT CASE WHEN n.codes <> n.n
              THEN error('NCHS order file repeats a code: ' || n.n || ' lines, ' || n.codes || ' codes')
              WHEN n.lo <> 1 OR n.hi <> n.n OR n.numbers <> n.n
              THEN error('NCHS order numbers do not run from 1 to the line count: ' || n.n
                         || ' lines, numbers ' || n.lo || ' to ' || n.hi)
              WHEN d.n <> 0
              THEN error('NCHS order and codes files disagree on ' || d.n
                         || ' billable code(s), such as ' || d.example)
              ELSE true END AS ok
  FROM numbering n CROSS JOIN billable_differences d
),
ancestors AS (
  -- Every code in the file that begins this one, the row itself included.
  SELECT e.code, a.code AS ancestor, a.description
  FROM (SELECT code, unnest(generate_series(3, length(code))) AS len FROM entries) e
  JOIN entries a ON a.code = left(e.code, e.len)
),
ladder AS (
  SELECT code,
         count(*)::INTEGER - 1 AS depth,
         max(ancestor) FILTER (WHERE ancestor <> code) AS parent_code,
         min(ancestor) AS category_code,
         string_agg(description, ' › ' ORDER BY length(ancestor)) AS description_full
  FROM ancestors
  GROUP BY code
),
parents AS (
  SELECT DISTINCT parent_code AS code FROM ladder WHERE parent_code IS NOT NULL
),
chapters AS (
  SELECT unnest(regexp_extract_all(xml, '(?s)<chapter>.*?</chapter>')) AS body FROM files
),
blocks AS (
  SELECT regexp_extract(body, '<name>([0-9]+)</name>', 1)::INTEGER AS chapter,
         regexp_extract(body, '<desc>([^<]*)</desc>', 1) AS chapter_title,
         unnest(regexp_extract_all(body, '(?s)<section id=.*?</section>')) AS body
  FROM chapters
),
tabular_categories AS (
  -- Inside a block, a <name> of three characters is a category; a longer one has a dot.
  SELECT chapter, chapter_title,
         regexp_extract(body, '<section id="([^"]*)"', 1) AS block,
         regexp_extract(body, '<desc>([^<]*)</desc>', 1) AS block_title,
         unnest(regexp_extract_all(body, '<name>([A-Z][0-9A-Z][0-9A-Z])</name>', 1)) AS category_code
  FROM blocks
),
category_blocks AS (
  SELECT category_code, count(*) AS n, any_value(chapter) AS chapter,
         any_value(chapter_title) AS chapter_title, any_value(block) AS block,
         any_value(block_title) AS block_title
  FROM tabular_categories
  GROUP BY category_code
),
tabular_check AS (
  SELECT CASE WHEN count(*) <> 0
              THEN error('NCHS tabular list and order file do not agree on ' || count(*)
                         || ' category(ies), such as '
                         || min(coalesce(o.code, t.category_code)))
              ELSE true END AS ok
  FROM (SELECT code FROM entries WHERE length(code) = 3) o
  FULL JOIN category_blocks t ON t.category_code = o.code
  WHERE o.code IS NULL OR t.category_code IS NULL OR t.n <> 1
     -- An entity left undecoded would publish a title NCHS does not print.
     OR t.block = '' OR t.block_title = '' OR t.chapter_title = ''
     OR contains(t.block_title, '&') OR contains(t.chapter_title, '&')
)
SELECT
  e.code,
  CASE WHEN length(e.code) = 3 THEN e.code
       ELSE left(e.code, 3) || '.' || substr(e.code, 4) END AS code_display,
  CASE WHEN length(l.category_code) <> 3
       THEN error('NCHS code has no three-character category in the order file: ' || e.code)
       WHEN l.depth > 4
       THEN error('NCHS code sits deeper than the ladder''s five levels: ' || e.code)
       WHEN e.billable AND p.code IS NOT NULL
       THEN error('NCHS billable code has codes under it: ' || e.code)
       WHEN NOT e.billable AND p.code IS NULL
       THEN error('NCHS header has no codes under it: ' || e.code)
       WHEN l.depth = 0 THEN 'category'
       ELSE 'subdivision_' || l.depth END AS level,
  l.depth,
  l.parent_code,
  e.description,
  l.description_full,
  r.release,
  'nchs' AS text_source,
  e.billable,
  e.short_description,
  e.order_number,
  l.category_code,
  b.chapter,
  b.chapter_title,
  b.block,
  b.block_title
FROM entries e
JOIN ladder l ON l.code = e.code
LEFT JOIN parents p ON p.code = e.code
LEFT JOIN category_blocks b ON b.category_code = l.category_code
CROSS JOIN release r
CROSS JOIN file_checks f
CROSS JOIN tabular_check t
WHERE f.ok AND t.ok;
