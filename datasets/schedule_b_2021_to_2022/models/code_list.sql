-- Stage Census's 2022 Schedule B: the ten-digit codes the crosswalk's new codes are held
-- to. Run by the `code_list` step; paths resolve from the Protocol directory.
--
-- census/schedule_b publishes the current year's schedule, so the 2022 edition is read
-- here from Census's own file for that year: econcord.txt in
-- https://www.census.gov/foreign-trade/schedules/b/2022/sbsdf.zip, which the zip dates
-- 2022-03-10, after the January changes took effect. (The same zip also holds an
-- exp-code.txt dated 2021-07-30, the 2021 schedule left in place, which is not read.)
--
-- The file is fixed width with CRLF line ends, one line per ten-digit code, the code in
-- characters 1 to 10. It is read as whole lines, as census/schedule_b's load.sql reads it,
-- so nothing in a description is taken for a delimiter or a quote.
--
-- Staging table: schedule_b_2022_codes(code), one row per code. Fails the run on a line
-- whose first ten characters are not ten digits, a repeated code, or an empty file.
CREATE OR REPLACE TABLE schedule_b_2022_codes AS
WITH lines AS (
  SELECT replace(u.line, chr(13), '') AS line
  FROM (SELECT string_split(content, chr(10)) AS lines FROM read_text('build/census/sbsdf/econcord.txt')) s,
       unnest(s.lines) AS u(line)
),
codes AS (
  SELECT
    CASE WHEN regexp_full_match(substr(line, 1, 10), '[0-9]{10}') THEN substr(line, 1, 10)
         ELSE error('Census 2022 schedule has a line that does not start with a ten-digit code: ' || line) END AS code
  FROM lines
  WHERE trim(line) <> ''
)
SELECT
  CASE WHEN count(*) OVER (PARTITION BY code) > 1
       THEN error('Census 2022 schedule lists a code twice: ' || code)
       ELSE code END AS code
FROM codes;

SELECT error('Census 2022 schedule has no codes')
WHERE NOT EXISTS (SELECT 1 FROM schedule_b_2022_codes);
