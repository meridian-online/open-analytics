-- abs/poa_2021_outlines: one row per 2021 Postal Area, with its outline as GeoJSON text
-- and one point to stand for it, from ABS's boundary file POA_2021_AUST_GDA2020, read
-- with the spatial extension's ST_Read.
--
-- THE OUTLINE is written as ABS draws it: nothing here simplifies, reprojects or repairs
-- it. Coordinates stay in the file's datum, GDA2020.
--
-- THE POINT. ABS publishes no centroid. latitude and longitude are the outline's
-- centroid, computed here in Australian Albers (EPSG:3577), the equal-area projection ABS
-- measures its areas in, and turned back into degrees. Averaging the degrees instead
-- moves it by up to 2.5 km. A centroid can fall outside its area, where the area is a
-- crescent or has a hole or several parts: then the point is one inside the area
-- (ST_PointOnSurface) and point_is_centroid is false, as Census moves its internal point.
-- Rounded to six decimal places, about 0.1 m; the run fails if a point as written is not
-- inside its outline.
--
-- THE SPECIAL PURPOSE CODES 9494 (no usual address), 9797 (migratory, offshore and
-- shipping) and ZZZZ (outside Australia) are not places. ABS gives them no outline, and
-- they are left out, as abs/poa_2021 leaves them out; the run fails if one has an outline.
--
-- The run also fails on a file in another datum, a file with no Postal Area, a code that
-- is not four digits, a repeated code, a name or linked-data identifier that does not
-- carry the row's code, or an outline that is missing, empty or not a Polygon or
-- MultiPolygon.

INSTALL spatial;
LOAD spatial;
-- Points and projections below are longitude first, as the file's are.
SET geometry_always_xy = true;

SELECT CASE WHEN contains(content, 'DATUM["GDA2020"') THEN 1
            ELSE error('Postal Area outlines are not in GDA2020, the datum the descriptor names: ' || content) END
FROM read_text('build/abs/outlines/POA_2021_AUST_GDA2020.prj');

CREATE OR REPLACE TABLE poa_2021_outlines_out AS
WITH src AS (
  SELECT POA_CODE21 AS poa_code, POA_NAME21 AS poa_name, LOCI_URI21 AS uri, geom,
         coalesce(POA_CODE21 IN ('9494', '9797', 'ZZZZ'), false) AS special
  FROM ST_Read('build/abs/outlines/POA_2021_AUST_GDA2020.shp')
),
checked AS (
  SELECT
    CASE
      WHEN special AND geom IS NOT NULL AND NOT ST_IsEmpty(geom)
        THEN error('Special purpose code with an outline, so it may now be a place: ' || poa_code)
      WHEN special THEN false
      WHEN poa_code IS NULL OR NOT regexp_full_match(poa_code, '[0-9]{4}')
        THEN error('Postal Area code is not four digits: ' || coalesce(poa_code, 'NULL'))
      WHEN count(*) OVER (PARTITION BY poa_code) > 1
        THEN error('Postal Area outlines repeat a code: ' || poa_code)
      WHEN poa_name IS DISTINCT FROM poa_code
           OR uri IS DISTINCT FROM 'http://linked.data.gov.au/dataset/asgsed3/POA/' || poa_code
        THEN error('Postal Area identifiers disagree: ' || poa_code || ', ' || coalesce(poa_name, 'NULL') || ', ' || coalesce(uri, 'NULL'))
      WHEN geom IS NULL OR ST_IsEmpty(geom)
        THEN error('Postal Area with no outline: ' || poa_code)
      WHEN ST_GeometryType(geom)::VARCHAR NOT IN ('POLYGON', 'MULTIPOLYGON')
        THEN error('Postal Area whose outline is not a Polygon or MultiPolygon: ' || poa_code)
      ELSE true
    END AS ok,
    poa_code,
    geom
  FROM src
),
projected AS (
  SELECT poa_code, geom, ST_Transform(geom, 'EPSG:7844', 'EPSG:3577') AS albers
  FROM checked
  WHERE ok
),
centred AS (
  SELECT poa_code, geom, albers, ST_Contains(albers, ST_Centroid(albers)) AS point_is_centroid
  FROM projected
),
pointed AS (
  SELECT
    poa_code, geom, point_is_centroid,
    ST_Transform(CASE WHEN point_is_centroid THEN ST_Centroid(albers) ELSE ST_PointOnSurface(albers) END,
                 'EPSG:3577', 'EPSG:7844') AS point
  FROM centred
)
SELECT
  CASE WHEN ST_Contains(geom, ST_Point(round(ST_X(point), 6), round(ST_Y(point), 6))) THEN poa_code
       ELSE error('Postal Area whose point is outside its outline: ' || poa_code) END AS poa_code,
  round(ST_Y(point), 6) AS latitude,
  round(ST_X(point), 6) AS longitude,
  point_is_centroid,
  'ASGS Edition 3 (2021)' AS release,
  ST_AsGeoJSON(geom) AS geom
FROM pointed;

SELECT CASE WHEN count(*) = 0 THEN error('Postal Area outlines file holds no Postal Area') ELSE 1 END
FROM poa_2021_outlines_out;
