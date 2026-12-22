-- English Indices of Deprivation 2025: one row per 2021 Lower layer Super Output Area
-- (LSOA) in England, from File 7 of MHCLG's release ("All ranks, scores, deciles and
-- population denominators"), a comma-separated file of 56 columns with CRLF line ends
-- and a district name quoted where it holds a comma ("Bristol, City of").
--
-- The file is read with header = false, every field as text, so the header line is data
-- the model can check: its 56 names are compared, in order, with the names below, and
-- any difference fails the run. Columns are then taken by position. One of MHCLG's
-- names is cut short in the file (column 37 ends "of LSO"); it is expected exactly as
-- the file has it, so a corrected header is also a change a person looks at.
--
-- The run also fails on: a file with no LSOA rows; a line that does not have 56 fields (DuckDB's reader refuses
-- it); an LSOA code that is not E01 and six digits; a repeated LSOA code; an empty
-- name; a district code that is not E06 to E09 and six digits, or one with two names;
-- a score that is not a number, or a rate (the Income and Employment scores, IDACI and
-- IDAOPI) outside 0 to 1; a rank that is not a whole number from 1 to 33,755, the number
-- of 2021 LSOAs in England; a decile that is not a whole number from 1 to 10; and a
-- population that is not a whole number.
--
-- `release` is the edition, 2025, a literal: the file does not state it, and the URL
-- arcform.yaml fetches is that edition's File 7.

