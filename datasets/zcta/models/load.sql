-- Two tables keyed on the 2020 ZIP Code Tabulation Area (ZCTA), from Census Bureau files.
--
-- zcta_2020_out: one row per ZCTA, from the Gazetteer's ZCTA file,
--   <vintage>_Gaz_zcta_national.txt:
--   GEOID|GEOIDFQ|ALAND|AWATER|ALAND_SQMI|AWATER_SQMI|INTPTLAT|INTPTLONG.
--   Census prints a whole number of square miles with a trailing point (0.) and an
--   eastern longitude with a plus sign (+144.751149); both are read as numbers.
--
-- acs_zcta_out: one row per ZCTA the ACS 5-year release tabulates, from eleven files of
--   its table-based summary file, acsdt5y<end year>-<table>.dat. Each file holds one
--   table for every geography: GEO_ID, then an estimate (<TABLE>_E<line>) and a margin of
--   error (<TABLE>_M<line>) for each line of the table. A ZCTA's GEO_ID is 860Z200US and
--   its five digits; 860 is Census's summary level for ZCTAs, so every other line is
--   another geography and is left out.
--
-- Each file is read as whole lines and split on '|', so a header is found by its text,
-- not by its position in the scan, and a header that has changed fails the run.
--
-- The run fails on:
--   * a changed header in any file, or a file name whose vintage does not parse;
--   * a Gazetteer code that is not five digits, a GEOIDFQ that is not 860Z200US and the
--     code, a repeated code, an area that is negative or not a number, or a coordinate
--     that is not a number or lies outside -90 to 90 (latitude) or -180 to 180 (longitude);
--   * an ACS line of summary level 860 whose GEO_ID is not 860Z200US and five digits, or
--     with the wrong number of fields; a ZCTA repeated in one file; ACS files of
--     different releases; B01003 with no ZCTA line; a table that tabulates fewer than
--     four in five of B01003's ZCTAs, or one holding a ZCTA that B01003 does not;
--   * an estimate or margin of error that is not a number, or that is negative and not
--     one of Census's sentinels;
--   * an ACS ZCTA that zcta_2020_out, built here from the Gazetteer, does not hold.

