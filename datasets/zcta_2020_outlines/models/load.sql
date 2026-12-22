-- census/zcta_2020_outlines: one row per 2020 ZIP Code Tabulation Area (ZCTA), with its
-- outline as GeoJSON text, from Census's cartographic boundary file at 1:500,000,
-- cb_2020_us_zcta520_500k, read with the spatial extension's ST_Read.
--
-- The outline is written as Census draws it. Census has already generalised it for maps
-- and clipped it to a simplified coastline, and nothing here simplifies, reprojects or
-- repairs it. Coordinates stay in the file's datum, NAD83.
--
-- The file's other columns are left out: GEOID20 and NAME20 repeat the code, AFFGEOID20
-- and the areas are in census/zcta_2020, and LSAD20 is one value.
--
-- The run fails on a file in another datum, a file with no rows, a code that is not five
-- digits, a repeated code, a GEOID20 or AFFGEOID20 that does not carry the row's code, or
-- an outline that is missing, empty or not a Polygon or MultiPolygon.

INSTALL spatial;
LOAD spatial;

SELECT CASE WHEN contains(content, 'DATUM["D_North_American_1983"') THEN 1
            ELSE error('ZCTA outlines are not in NAD83, the datum the descriptor names: ' || content) END
FROM read_text('build/census/outlines/cb_2020_us_zcta520_500k.prj');

CREATE OR REPLACE TABLE zcta_2020_outlines_out AS
WITH src AS (
  SELECT ZCTA5CE20 AS zcta, GEOID20 AS geoid, AFFGEOID20 AS geoid_full, geom
  FROM ST_Read('build/census/outlines/cb_2020_us_zcta520_500k.shp')
),
checked AS (
  SELECT
    CASE
      WHEN zcta IS NULL OR NOT regexp_full_match(zcta, '[0-9]{5}')
        THEN error('ZCTA code is not five digits: ' || coalesce(zcta, 'NULL'))
      WHEN count(*) OVER (PARTITION BY zcta) > 1
        THEN error('ZCTA outlines repeat a code: ' || zcta)
      WHEN geoid IS DISTINCT FROM zcta OR geoid_full IS DISTINCT FROM '860Z200US' || zcta
        THEN error('ZCTA identifiers disagree: ' || zcta || ', ' || coalesce(geoid, 'NULL') || ', ' || coalesce(geoid_full, 'NULL'))
      WHEN geom IS NULL OR ST_IsEmpty(geom)
        THEN error('ZCTA with no outline: ' || zcta)
      WHEN ST_GeometryType(geom)::VARCHAR NOT IN ('POLYGON', 'MULTIPOLYGON')
        THEN error('ZCTA whose outline is not a Polygon or MultiPolygon: ' || zcta)
      ELSE true
    END AS ok,
    zcta,
    geom
  FROM src
)
SELECT
  zcta,
  '2020 Cartographic Boundary Files' AS release,
  ST_AsGeoJSON(geom) AS geom
FROM checked
WHERE ok;

SELECT CASE WHEN count(*) = 0 THEN error('ZCTA outlines file holds no rows') ELSE 1 END
FROM zcta_2020_outlines_out;
