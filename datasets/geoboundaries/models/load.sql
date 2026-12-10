-- geoBoundaries' simplified divisions at ADM2 and ADM3, release 8.0, as
-- scripts/fetch_boundaries.py wrote them: boundaries.json, one row per country file and
-- level (its metaData.json), and shapes.json, one row per division of each country file
-- whose licence is published.
--
-- THE LICENCE. Each country file keeps the licence its source released it under
-- (boundaryLicense). licences.json gives the identifier it publishes under, or null where
-- it is not published; the fetch read the same file to decide what to fetch, and the run
-- fails here if the licence it recorded is not the one licences.json gives now.
--
-- THE KEY is shape_id, geoBoundaries' own id for each division (shapeID: the country
-- file's number, B, and a number for the shape). It is unique within each level of this
-- release, and the run fails on a missing or repeated one, but a new release may change
-- it.
--
-- iso_3166_2 keeps geoBoundaries' shapeISO where it has ISO 3166-2's shape (two capitals,
-- a hyphen and one to three capitals or digits), and is NULL otherwise ('None', blank),
-- as for nearly every division below the first level, which ISO 3166-2 does not name.
-- Where geoBoundaries gives a code at ADM2 or ADM3 it is usually the first-level
-- division's that holds it, so it repeats. geoBoundaries says shapeISO conforms to ISO
-- 3166-2 where possible but not always.
--
-- The run fails on a country code that is not three capitals, a country file repeated at
-- one level, a published country file with no source or for more than one year, a
-- division whose country file is not published or whose country or level is not its
-- file's, and a shape that is missing or not a Polygon or MultiPolygon.

CREATE OR REPLACE TABLE gb_licences AS
WITH doc AS (
  SELECT content::JSON -> 'licences' AS l FROM read_text('licences.json')
)
SELECT
  k AS boundary_licence,
  json_extract_string(l, '$."' || replace(k, '"', '\"') || '".licence') AS licence
FROM doc, unnest(json_keys(l)) AS t(k);

CREATE OR REPLACE TABLE gb_boundaries AS
WITH raw AS (
  SELECT *
  FROM read_json('build/geoboundaries/boundaries.json',
                 format = 'newline_delimited',
                 columns = {
                   'level': 'VARCHAR', 'boundaryID': 'VARCHAR', 'boundaryISO': 'VARCHAR',
                   'boundaryName': 'VARCHAR', 'boundaryType': 'VARCHAR',
                   'boundaryCanonical': 'VARCHAR', 'boundaryYearRepresented': 'VARCHAR',
                   'boundarySource': 'VARCHAR', 'boundarySourceURL': 'VARCHAR',
                   'boundaryLicense': 'VARCHAR', 'licenseSource': 'VARCHAR',
                   'licence': 'VARCHAR'
                 })
),
checked AS (
  SELECT
    CASE
      WHEN NOT EXISTS (SELECT 1 FROM gb_licences l WHERE l.boundary_licence = r.boundaryLicense)
        THEN error('geoBoundaries licence not in licences.json: ' || coalesce(r.boundaryLicense, 'NULL') || ' (' || coalesce(r.boundaryID, '?') || ')')
      WHEN r.licence IS DISTINCT FROM (SELECT l.licence FROM gb_licences l WHERE l.boundary_licence = r.boundaryLicense)
        THEN error('geoBoundaries boundary ' || r.boundaryID || ' was fetched as ' || coalesce(r.licence, 'not published') || ', but licences.json now gives ' || r.boundaryLicense || ' another identifier; run the fetch again')
      WHEN r.boundaryISO IS NULL OR NOT regexp_full_match(r.boundaryISO, '[A-Z]{3}')
        THEN error('geoBoundaries boundary without a three-letter country code: ' || coalesce(r.boundaryID, '?') || ' (' || coalesce(r.boundaryISO, 'NULL') || ')')
      WHEN r.boundaryType IS DISTINCT FROM r.level
        THEN error('geoBoundaries boundary ' || r.boundaryID || ' is ' || coalesce(r.boundaryType, 'NULL') || ', not ' || r.level)
      WHEN count(*) OVER (PARTITION BY r.level, r.boundaryISO) > 1
        THEN error('geoBoundaries country file repeated: ' || r.boundaryISO || ' ' || r.level)
      WHEN count(*) OVER (PARTITION BY r.boundaryID) > 1
        THEN error('geoBoundaries boundaryID repeated: ' || r.boundaryID)
      WHEN r.licence IS NOT NULL AND (r.boundarySource IS NULL OR trim(r.boundarySource) = '')
        THEN error('geoBoundaries boundary ' || r.boundaryID || ' is published under ' || r.licence || ' but names no source to attribute')
      WHEN r.licence IS NOT NULL AND NOT regexp_full_match(coalesce(r.boundaryYearRepresented, ''), '(19|20)[0-9]{2}')
        THEN error('geoBoundaries boundary ' || r.boundaryID || ' represents ' || coalesce(r.boundaryYearRepresented, 'no year') || ', not one year')
      ELSE true
    END AS ok,
    r.*
  FROM raw r
)
SELECT * EXCLUDE (ok) FROM checked WHERE ok;

