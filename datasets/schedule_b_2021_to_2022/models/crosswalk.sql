-- Build the `census/schedule_b_2021_to_2022` edition crosswalk from
-- `obsolete_to_new_lines` and `obsolete_to_new_release` (load.sql). Run by the
-- `crosswalk` step.
--
-- One row per retired code and new code of the same group of Census's table: Census
-- relates each group's retired codes to its new codes and says no more, so every pair in
-- a group is a row, and `group_number` says which group, so a reader can tell a group of
-- one retired and one new code from a pair taken out of a larger group. Census's
-- descriptions, footnotes and units are carried for each side as printed.
--
-- One pairing Census prints is left out, by name: 2844400020 is printed as a new code
-- (its unit of quantity changing, footnote 4) and, in the next group, as a retired code
-- split into 2844420000 and 2844430020, and Census's 2022 schedule does not list it. The
-- crosswalk keeps the split and drops the pairing of 2844400020 with itself, since its
-- new side is not a 2022 code and the contract holds every new code to that schedule.
-- The run fails if the code is in the 2022 schedule or no longer printed as a new code,
-- so the exception cannot outlive the reason for it; any other new code the schedule
-- lacks fails the contract check after the export.
CREATE OR REPLACE TABLE schedule_b_2021_to_2022_out AS
WITH dropped(code) AS (VALUES ('2844400020')),
stale AS (
  SELECT
    CASE WHEN d.code IN (SELECT code FROM schedule_b_2022_codes)
         THEN error('new code ' || d.code || ' is in Census''s 2022 schedule now: remove it from crosswalk.sql''s dropped pairings')
         WHEN d.code NOT IN (SELECT code FROM obsolete_to_new_lines WHERE side = 'new')
         THEN error('new code ' || d.code || ' is no longer printed in the table: remove it from crosswalk.sql''s dropped pairings')
         ELSE d.code END AS code
  FROM dropped d
),
retired AS (SELECT * FROM obsolete_to_new_lines WHERE side = 'obsolete'),
added AS (SELECT * FROM obsolete_to_new_lines WHERE side = 'new' AND code NOT IN (SELECT code FROM stale))
SELECT
  o.code AS from_code,
  o.description AS from_description,
  n.code AS to_code,
  n.description AS to_description,
  '2021' AS from_edition,
  '2022' AS to_edition,
  r.release,
  o.group_number,
  o.footnote AS from_footnote,
  n.footnote AS to_footnote,
  o.unit_1 AS from_unit_1,
  o.unit_2 AS from_unit_2,
  n.unit_1 AS to_unit_1,
  n.unit_2 AS to_unit_2
FROM retired o
JOIN added n ON n.group_number = o.group_number
CROSS JOIN obsolete_to_new_release r
ORDER BY o.code, n.code;
