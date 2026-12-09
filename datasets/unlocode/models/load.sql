-- UN/LOCODE: one row per country and per location code, from UNECE's release ZIP.
--
-- The ZIP's csv/ folder holds the code list split into parts (`UNLOCODE CodeListPart<n>.csv`)
-- and `SubdivisionCodes.csv`. Each code-list line has twelve fields and no header:
--   Change, Country, Location, Name, NameWoDiacritics, Subdivision, Function, Status,
--   Date, IATA, Coordinates, Remarks.
-- A line with a country and no location is either the country's heading (its name with
-- a leading '.', `.ANDORRA`) or a reference entry (Change '=', `Vienna = Wien`), which
-- names another name and no code, and is left out. Every other line is a location.
--
-- One code, several lines. UNECE lists some codes on more than one line, one per name:
-- a place with names in two languages (`Bruxelles (Brussel)` and `Brussel (Bruxelles)`,
-- the second marked '#'), or an airport named for each city it serves in turn. The table
-- keeps one row per code: the line marked '¦' (changed in this release) if there is one,
-- then the unmarked line, then a '#' line; among those, the latest entry date, then the
-- first name. The other lines' names go into `alternative_names`. The run fails if the
-- lines tied for first differ in anything but their names, since no rule then says which
-- to publish.
--
-- IATA. UNECE's IATA column is read only to check its shape and is not in the table:
-- IATA's code list is proprietary and is not republished (as for OurAirports).
--
-- The run fails on: a release that does not parse from the fetched URL; a line whose
-- country is not two letters; a line with no location that is neither a heading nor a
-- reference entry; a location code that is not three letters or digits; an unknown
-- change mark, status or function position; a date that is not YYMM; a location with no
-- name; a location whose country has no heading, or a country with two headings; lines
-- of one code that cannot be told apart; and a release whose year is not the year of the
-- latest entry date, so a URL moved to another release is refused rather than published
-- under the wrong name. A subdivision, IATA code or coordinate pair of the wrong shape is
-- read as missing (coordinates are kept as printed, with no latitude or longitude), and
-- more than 1% of the values present of any of them fails the run, so a change of format
-- is refused rather than published as gaps. The guard counts UNECE's lines, before one
-- row per code. In 2025-1, over its lines: 278 of 93,170 coordinates (277 with minutes of
-- 60 or more, such as 3360S, and one with no hemisphere letter on its longitude), 4
-- subdivisions and 1 IATA code. Over the published rows: 278 of 93,067 coordinates.