CREATE OR REPLACE TABLE zcta_2020_out AS
WITH gazetteer_lines AS (
  SELECT rtrim(line) AS line, filename
  FROM read_csv('build/census/gazetteer/*_Gaz_zcta_national.txt',
                columns = {'line': 'VARCHAR'}, delim = chr(1), quote = '', escape = '',
                header = false, filename = true)
  WHERE trim(line) <> ''
),
-- The header, found by its text: exactly one line must be it. The data CTE tests this
-- first, so a changed header is reported as one, not as a malformed line.
gazetteer_header AS (
  SELECT CASE WHEN count(*) <> 1
              THEN error('Gazetteer ZCTA header has changed: expected GEOID|GEOIDFQ|ALAND|AWATER|ALAND_SQMI|AWATER_SQMI|INTPTLAT|INTPTLONG')
              ELSE true END AS ok
  FROM gazetteer_lines
  WHERE line = 'GEOID|GEOIDFQ|ALAND|AWATER|ALAND_SQMI|AWATER_SQMI|INTPTLAT|INTPTLONG'
),
-- One file, and its vintage from its name.
gazetteer_release AS (
  SELECT CASE
           WHEN count(DISTINCT filename) <> 1
             THEN error('expected one Gazetteer ZCTA file, found ' || count(DISTINCT filename))
           WHEN regexp_extract(any_value(filename), '([0-9]{4})_Gaz_zcta_national\.txt$', 1) = ''
             THEN error('Gazetteer file name does not parse as <year>_Gaz_zcta_national.txt')
           ELSE regexp_extract(any_value(filename), '([0-9]{4})_Gaz_zcta_national\.txt$', 1) || ' Gazetteer'
         END AS release
  FROM gazetteer_lines
),
-- Data lines: every line but the header, split into its fields, each checked for shape.
gazetteer AS (
  SELECT
    CASE WHEN NOT (SELECT ok FROM gazetteer_header) THEN NULL
         WHEN len(f) <> 8 THEN error('Gazetteer ZCTA line does not have 8 fields: ' || line)
         WHEN NOT regexp_full_match(f[1], '[0-9]{5}')
           THEN error('Gazetteer ZCTA code is not five digits: ' || line)
         WHEN f[2] <> '860Z200US' || f[1]
           THEN error('Gazetteer GEOIDFQ is not 860Z200US and the code: ' || line)
         WHEN NOT regexp_full_match(f[3], '[0-9]+') OR NOT regexp_full_match(f[4], '[0-9]+')
           OR NOT regexp_full_match(f[5], '[0-9]+(\.[0-9]*)?')
           OR NOT regexp_full_match(f[6], '[0-9]+(\.[0-9]*)?')
           THEN error('Gazetteer area is negative or not a number: ' || line)
         WHEN NOT regexp_full_match(f[7], '[+-]?[0-9]+(\.[0-9]*)?')
           OR NOT regexp_full_match(f[8], '[+-]?[0-9]+(\.[0-9]*)?')
           THEN error('Gazetteer coordinate is not a number: ' || line)
         WHEN abs(try_cast(f[7] AS DOUBLE)) <= 90 AND abs(try_cast(f[8] AS DOUBLE)) <= 180
           THEN f[1]
         ELSE error('Gazetteer coordinate is out of range: ' || line)
    END AS zcta,
    f
  FROM (SELECT line, string_split(line, '|') AS f FROM gazetteer_lines
        WHERE line <> 'GEOID|GEOIDFQ|ALAND|AWATER|ALAND_SQMI|AWATER_SQMI|INTPTLAT|INTPTLONG')
),
gazetteer_unique AS (
  SELECT CASE WHEN count(*) > 0 THEN error('Gazetteer repeats a ZCTA code: ' || min(zcta))
              ELSE true END AS ok
  FROM (SELECT zcta FROM gazetteer GROUP BY zcta HAVING count(*) > 1)
)
SELECT
  g.zcta,
  g.f[2] AS geoid,
  try_cast(g.f[3] AS BIGINT) AS land_area_sq_m,
  try_cast(g.f[4] AS BIGINT) AS water_area_sq_m,
  try_cast(g.f[5] AS DOUBLE) AS land_area_sq_mi,
  try_cast(g.f[6] AS DOUBLE) AS water_area_sq_mi,
  try_cast(g.f[7] AS DOUBLE) AS latitude,
  try_cast(g.f[8] AS DOUBLE) AS longitude,
  r.release
FROM gazetteer g
CROSS JOIN gazetteer_release r
CROSS JOIN gazetteer_unique u
WHERE u.ok;

-- The ACS files' headers and their ZCTA lines, with the table and the release's end year
-- read from each file's name. Lines of every other summary level are left here.
CREATE OR REPLACE TABLE acs_lines AS
SELECT
  upper(regexp_extract(filename, 'acsdt5y[0-9]{4}-([a-z][0-9]{5})\.dat$', 1)) AS table_id,
  regexp_extract(filename, 'acsdt5y([0-9]{4})-[a-z][0-9]{5}\.dat$', 1) AS end_year,
  line
FROM read_csv('build/census/acs/acsdt5y*.dat',
              columns = {'line': 'VARCHAR'}, delim = chr(1), quote = '', escape = '',
              header = false, filename = true)
WHERE starts_with(line, 'GEO_ID') OR starts_with(line, '860');

