-- Stage Census's Schedule B 'obsolete to new' table. Run by the `load` step; paths
-- resolve from the Protocol directory.
--
-- Reads build/census/obsoletetonew.csv, which the `extract` step writes from Census's
-- PDF (scripts/obsolete_to_new.py): one record per printed line, `kind` saying which.
-- Measured on 2026-12-09, Census's January 2022 table is 37 pages printed 1 March 2022:
-- page 1 holds the two disclaimers and a legend of five footnotes, and pages 2 to 37 the
-- table, 1,348 lines under a column header repeated on each page. Each line is a retired
-- (obsolete) code or a new code, with Census's description, its units of quantity and,
-- on some lines, a footnote number.
--
-- Census lists the codes in groups: a run of retired codes followed by the run of new
-- codes Census relates them to. The 2022 table prints no blank line between groups, so a
-- group starts at a retired code printed after a new code, or at the first line. Census
-- does not say which new code in a group takes which part of a retired one, so the
-- crosswalk pairs every retired code of a group with every new code of it.
--
-- This Protocol is for one table, so its edition is fixed: the run fails unless every
-- page's heading says the changes take effect in January 2022. A heading's date printed
-- names the table's release.
--
-- Staging tables:
--   obsolete_to_new_release(release, effective, printed): one row, `2022-01/2022-03-01`.
--   obsolete_to_new_lines(seq, group_number, side, code, description, footnote, unit_1,
--     unit_2): one row per table line; `side` is `obsolete` or `new`, `footnote` the
--     legend's text for the line's number, `group_number` the group's place in the table.
--
-- Fails the run, each with an `error()` naming what it found, on:
--   - a page heading that is not Census's (date printed, title, effective month), pages
--     that disagree on it, or a table for another change than January 2022;
--   - no disclaimer saying the table is not an official publication, which the
--     descriptor repeats;
--   - a footnote number the legend gives twice;
--   - a column header that is neither the long-description table nor Census's repeat of
--     it with short descriptions (which 2026's table adds after it, and is not read);
--   - a table line with no code, a description, or units that do not account for every
--     word printed on it, a unit that is not one to three capitals or digits, or a
--     footnote the legend does not give;
--   - a first line that is a new code, or a group, the last included, with no new code.
CREATE OR REPLACE TEMP TABLE otn_raw AS
SELECT *
FROM read_csv('build/census/obsoletetonew.csv', header = true, quote = '"', escape = '"',
              columns = {kind: 'VARCHAR', page: 'INTEGER', seq: 'INTEGER', footnote: 'VARCHAR',
                         obsolete_code: 'VARCHAR', new_code: 'VARCHAR', description: 'VARCHAR',
                         uq1: 'VARCHAR', uq2: 'VARCHAR', text: 'VARCHAR'});

SELECT error('obsolete-to-new table has a record of unknown kind ' || coalesce(kind, 'NULL') || ': ' || coalesce(text, ''))
FROM otn_raw
WHERE kind IS NULL OR kind NOT IN ('heading', 'note', 'footnote', 'columns', 'row')
LIMIT 1;

-- ── Headings: one table, one change, one date printed ────────────────────────────────
-- 2022: "DATE PRINTED: MARCH 1, 2022 FINAL EXPORT SCHEDULE B CHANGES EFFECTIVE JANUARY
-- 2022 PAGE 2 OF 37"; 2026: "... EFFECTIVE JANUARY 1, 2026 PAGE 2 OF 5".
CREATE OR REPLACE TEMP TABLE otn_headings AS
WITH parsed AS (
  SELECT page, text,
    regexp_extract(text, '^DATE PRINTED: ([A-Z]+ [0-9]{1,2}, [0-9]{4}) (?:FINAL )?EXPORT SCHEDULE B CHANGES EFFECTIVE ([A-Z]+)(?: [0-9]{1,2},)? ([0-9]{4})(?: PAGE [0-9]+ OF [0-9]+)?$',
                   ['printed', 'month', 'year']) AS h
  FROM otn_raw
  WHERE kind = 'heading'
)
SELECT page,
  CASE WHEN nullif(h.printed, '') IS NULL
       THEN error('obsolete-to-new page ' || page || ' heading is not Census''s: ' || coalesce(text, 'NULL'))
       ELSE strptime(h.printed, '%B %d, %Y')::DATE END AS printed,
  h.month || ' ' || h.year AS effective,
  CASE WHEN h.month = 'JANUARY' THEN h.year || '-01' WHEN h.month = 'JULY' THEN h.year || '-07'
       ELSE error('obsolete-to-new page ' || page || ' heading names a change month Census does not use: ' || coalesce(h.month, 'NULL')) END AS effective_month
FROM parsed;

CREATE OR REPLACE TABLE obsolete_to_new_release AS
WITH one AS (
  SELECT count(DISTINCT (printed, effective)) AS n, min(printed) AS printed, min(effective) AS effective,
         min(effective_month) AS effective_month, count(*) AS pages
  FROM otn_headings
)
SELECT
  CASE WHEN pages = 0 THEN error('obsolete-to-new table has no pages')
       WHEN n > 1 THEN error('obsolete-to-new pages disagree on their heading: ' ||
                             (SELECT string_agg(DISTINCT effective || ' printed ' || printed, '; ') FROM otn_headings))
       WHEN effective IS DISTINCT FROM 'JANUARY 2022'
       THEN error('obsolete-to-new table is for the changes effective ' || coalesce(effective, 'NULL') || ', not JANUARY 2022')
       ELSE effective_month || '/' || strftime(printed, '%Y-%m-%d') END AS release,
  effective_month AS effective,
  printed
FROM one;

-- ── The disclaimer the descriptor repeats ────────────────────────────────────────────
-- Census wraps it over lines; the joined page-1 notes must carry its key sentence.
SELECT error('obsolete-to-new table no longer says it is not an official publication of the U.S. Census Bureau')
WHERE NOT EXISTS (
  SELECT 1 FROM (SELECT string_agg(text, ' ' ORDER BY seq NULLS LAST) AS notes FROM otn_raw WHERE kind = 'note')
  WHERE notes LIKE '%IS NOT AN OFFICIAL PUBLICATION OF THE U.S. CENSUS BUREAU%'
);

-- ── The footnote legend ──────────────────────────────────────────────────────────────
CREATE OR REPLACE TEMP TABLE otn_legend AS
SELECT
  CASE WHEN count(*) OVER (PARTITION BY footnote) > 1
       THEN error('obsolete-to-new footnote legend gives number ' || footnote || ' twice')
       ELSE footnote END AS footnote,
  trim(text) AS footnote_text
FROM otn_raw
WHERE kind = 'footnote';

-- ── Column headers: the long-description table, or the repeat that is not read ──────
CREATE OR REPLACE TEMP TABLE otn_pages AS
SELECT page,
  CASE WHEN text LIKE '%OBSOLETE%NEW%LONG DESCRIPTION%' THEN true
       WHEN text LIKE '%OBSOLETE%NEW%SHORT DESCRIPTION%' THEN false
       ELSE error('obsolete-to-new page ' || page || ' has a column header this Protocol does not read: ' || coalesce(text, 'NULL')) END AS is_table
FROM otn_raw
WHERE kind = 'columns';

SELECT error('obsolete-to-new table has no page with long descriptions')
WHERE NOT EXISTS (SELECT 1 FROM otn_pages WHERE is_table);

-- ── Table lines ──────────────────────────────────────────────────────────────────────
CREATE OR REPLACE TEMP TABLE otn_rows AS
SELECT r.*
FROM otn_raw r JOIN otn_pages p ON p.page = r.page AND p.is_table
WHERE r.kind = 'row';

CREATE OR REPLACE TEMP TABLE otn_checked AS
SELECT
  seq,
  CASE WHEN (obsolete_code IS NULL) = (new_code IS NULL)
       THEN error('obsolete-to-new line on page ' || page || ' has no code: ' || coalesce(text, 'NULL'))
       WHEN obsolete_code IS NOT NULL THEN 'obsolete' ELSE 'new' END AS side,
  coalesce(obsolete_code, new_code) AS code,
  CASE WHEN description IS NULL
       THEN error('obsolete-to-new line on page ' || page || ' has no description: ' || coalesce(text, 'NULL'))
       -- Every word on the line is the footnote, the code, the description or a unit,
       -- each once: a third unit, or a word the script put in two cells, fails here.
       WHEN concat_ws(' ', footnote, obsolete_code, new_code, description, uq1, uq2) IS DISTINCT FROM text
       THEN error('obsolete-to-new line on page ' || page || ' does not split into a code, a description and up to two units: ' || coalesce(text, 'NULL'))
       ELSE description END AS description,
  CASE WHEN footnote IS NULL THEN NULL
       WHEN NOT EXISTS (SELECT 1 FROM otn_legend l WHERE l.footnote = r.footnote)
       THEN error('obsolete-to-new line on page ' || page || ' has footnote ' || footnote || ', which the legend does not give: ' || coalesce(text, 'NULL'))
       ELSE (SELECT l.footnote_text FROM otn_legend l WHERE l.footnote = r.footnote) END AS footnote,
  CASE WHEN uq1 IS NULL OR regexp_full_match(uq1, '[A-Z0-9]{1,3}') THEN uq1
       ELSE error('obsolete-to-new line on page ' || page || ' has a unit of quantity that is not one to three capitals or digits: ' || uq1) END AS unit_1,
  CASE WHEN uq2 IS NULL OR regexp_full_match(uq2, '[A-Z0-9]{1,3}') THEN uq2
       ELSE error('obsolete-to-new line on page ' || page || ' has a unit of quantity that is not one to three capitals or digits: ' || uq2) END AS unit_2
FROM otn_rows r;

-- ── Groups ───────────────────────────────────────────────────────────────────────────
CREATE OR REPLACE TABLE obsolete_to_new_lines AS
WITH marked AS (
  SELECT *,
    CASE WHEN side = 'obsolete' AND coalesce(lag(side) OVER (ORDER BY seq), 'new') = 'new' THEN 1 ELSE 0 END AS starts
  FROM otn_checked
),
grouped AS (
  SELECT *, sum(starts) OVER (ORDER BY seq ROWS UNBOUNDED PRECEDING) AS group_number
  FROM marked
)
SELECT seq,
  CASE WHEN group_number = 0
       THEN error('obsolete-to-new table starts with a new code, which no retired code precedes: ' || code)
       WHEN count(*) FILTER (WHERE side = 'new') OVER (PARTITION BY group_number) = 0
       THEN error('obsolete-to-new group ' || group_number || ' has no new code: retired '
                  || string_agg(code, ', ') OVER (PARTITION BY group_number))
       ELSE group_number::INTEGER END AS group_number,
  side, code, description, footnote, unit_1, unit_2
FROM grouped;