CREATE OR REPLACE TABLE unlocode AS
WITH fetched AS (
  SELECT nullif(regexp_extract(content, '(?m)^url:[ \t]*(\S+)', 1), '') AS url
  FROM read_text('build/unece/unlocode.zip.arcmeta')
),
unlocode_release AS (
  SELECT CASE
           WHEN url IS NULL
             THEN error('UN/LOCODE release: build/unece/unlocode.zip.arcmeta has no url: line')
           WHEN NOT regexp_matches(url, '/-/jobs/artifacts/[0-9]{4}-[0-9]/download')
             THEN error('UN/LOCODE release does not parse from the fetched URL: ' || url)
           ELSE regexp_extract(url, '/-/jobs/artifacts/([0-9]{4}-[0-9])/download', 1)
         END AS release
  FROM fetched
),
raw AS (
  SELECT *
  FROM read_csv('build/unece/release/csv/UNLOCODE CodeListPart*.csv',
                columns = {'change': 'VARCHAR', 'country': 'VARCHAR', 'location': 'VARCHAR',
                           'name': 'VARCHAR', 'name_wo': 'VARCHAR', 'subdivision': 'VARCHAR',
                           'fn': 'VARCHAR', 'status': 'VARCHAR', 'date': 'VARCHAR',
                           'iata': 'VARCHAR', 'coordinates': 'VARCHAR', 'remarks': 'VARCHAR'},
                header = false, delim = ',', quote = '"', escape = '"', strict_mode = true)
),
-- Each line checked and classed: 'country', 'reference' or 'location'.
lines AS (
  SELECT
    CASE
      WHEN country IS NULL OR NOT regexp_full_match(country, '[A-Z]{2}')
        THEN error('UN/LOCODE line has no two-letter country code: ' || concat_ws(',', change, country, location, name))
      WHEN location IS NULL AND change = '=' THEN 'reference'
      WHEN location IS NULL AND change IS NULL AND starts_with(name, '.') AND length(name) > 1 THEN 'country'
      WHEN location IS NULL
        THEN error('UN/LOCODE line with no location code is neither a country heading nor a reference entry: ' || concat_ws(',', change, country, name))
      WHEN NOT regexp_full_match(location, '[A-Z0-9]{3}')
        THEN error('UN/LOCODE location code is not three letters or digits: ' || country || ' ' || location)
      WHEN change IS NOT NULL AND change NOT IN ('+', '#', '¦', '!', 'X')
        THEN error('UN/LOCODE change mark is not one UNECE defines: ' || change || ' on ' || country || ' ' || location)
      WHEN name IS NULL OR trim(name) = ''
        THEN error('UN/LOCODE location has no name: ' || country || ' ' || location)
      WHEN fn IS NULL OR NOT regexp_full_match(fn, '[01-][2-][3-][4-][5-][6-][7-][B-]')
        THEN error('UN/LOCODE function is not eight positions of its digit or -: ' || coalesce(fn, 'NULL') || ' on ' || country || ' ' || location)
      WHEN status IS NOT NULL AND status NOT IN ('AA', 'AC', 'AF', 'AI', 'AM', 'AQ', 'AS', 'QQ',
                                                 'RL', 'RN', 'RQ', 'RR', 'UR', 'XX')
        THEN error('UN/LOCODE status is not one UNECE defines: ' || status || ' on ' || country || ' ' || location)
      WHEN date IS NOT NULL AND NOT regexp_full_match(date, '[0-9]{2}(0[1-9]|1[0-2])')
        THEN error('UN/LOCODE date is not YYMM: ' || date || ' on ' || country || ' ' || location)
      ELSE 'location'
    END AS kind,
    *
  FROM raw
),
countries AS (
  SELECT country, substr(name, 2) AS name FROM lines WHERE kind = 'country'
),
country_check AS (
  SELECT CASE
           WHEN (SELECT count(*) FROM countries) = 0
             THEN error('UN/LOCODE files hold no country heading')
           WHEN (SELECT count(*) - count(DISTINCT country) FROM countries) > 0
             THEN error('UN/LOCODE country has two headings: '
                        || (SELECT min(country) FROM (SELECT country FROM countries GROUP BY country HAVING count(*) > 1)))
           WHEN (SELECT count(*) FROM lines WHERE kind = 'location' AND country NOT IN (SELECT country FROM countries)) > 0
             THEN error('UN/LOCODE location whose country has no heading: '
                        || (SELECT min(country || ' ' || location) FROM lines WHERE kind = 'location' AND country NOT IN (SELECT country FROM countries)))
           ELSE true
         END AS ok
),
-- Each location line with its values read. A value of the wrong shape is NULL here and
-- counted below.
locations AS (
  SELECT
    country, location, change, name, name_wo, remarks, fn, status, iata,
    CASE WHEN regexp_full_match(subdivision, '[A-Z0-9]{1,3}') THEN subdivision END AS subdivision,
    subdivision IS NOT NULL AND NOT regexp_full_match(subdivision, '[A-Z0-9]{1,3}') AS bad_subdivision,
    iata IS NOT NULL AND NOT regexp_full_match(iata, '[A-Z]{3}') AS bad_iata,
    CASE WHEN date IS NOT NULL
         THEN CASE WHEN substr(date, 1, 2)::INTEGER >= 50 THEN '19' ELSE '20' END
              || substr(date, 1, 2) || '-' || substr(date, 3, 2) END AS entry_date,
    coordinates,
    CASE WHEN regexp_full_match(coordinates, '[0-9]{4}[NS] [0-9]{5}[EW]')
          AND substr(coordinates, 3, 2)::INTEGER < 60 AND substr(coordinates, 10, 2)::INTEGER < 60
          AND (substr(coordinates, 1, 2)::INTEGER < 90
               OR (substr(coordinates, 1, 2) = '90' AND substr(coordinates, 3, 2) = '00'))
          AND (substr(coordinates, 7, 3)::INTEGER < 180
               OR (substr(coordinates, 7, 3) = '180' AND substr(coordinates, 10, 2) = '00'))
         THEN true ELSE false END AS coordinates_ok
  FROM lines
  WHERE kind = 'location'
),
shape_check AS (
  SELECT CASE
           WHEN count(*) FILTER (WHERE bad_subdivision) > 0.01 * count(*) FILTER (WHERE subdivision IS NOT NULL OR bad_subdivision)
             THEN error('UN/LOCODE: more than 1% of subdivisions are not one to three letters or digits ('
                        || count(*) FILTER (WHERE bad_subdivision) || ')')
           WHEN count(*) FILTER (WHERE bad_iata) > 0.01 * count(iata)
             THEN error('UN/LOCODE: more than 1% of IATA codes are not three letters ('
                        || count(*) FILTER (WHERE bad_iata) || ')')
           WHEN count(*) FILTER (WHERE coordinates IS NOT NULL AND NOT coordinates_ok) > 0.01 * count(coordinates)
             THEN error('UN/LOCODE: more than 1% of coordinates are not DDMMN DDDMME with minutes under 60 ('
                        || count(*) FILTER (WHERE coordinates IS NOT NULL AND NOT coordinates_ok) || ')')
           ELSE true
         END AS ok
  FROM locations
),
-- One line per code: '¦' first, then unmarked (and '+', '!', 'X'), then '#'; then the
-- latest entry date; then the first name.
ranked AS (
  SELECT *,
    CASE change WHEN '¦' THEN 0 WHEN '#' THEN 2 ELSE 1 END AS mark_rank,
    row_number() OVER (PARTITION BY country, location
                       ORDER BY CASE change WHEN '¦' THEN 0 WHEN '#' THEN 2 ELSE 1 END,
                                entry_date DESC NULLS LAST, name) AS rn,
    rank() OVER (PARTITION BY country, location
                 ORDER BY CASE change WHEN '¦' THEN 0 WHEN '#' THEN 2 ELSE 1 END,
                          entry_date DESC NULLS LAST) AS tie
  FROM locations
),
tie_check AS (
  SELECT CASE WHEN count(*) > 0
              THEN error('UN/LOCODE lists ' || min(country || ' ' || location)
                         || ' on lines that differ in more than their names, and no rule says which to publish')
              ELSE true END AS ok
  FROM (
    SELECT country, location
    FROM ranked
    WHERE tie = 1
    GROUP BY country, location
    HAVING count(DISTINCT concat_ws(chr(31), coalesce(change, ''), coalesce(subdivision, ''), fn,
                                    coalesce(status, ''), coalesce(entry_date, ''), coalesce(iata, ''),
                                    coalesce(coordinates, ''), coalesce(remarks, ''))) > 1
  )
),
alternatives AS (
  SELECT r.country, r.location, list(DISTINCT r.name ORDER BY r.name) AS alternative_names
  FROM ranked r
  JOIN ranked p ON p.country = r.country AND p.location = r.location AND p.rn = 1
  WHERE r.rn > 1 AND r.name <> p.name
  GROUP BY r.country, r.location
),
subdivisions AS (
  SELECT country, code, string_agg(DISTINCT name, ' / ' ORDER BY name) AS name
  FROM read_csv('build/unece/release/csv/SubdivisionCodes.csv',
                columns = {'country': 'VARCHAR', 'code': 'VARCHAR', 'name': 'VARCHAR', 'type': 'VARCHAR'},
                header = false, delim = ',', quote = '"', escape = '"', strict_mode = true)
  GROUP BY country, code
),
release_check AS (
  SELECT CASE
           WHEN (SELECT max(entry_date) FROM locations) IS NULL
             THEN error('UN/LOCODE files hold no dated entry')
           WHEN substr((SELECT max(entry_date) FROM locations), 1, 4) <> substr(release, 1, 4)
             THEN error('UN/LOCODE release ' || release || ' is not of the year of the latest entry date, '
                        || (SELECT max(entry_date) FROM locations))
           ELSE true
         END AS ok
  FROM unlocode_release
),
checks AS (
  SELECT c.ok AND s.ok AND t.ok AND r.ok AS ok
  FROM country_check c, shape_check s, tie_check t, release_check r
),
country_rows AS (
  SELECT
    c.country AS code, c.country AS code_display, 'country' AS level, 0 AS depth,
    NULL::VARCHAR AS parent_code, c.name AS description, c.name AS description_full,
    c.country AS country_code, NULL::VARCHAR AS location_code,
    NULL::VARCHAR AS name_without_diacritics, NULL::VARCHAR[] AS alternative_names,
    NULL::VARCHAR AS subdivision_code, NULL::VARCHAR AS subdivision_name,
    NULL::VARCHAR AS function_code,
    NULL::BOOLEAN AS function_port, NULL::BOOLEAN AS function_rail, NULL::BOOLEAN AS function_road,
    NULL::BOOLEAN AS function_airport, NULL::BOOLEAN AS function_postal,
    NULL::BOOLEAN AS function_multimodal, NULL::BOOLEAN AS function_fixed_transport,
    NULL::BOOLEAN AS function_border_crossing,
    NULL::VARCHAR AS status, NULL::VARCHAR AS entry_date, NULL::VARCHAR AS coordinates,
    NULL::DOUBLE AS latitude, NULL::DOUBLE AS longitude, NULL::VARCHAR AS remarks,
    NULL::VARCHAR AS change_indicator
  FROM countries c
),
location_rows AS (
  SELECT
    r.country || r.location, r.country || ' ' || r.location, 'location', 1,
    r.country, r.name, c.name || ' › ' || r.name,
    r.country, r.location, r.name_wo, a.alternative_names,
    r.subdivision, s.name,
    r.fn,
    substr(r.fn, 1, 1) = '1', substr(r.fn, 2, 1) = '2', substr(r.fn, 3, 1) = '3',
    substr(r.fn, 4, 1) = '4', substr(r.fn, 5, 1) = '5', substr(r.fn, 6, 1) = '6',
    substr(r.fn, 7, 1) = '7', substr(r.fn, 8, 1) = 'B',
    r.status, r.entry_date, r.coordinates,
    CASE WHEN r.coordinates_ok
         THEN round((substr(r.coordinates, 1, 2)::INTEGER + substr(r.coordinates, 3, 2)::INTEGER / 60.0)
                    * CASE substr(r.coordinates, 5, 1) WHEN 'S' THEN -1 ELSE 1 END, 6) END,
    CASE WHEN r.coordinates_ok
         THEN round((substr(r.coordinates, 7, 3)::INTEGER + substr(r.coordinates, 10, 2)::INTEGER / 60.0)
                    * CASE substr(r.coordinates, 12, 1) WHEN 'W' THEN -1 ELSE 1 END, 6) END,
    r.remarks, r.change
  FROM ranked r
  JOIN countries c USING (country)
  LEFT JOIN alternatives a USING (country, location)
  LEFT JOIN subdivisions s ON s.country = r.country AND s.code = r.subdivision
  WHERE r.rn = 1
)
SELECT
  x.code, x.code_display, x.level, x.depth, x.parent_code, x.description, x.description_full,
  unlocode_release.release, 'unece' AS text_source,
  x.country_code, x.location_code, x.name_without_diacritics, x.alternative_names,
  x.subdivision_code, x.subdivision_name, x.function_code,
  x.function_port, x.function_rail, x.function_road, x.function_airport, x.function_postal,
  x.function_multimodal, x.function_fixed_transport, x.function_border_crossing,
  x.status, x.entry_date, x.coordinates, x.latitude, x.longitude, x.remarks, x.change_indicator
FROM (SELECT * FROM country_rows UNION ALL SELECT * FROM location_rows) x
CROSS JOIN unlocode_release
CROSS JOIN checks
WHERE checks.ok;