CREATE OR REPLACE TABLE imd_england AS
WITH file AS (
  -- line_no is the line's place in the file: the reader keeps the file's order.
  SELECT row_number() OVER () AS line_no, *
  FROM read_csv('build/mhclg/File_7_IoD2025_All_Ranks_Scores_Deciles_Population_Denominators.csv',
                header = false, auto_detect = false, delim = ',', quote = '"', escape = '"',
                columns = {'c01': 'VARCHAR', 'c02': 'VARCHAR', 'c03': 'VARCHAR', 'c04': 'VARCHAR', 'c05': 'VARCHAR',
                     'c06': 'VARCHAR', 'c07': 'VARCHAR', 'c08': 'VARCHAR', 'c09': 'VARCHAR', 'c10': 'VARCHAR',
                     'c11': 'VARCHAR', 'c12': 'VARCHAR', 'c13': 'VARCHAR', 'c14': 'VARCHAR', 'c15': 'VARCHAR',
                     'c16': 'VARCHAR', 'c17': 'VARCHAR', 'c18': 'VARCHAR', 'c19': 'VARCHAR', 'c20': 'VARCHAR',
                     'c21': 'VARCHAR', 'c22': 'VARCHAR', 'c23': 'VARCHAR', 'c24': 'VARCHAR', 'c25': 'VARCHAR',
                     'c26': 'VARCHAR', 'c27': 'VARCHAR', 'c28': 'VARCHAR', 'c29': 'VARCHAR', 'c30': 'VARCHAR',
                     'c31': 'VARCHAR', 'c32': 'VARCHAR', 'c33': 'VARCHAR', 'c34': 'VARCHAR', 'c35': 'VARCHAR',
                     'c36': 'VARCHAR', 'c37': 'VARCHAR', 'c38': 'VARCHAR', 'c39': 'VARCHAR', 'c40': 'VARCHAR',
                     'c41': 'VARCHAR', 'c42': 'VARCHAR', 'c43': 'VARCHAR', 'c44': 'VARCHAR', 'c45': 'VARCHAR',
                     'c46': 'VARCHAR', 'c47': 'VARCHAR', 'c48': 'VARCHAR', 'c49': 'VARCHAR', 'c50': 'VARCHAR',
                     'c51': 'VARCHAR', 'c52': 'VARCHAR', 'c53': 'VARCHAR', 'c54': 'VARCHAR', 'c55': 'VARCHAR',
                     'c56': 'VARCHAR'})
),
-- Position, the column it becomes, what kind of value it holds, and MHCLG's name for it.
expected(pos, column_name, kind, source_name) AS (
  VALUES
    ( 1, 'lsoa_code'                    , 'code'       , 'LSOA code (2021)'),
    ( 2, 'lsoa_name'                    , 'name'       , 'LSOA name (2021)'),
    ( 3, 'local_authority_code'         , 'code'       , 'Local Authority District code (2024)'),
    ( 4, 'local_authority'              , 'name'       , 'Local Authority District name (2024)'),
    ( 5, 'imd_score'                    , 'score'      , 'Index of Multiple Deprivation (IMD) Score'),
    ( 6, 'imd_rank'                     , 'rank'       , 'Index of Multiple Deprivation (IMD) Rank (where 1 is most deprived)'),
    ( 7, 'imd_decile'                   , 'decile'     , 'Index of Multiple Deprivation (IMD) Decile (where 1 is most deprived 10% of LSOAs)'),
    ( 8, 'income_score'                 , 'rate'       , 'Income Score (rate)'),
    ( 9, 'income_rank'                  , 'rank'       , 'Income Rank (where 1 is most deprived)'),
    (10, 'income_decile'                , 'decile'     , 'Income Decile (where 1 is most deprived 10% of LSOAs)'),
    (11, 'employment_score'             , 'rate'       , 'Employment Score (rate)'),
    (12, 'employment_rank'              , 'rank'       , 'Employment Rank (where 1 is most deprived)'),
    (13, 'employment_decile'            , 'decile'     , 'Employment Decile (where 1 is most deprived 10% of LSOAs)'),
    (14, 'education_score'              , 'score'      , 'Education, Skills and Training Score'),
    (15, 'education_rank'               , 'rank'       , 'Education, Skills and Training Rank (where 1 is most deprived)'),
    (16, 'education_decile'             , 'decile'     , 'Education, Skills and Training Decile (where 1 is most deprived 10% of LSOAs)'),
    (17, 'health_score'                 , 'score'      , 'Health Deprivation and Disability Score'),
    (18, 'health_rank'                  , 'rank'       , 'Health Deprivation and Disability Rank (where 1 is most deprived)'),
    (19, 'health_decile'                , 'decile'     , 'Health Deprivation and Disability Decile (where 1 is most deprived 10% of LSOAs)'),
    (20, 'crime_score'                  , 'score'      , 'Crime Score'),
    (21, 'crime_rank'                   , 'rank'       , 'Crime Rank (where 1 is most deprived)'),
    (22, 'crime_decile'                 , 'decile'     , 'Crime Decile (where 1 is most deprived 10% of LSOAs)'),
    (23, 'housing_barriers_score'       , 'score'      , 'Barriers to Housing and Services Score'),
    (24, 'housing_barriers_rank'        , 'rank'       , 'Barriers to Housing and Services Rank (where 1 is most deprived)'),
    (25, 'housing_barriers_decile'      , 'decile'     , 'Barriers to Housing and Services Decile (where 1 is most deprived 10% of LSOAs)'),
    (26, 'living_environment_score'     , 'score'      , 'Living Environment Score'),
    (27, 'living_environment_rank'      , 'rank'       , 'Living Environment Rank (where 1 is most deprived)'),
    (28, 'living_environment_decile'    , 'decile'     , 'Living Environment Decile (where 1 is most deprived 10% of LSOAs)'),
    (29, 'idaci_score'                  , 'rate'       , 'Income Deprivation Affecting Children Index (IDACI) Score (rate)'),
    (30, 'idaci_rank'                   , 'rank'       , 'Income Deprivation Affecting Children Index (IDACI) Rank (where 1 is most deprived)'),
    (31, 'idaci_decile'                 , 'decile'     , 'Income Deprivation Affecting Children Index (IDACI) Decile (where 1 is most deprived 10% of LSOAs)'),
    (32, 'idaopi_score'                 , 'rate'       , 'Income Deprivation Affecting Older People (IDAOPI) Score (rate)'),
    (33, 'idaopi_rank'                  , 'rank'       , 'Income Deprivation Affecting Older People (IDAOPI) Rank (where 1 is most deprived)'),
    (34, 'idaopi_decile'                , 'decile'     , 'Income Deprivation Affecting Older People (IDAOPI) Decile (where 1 is most deprived 10% of LSOAs)'),
    (35, 'children_young_people_score'  , 'score'      , 'Children and Young People Sub-domain Score'),
    (36, 'children_young_people_rank'   , 'rank'       , 'Children and Young People Sub-domain Rank (where 1 is most deprived)'),
    (37, 'children_young_people_decile' , 'decile'     , 'Children and Young People Sub-domain Decile (where 1 is most deprived 10% of LSO'),
    (38, 'adult_skills_score'           , 'score'      , 'Adult Skills Sub-domain Score'),
    (39, 'adult_skills_rank'            , 'rank'       , 'Adult Skills Sub-domain Rank (where 1 is most deprived)'),
    (40, 'adult_skills_decile'          , 'decile'     , 'Adult Skills Sub-domain Decile (where 1 is most deprived 10% of LSOAs)'),
    (41, 'geographical_barriers_score'  , 'score'      , 'Geographical Barriers Sub-domain Score'),
    (42, 'geographical_barriers_rank'   , 'rank'       , 'Geographical Barriers Sub-domain Rank (where 1 is most deprived)'),
    (43, 'geographical_barriers_decile' , 'decile'     , 'Geographical Barriers Sub-domain Decile (where 1 is most deprived 10% of LSOAs)'),
    (44, 'wider_barriers_score'         , 'score'      , 'Wider Barriers Sub-domain Score'),
    (45, 'wider_barriers_rank'          , 'rank'       , 'Wider Barriers Sub-domain Rank (where 1 is most deprived)'),
    (46, 'wider_barriers_decile'        , 'decile'     , 'Wider Barriers Sub-domain Decile (where 1 is most deprived 10% of LSOAs)'),
    (47, 'indoors_score'                , 'score'      , 'Indoors Sub-domain Score'),
    (48, 'indoors_rank'                 , 'rank'       , 'Indoors Sub-domain Rank (where 1 is most deprived)'),
    (49, 'indoors_decile'               , 'decile'     , 'Indoors Sub-domain Decile (where 1 is most deprived 10% of LSOAs)'),
    (50, 'outdoors_score'               , 'score'      , 'Outdoors Sub-domain Score'),
    (51, 'outdoors_rank'                , 'rank'       , 'Outdoors Sub-domain Rank (where 1 is most deprived)'),
    (52, 'outdoors_decile'              , 'decile'     , 'Outdoors Sub-domain Decile (where 1 is most deprived 10% of LSOAs)'),
    (53, 'population_total'             , 'population' , 'Total population: mid 2022'),
    (54, 'population_children_0_15'     , 'population' , 'Dependent Children aged 0-15: mid 2022'),
    (55, 'population_older_60_plus'     , 'population' , 'Older population aged 60 and over: mid 2022'),
    (56, 'population_working_age_18_66' , 'population' , 'Working age population 18-66 (for use with Employment Deprivation Domain): mid 2022')
),
found AS (
  SELECT substr(col, 2)::INTEGER AS pos, source_name
  FROM (UNPIVOT (SELECT coalesce(COLUMNS('c[0-9]{2}'), '') FROM file WHERE line_no = 1)
        ON COLUMNS(*) INTO NAME col VALUE source_name)
),
header_difference AS (
  SELECT e.pos, e.source_name AS expected, f.source_name AS found
  FROM expected e LEFT JOIN found f USING (pos)
  WHERE f.source_name IS DISTINCT FROM e.source_name
  ORDER BY e.pos
  LIMIT 1
),
header AS (
  SELECT CASE WHEN EXISTS (SELECT 1 FROM header_difference)
              THEN error('File 7 header has changed: column ' || (SELECT pos FROM header_difference)
                         || ' is "' || coalesce((SELECT found FROM header_difference), '')
                         || '", expected "' || (SELECT expected FROM header_difference) || '"')
              ELSE true END AS ok
),
-- Data lines: every line after the header. The header is tested first, so a changed
-- header is reported as one, not as a malformed line.
lines AS (
  SELECT
    CASE WHEN NOT (SELECT ok FROM header) THEN NULL
         WHEN c01 IS NULL OR NOT regexp_full_match(c01, 'E01[0-9]{6}')
           THEN error('LSOA code is not E01 and six digits: ' || coalesce(c01, '') || ' (line ' || line_no || ')')
         WHEN c02 IS NULL OR trim(c02) = '' THEN error('LSOA has no name: ' || c01)
         WHEN c03 IS NULL OR NOT regexp_full_match(c03, 'E0[6-9][0-9]{6}')
           THEN error('local authority district code is not E06 to E09 and six digits: ' || c01 || ' has ' || coalesce(c03, ''))
         WHEN c04 IS NULL OR trim(c04) = '' THEN error('local authority district has no name: ' || c01)
         ELSE c01 END AS lsoa_code,
    * EXCLUDE (line_no, c01)
  FROM file
  WHERE line_no > 1
),
-- Every score, rank, decile and population, one row per value, held to its kind. An
-- empty field is kept as '' so it is tested, not dropped by the unpivot.
cells AS (
  SELECT lsoa_code, substr(col, 2)::INTEGER AS pos, value
  FROM (UNPIVOT (SELECT lsoa_code, coalesce(COLUMNS('c[0-9]{2}'), '') FROM (SELECT * EXCLUDE (c02, c03, c04) FROM lines))
        ON COLUMNS('c[0-9]{2}') INTO NAME col VALUE value)
),
cells_checked AS (
  SELECT count(
    CASE
      WHEN e.kind IN ('score', 'rate')
           AND (NOT regexp_full_match(c.value, '-?[0-9]+(\.[0-9]+)?'))
        THEN error(e.column_name || ' is not a number: ' || c.lsoa_code || ' has ' || c.value)
      WHEN e.kind = 'rate' AND c.value::DOUBLE NOT BETWEEN 0 AND 1
        THEN error(e.column_name || ' is a rate outside 0 to 1: ' || c.lsoa_code || ' has ' || c.value)
      WHEN e.kind = 'rank'
           AND (NOT regexp_full_match(c.value, '[0-9]{1,5}')
                OR c.value::INTEGER NOT BETWEEN 1 AND 33755)
        THEN error(e.column_name || ' is a rank outside 1 to 33755: ' || c.lsoa_code || ' has ' || c.value)
      WHEN e.kind = 'decile'
           AND (NOT regexp_full_match(c.value, '[0-9]{1,2}')
                OR c.value::INTEGER NOT BETWEEN 1 AND 10)
        THEN error(e.column_name || ' is a decile outside 1 to 10: ' || c.lsoa_code || ' has ' || c.value)
      WHEN e.kind = 'population' AND NOT regexp_full_match(c.value, '[0-9]{1,9}')
        THEN error(e.column_name || ' is not a whole number: ' || c.lsoa_code || ' has ' || c.value)
      ELSE 1
    END) AS n
  FROM cells c JOIN expected e USING (pos)
),
repeated AS (
  SELECT CASE WHEN count(*) > 0 THEN error('LSOA code is repeated: ' || min(lsoa_code)) ELSE true END AS ok
  FROM (SELECT lsoa_code FROM lines GROUP BY lsoa_code HAVING count(*) > 1)
),
district_names AS (
  SELECT CASE WHEN count(*) > 0
              THEN error('local authority district code has more than one name: ' || min(c03))
              ELSE true END AS ok
  FROM (SELECT c03 FROM lines GROUP BY c03 HAVING count(DISTINCT c04) > 1)
)
SELECT
  lsoa_code, c02 AS lsoa_name, c03 AS local_authority_code, c04 AS local_authority,
  c05::DOUBLE AS imd_score, c06::INTEGER AS imd_rank, c07::INTEGER AS imd_decile,
  c08::DOUBLE AS income_score, c09::INTEGER AS income_rank, c10::INTEGER AS income_decile,
  c11::DOUBLE AS employment_score, c12::INTEGER AS employment_rank, c13::INTEGER AS employment_decile,
  c14::DOUBLE AS education_score, c15::INTEGER AS education_rank, c16::INTEGER AS education_decile,
  c17::DOUBLE AS health_score, c18::INTEGER AS health_rank, c19::INTEGER AS health_decile,
  c20::DOUBLE AS crime_score, c21::INTEGER AS crime_rank, c22::INTEGER AS crime_decile,
  c23::DOUBLE AS housing_barriers_score, c24::INTEGER AS housing_barriers_rank, c25::INTEGER AS housing_barriers_decile,
  c26::DOUBLE AS living_environment_score, c27::INTEGER AS living_environment_rank, c28::INTEGER AS living_environment_decile,
  c29::DOUBLE AS idaci_score, c30::INTEGER AS idaci_rank, c31::INTEGER AS idaci_decile,
  c32::DOUBLE AS idaopi_score, c33::INTEGER AS idaopi_rank, c34::INTEGER AS idaopi_decile,
  c35::DOUBLE AS children_young_people_score, c36::INTEGER AS children_young_people_rank, c37::INTEGER AS children_young_people_decile,
  c38::DOUBLE AS adult_skills_score, c39::INTEGER AS adult_skills_rank, c40::INTEGER AS adult_skills_decile,
  c41::DOUBLE AS geographical_barriers_score, c42::INTEGER AS geographical_barriers_rank, c43::INTEGER AS geographical_barriers_decile,
  c44::DOUBLE AS wider_barriers_score, c45::INTEGER AS wider_barriers_rank, c46::INTEGER AS wider_barriers_decile,
  c47::DOUBLE AS indoors_score, c48::INTEGER AS indoors_rank, c49::INTEGER AS indoors_decile,
  c50::DOUBLE AS outdoors_score, c51::INTEGER AS outdoors_rank, c52::INTEGER AS outdoors_decile,
  c53::INTEGER AS population_total, c54::INTEGER AS population_children_0_15, c55::INTEGER AS population_older_60_plus,
  c56::INTEGER AS population_working_age_18_66,
  '2025' AS release
FROM lines
WHERE (SELECT n FROM cells_checked) >= 0
  AND (SELECT ok FROM repeated)
  AND (SELECT ok FROM district_names);

-- A file with a header and no rows, or no lines at all, would build an empty table
-- without evaluating a check above, so it is refused here.
SELECT CASE WHEN count(*) = 0 THEN error('File 7 holds no LSOA rows') ELSE count(*) END AS lsoas
FROM imd_england;