CREATE OR REPLACE TABLE gb_divisions AS
WITH raw AS (
  SELECT *
  FROM read_json('build/geoboundaries/shapes.json',
                 format = 'newline_delimited',
                 columns = {
                   'level': 'VARCHAR', 'boundaryID': 'VARCHAR', 'shapeID': 'VARCHAR',
                   'shapeName': 'VARCHAR', 'shapeISO': 'VARCHAR', 'shapeGroup': 'VARCHAR',
                   'shapeType': 'VARCHAR', 'geometry': 'VARCHAR'
                 })
),
joined AS (
  SELECT
    s.*,
    b.boundaryISO,
    b.licence,
    nullif(trim(s.shapeISO), '') AS iso_raw
  FROM raw s
  LEFT JOIN gb_boundaries b ON b.boundaryID = s.boundaryID AND b.level = s.level
),
checked AS (
  SELECT
    CASE
      WHEN shapeID IS NULL OR trim(shapeID) = ''
        THEN error('geoBoundaries division without a shapeID: ' || coalesce(shapeName, '?') || ' (' || coalesce(boundaryID, '?') || ')')
      WHEN count(*) OVER (PARTITION BY level, shapeID) > 1
        THEN error('geoBoundaries shapeID repeated at ' || level || ': ' || shapeID)
      WHEN boundaryISO IS NULL
        THEN error('geoBoundaries division ' || shapeID || ' belongs to ' || coalesce(boundaryID, 'NULL') || ', which is no country file at ' || level)
      WHEN licence IS NULL
        THEN error('geoBoundaries division ' || shapeID || ' belongs to ' || boundaryID || ', whose licence is not published')
      WHEN shapeGroup IS DISTINCT FROM boundaryISO OR shapeType IS DISTINCT FROM level
        THEN error('geoBoundaries division ' || shapeID || ' is ' || coalesce(shapeGroup, 'NULL') || ' ' || coalesce(shapeType, 'NULL') || ' in the file of ' || boundaryISO || ' ' || level)
      WHEN geometry IS NULL
           OR coalesce(json_extract_string(geometry, '$.type'), '') NOT IN ('Polygon', 'MultiPolygon')
        THEN error('geoBoundaries division with no Polygon or MultiPolygon shape: ' || shapeID)
      ELSE true
    END AS ok,
    *
  FROM joined
)
SELECT
  level,
  shapeID AS shape_id,
  boundaryISO AS iso_a3,
  CASE WHEN regexp_full_match(iso_raw, '[A-Z]{2}-[A-Z0-9]{1,3}') THEN iso_raw END AS iso_3166_2,
  nullif(trim(shapeName), '') AS name,
  boundaryID AS boundary_id,
  geometry AS geom
FROM checked
WHERE ok;