CREATE OR REPLACE TABLE acs_zcta_out AS
WITH
-- The eleven tables read, and how many lines Census's table shell gives each. A table's
-- header is GEO_ID and, for each line in order, its estimate and its margin of error.
acs_tables AS (
  SELECT
    table_id, n_lines,
    'GEO_ID' || (SELECT string_agg('|' || table_id || '_E' || lpad(i::VARCHAR, 3, '0')
                                   || '|' || table_id || '_M' || lpad(i::VARCHAR, 3, '0'),
                                   '' ORDER BY i)
                 FROM range(1, n_lines + 1) t(i)) AS header
  FROM (VALUES ('B01003', 1), ('B01002', 3), ('B11001', 9), ('B19013', 1), ('B19301', 1),
               ('C17002', 8), ('B25001', 1), ('B25003', 3), ('B25077', 1), ('B25064', 1),
               ('B15003', 25)) AS v(table_id, n_lines)
),
-- The lines of each table this build publishes. Line numbers are those of Census's table
-- shells for the release: C17002 lines 2 and 3 are the ratios of income to poverty level
-- under .50 and from .50 to .99; B25003 lines 2 and 3 are owner and renter occupied;
-- B15003 lines 22 to 25 are a bachelor's, master's, professional school and doctorate
-- degree.
acs_wanted AS (
  SELECT
    table_id, line_no,
    -- B01002, the median age, is the one table given to a decimal place.
    CASE WHEN table_id = 'B01002' THEN '-?[0-9]+(\.[0-9]*)?' ELSE '-?[0-9]+' END AS shape
  FROM (VALUES
    ('B01003', 1), ('B01002', 1), ('B11001', 1), ('B19013', 1), ('B19301', 1),
    ('C17002', 1), ('C17002', 2), ('C17002', 3), ('B25001', 1),
    ('B25003', 1), ('B25003', 2), ('B25003', 3), ('B25077', 1), ('B25064', 1),
    ('B15003', 1), ('B15003', 22), ('B15003', 23), ('B15003', 24), ('B15003', 25)
  ) AS v(table_id, line_no)
),
-- Each table's header, found by its text: exactly one line of its file must be it.
acs_headers AS (
  SELECT
    t.table_id, t.n_lines,
    CASE WHEN count(*) FILTER (WHERE l.line = t.header) <> 1
         THEN error('ACS ' || t.table_id || ' header has changed: expected ' || t.header)
         ELSE true END AS ok
  FROM acs_tables t
  LEFT JOIN acs_lines l ON l.table_id = t.table_id AND starts_with(l.line, 'GEO_ID')
  GROUP BY t.table_id, t.n_lines, t.header
),
-- One release across the eleven files, named for its five years.
acs_release AS (
  SELECT CASE
           WHEN count(DISTINCT end_year) FILTER (WHERE end_year <> '') <> 1
             OR count(*) FILTER (WHERE end_year = '') > 0
             THEN error('ACS file names do not parse as one release, acsdt5y<year>-<table>.dat')
           ELSE (any_value(end_year)::INTEGER - 4)::VARCHAR || '-' || any_value(end_year)
         END AS release
  FROM acs_lines
),
-- ZCTA lines: every line of summary level 860, split into its fields, with its GEO_ID
-- and its number of fields checked.
acs_rows AS (
  SELECT
    l.table_id,
    CASE WHEN NOT h.ok THEN NULL
         WHEN NOT regexp_full_match(l.f[1], '860Z200US[0-9]{5}')
           THEN error('ACS ' || l.table_id || ' ZCTA GEO_ID is not 860Z200US and five digits: ' || l.f[1])
         WHEN len(l.f) <> 1 + 2 * h.n_lines
           THEN error('ACS ' || l.table_id || ' line does not have ' || (1 + 2 * h.n_lines)::VARCHAR
                      || ' fields: ' || l.f[1])
         ELSE right(l.f[1], 5) END AS zcta,
    l.f
  FROM (SELECT table_id, string_split(line, '|') AS f FROM acs_lines
        WHERE starts_with(line, '860')) l
  JOIN acs_headers h ON h.table_id = l.table_id
),
-- Each wanted line's estimate and margin of error. One of Census's sentinels (a figure
-- that cannot be shown, a margin that does not apply) becomes NULL; any other value must
-- be a number that is not negative, and a whole number in every table but B01002.
acs_cells AS (
  SELECT
    r.table_id, r.zcta, w.line_no,
    lower(r.table_id) || '_' || w.line_no::VARCHAR AS cell,
    w.shape,
    r.f[2 * w.line_no] AS e,
    r.f[2 * w.line_no + 1] AS m
  FROM acs_rows r JOIN acs_wanted w ON w.table_id = r.table_id
),
acs_values AS (
  SELECT
    zcta, cell,
    CASE WHEN e IN ('-666666666', '-222222222', '-333333333', '-555555555', '-888888888', '-999999999')
           THEN NULL
         WHEN NOT regexp_full_match(e, shape)
           THEN error('ACS ' || table_id || ' estimate is not a number: ZCTA ' || zcta
                      || ', line ' || line_no::VARCHAR || ' (' || e || ')')
         WHEN starts_with(e, '-')
           THEN error('ACS ' || table_id || ' estimate is negative and not a known sentinel: ZCTA '
                      || zcta || ', line ' || line_no::VARCHAR || ' (' || e || ')')
         ELSE try_cast(e AS DOUBLE) END AS estimate,
    CASE WHEN m IN ('-666666666', '-222222222', '-333333333', '-555555555', '-888888888', '-999999999')
           THEN NULL
         WHEN NOT regexp_full_match(m, shape)
           THEN error('ACS ' || table_id || ' margin of error is not a number: ZCTA ' || zcta
                      || ', line ' || line_no::VARCHAR || ' (' || m || ')')
         WHEN starts_with(m, '-')
           THEN error('ACS ' || table_id || ' margin of error is negative and not a known sentinel: ZCTA '
                      || zcta || ', line ' || line_no::VARCHAR || ' (' || m || ')')
         ELSE try_cast(m AS DOUBLE) END AS margin
  FROM acs_cells
),
-- B01003, total population, decides the rows: the other tables are joined to its ZCTAs,
-- since some tabulate fewer.
acs_base AS (
  SELECT zcta FROM acs_rows WHERE table_id = 'B01003'
),
-- Checks across lines and files, each failing the run if an offending row exists.
acs_checks AS (
  SELECT
    (SELECT CASE WHEN count(*) > 0
                 THEN error('ACS ' || min(table_id || ' repeats a ZCTA: ' || zcta))
                 ELSE true END
     FROM (SELECT table_id, zcta FROM acs_rows GROUP BY table_id, zcta HAVING count(*) > 1))
    AND
    (SELECT CASE WHEN count(*) = 0 THEN error('ACS B01003 has no ZCTA line')
                 ELSE true END
     FROM acs_base)
    AND
    -- Every table must tabulate ZCTAs, and nearly all of B01003's: a table with few or no
    -- ZCTA lines would otherwise build as a column of NULLs. Census's own tables fall
    -- short by a little (B19301 leaves out about one ZCTA in 70), so the floor is four
    -- in five.
    (SELECT CASE WHEN count(*) > 0
                 THEN error('ACS ' || min(table_id) || ' tabulates fewer than four in five of the ZCTAs in B01003')
                 ELSE true END
     FROM (SELECT t.table_id
           FROM acs_tables t
           LEFT JOIN acs_rows r ON r.table_id = t.table_id
           GROUP BY t.table_id
           HAVING count(r.zcta) * 5 < (SELECT count(*) FROM acs_base) * 4))
    AND
    (SELECT CASE WHEN count(*) > 0
                 THEN error('ACS ' || min(table_id || ' has a ZCTA that B01003 does not: ' || zcta))
                 ELSE true END
     FROM acs_rows
     -- Silent when B01003 is empty, which the check above reports by its own name.
     WHERE EXISTS (SELECT 1 FROM acs_base) AND zcta NOT IN (SELECT zcta FROM acs_base))
    AND
    (SELECT CASE WHEN count(*) > 0
                 THEN error('ACS ZCTA is not in zcta_2020, built from the Gazetteer: ' || min(zcta))
                 ELSE true END
     FROM acs_base WHERE zcta NOT IN (SELECT zcta FROM zcta_2020_out)) AS ok
),
acs_wide AS (
  SELECT
    v.zcta,
    max(estimate) FILTER (WHERE cell = 'b01003_1') AS population,
    max(margin)   FILTER (WHERE cell = 'b01003_1') AS population_moe,
    max(estimate) FILTER (WHERE cell = 'b01002_1') AS median_age,
    max(margin)   FILTER (WHERE cell = 'b01002_1') AS median_age_moe,
    max(estimate) FILTER (WHERE cell = 'b11001_1') AS households,
    max(margin)   FILTER (WHERE cell = 'b11001_1') AS households_moe,
    max(estimate) FILTER (WHERE cell = 'b19013_1') AS median_household_income,
    max(margin)   FILTER (WHERE cell = 'b19013_1') AS median_household_income_moe,
    max(estimate) FILTER (WHERE cell = 'b19301_1') AS per_capita_income,
    max(margin)   FILTER (WHERE cell = 'b19301_1') AS per_capita_income_moe,
    max(estimate) FILTER (WHERE cell = 'c17002_1') AS poverty_universe,
    max(estimate) FILTER (WHERE cell = 'c17002_2')
      + max(estimate) FILTER (WHERE cell = 'c17002_3') AS below_poverty,
    max(estimate) FILTER (WHERE cell = 'b25001_1') AS housing_units,
    max(margin)   FILTER (WHERE cell = 'b25001_1') AS housing_units_moe,
    max(estimate) FILTER (WHERE cell = 'b25003_1') AS occupied_housing_units,
    max(estimate) FILTER (WHERE cell = 'b25003_2') AS owner_occupied,
    max(estimate) FILTER (WHERE cell = 'b25003_3') AS renter_occupied,
    max(estimate) FILTER (WHERE cell = 'b25077_1') AS median_home_value,
    max(margin)   FILTER (WHERE cell = 'b25077_1') AS median_home_value_moe,
    max(estimate) FILTER (WHERE cell = 'b25064_1') AS median_gross_rent,
    max(margin)   FILTER (WHERE cell = 'b25064_1') AS median_gross_rent_moe,
    max(estimate) FILTER (WHERE cell = 'b15003_1') AS population_25_plus,
    max(estimate) FILTER (WHERE cell = 'b15003_22')
      + max(estimate) FILTER (WHERE cell = 'b15003_23')
      + max(estimate) FILTER (WHERE cell = 'b15003_24')
      + max(estimate) FILTER (WHERE cell = 'b15003_25') AS bachelors_or_higher
  FROM acs_values v
  WHERE v.zcta IN (SELECT zcta FROM acs_base)
  GROUP BY v.zcta
)
-- Every figure is a whole number but the median age and its margin, which Census gives
-- to one decimal place.
SELECT
  w.zcta,
  w.population::INTEGER AS population,
  w.population_moe::INTEGER AS population_moe,
  w.median_age,
  w.median_age_moe,
  w.households::INTEGER AS households,
  w.households_moe::INTEGER AS households_moe,
  w.median_household_income::INTEGER AS median_household_income,
  w.median_household_income_moe::INTEGER AS median_household_income_moe,
  w.per_capita_income::INTEGER AS per_capita_income,
  w.per_capita_income_moe::INTEGER AS per_capita_income_moe,
  w.poverty_universe::INTEGER AS poverty_universe,
  w.below_poverty::INTEGER AS below_poverty,
  w.housing_units::INTEGER AS housing_units,
  w.housing_units_moe::INTEGER AS housing_units_moe,
  w.occupied_housing_units::INTEGER AS occupied_housing_units,
  w.owner_occupied::INTEGER AS owner_occupied,
  w.renter_occupied::INTEGER AS renter_occupied,
  w.median_home_value::INTEGER AS median_home_value,
  w.median_home_value_moe::INTEGER AS median_home_value_moe,
  w.median_gross_rent::INTEGER AS median_gross_rent,
  w.median_gross_rent_moe::INTEGER AS median_gross_rent_moe,
  w.population_25_plus::INTEGER AS population_25_plus,
  w.bachelors_or_higher::INTEGER AS bachelors_or_higher,
  r.release
FROM acs_wide w
CROSS JOIN acs_release r
CROSS JOIN acs_checks c
WHERE c.ok;
