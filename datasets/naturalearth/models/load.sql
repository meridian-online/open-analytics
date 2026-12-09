-- Natural Earth's countries (admin_0_countries) at three scales, 1:110m, 1:50m and 1:10m:
-- one row per country or territory Natural Earth draws, 177, 242 and 258 in release
-- 5.1.1, read from each shapefile with the spatial extension's ST_Read. Natural Earth's
-- land at 1:50m: one row per polygon of land, 1,420 of them. And Natural Earth's states
-- and provinces (admin_1_states_provinces) at 1:10m, 4,596 of them, keyed at the end of
-- this file.
--
-- The release is read from each archive's VERSION.txt and must be the one the
-- descriptors name, so a new release fails the run until a person updates the URLs, the
-- descriptors and this check together, as a new Census vintage does for FIPS. The
-- countries are release 5.1.1. Natural Earth serves land, a physical theme it has not
-- redrawn since, with the VERSION.txt of release 4.1.0, so land is held to 4.1.0.
--
-- iso_a3 is the key. Natural Earth sets ISO_A3 to -99 where ISO's code is disputed or
-- missing, and gives the code a map should use in ISO_A3_EH ("either here"): France and
-- Norway carry -99 in ISO_A3 and FRA and NOR in ISO_A3_EH. The key is Natural Earth's own
-- ADM0_A3 instead where ISO_A3_EH is -99 (Northern Cyprus CYN, Somaliland SOL, Kosovo KOS,
-- and at 1:50m Siachen Glacier KAS), and where ISO_A3_EH is another country's code: at
-- 1:50m the Indian Ocean Territories and the Ashmore and Cartier Islands carry Australia's
-- AUS, so they take IOA and ATC, and Australia, whose ADM0_A3 is AUS, keeps it. 1:10m
-- adds ten more places with no ISO_A3_EH (Bir Tawil BRT, the Spratly Islands PGA and
-- others) and four more territories that carry another's code: the Coral Sea Islands
-- (AUS) take CSI, Brazilian Island (BRA) BRI, Clipperton Island (FRA) CLP and the
-- Baykonur Cosmodrome (KAZ) KAB. So every country has a key and none is dropped. iso_a2
-- takes ISO_A2_EH the same way, and is NULL where Natural Earth has no code or the code is
-- another country's (AU for the Australian territories, and at 1:10m BR, FR and KZ).
--
-- The run fails on a missing or repeated key, an iso_a2 that is not two capitals, or a
-- shape that is missing or empty. Shapes are not tested for validity: Natural Earth's
-- outlines are drawn as published.

INSTALL spatial;
LOAD spatial;

CREATE OR REPLACE MACRO ne_release_of(path, expected) AS TABLE
WITH v AS (
  SELECT trim(line) AS release
  FROM read_csv(path,
                columns = {'line': 'VARCHAR'}, delim = chr(1), quote = '', escape = '',
                header = false)
  WHERE trim(line) <> ''
)
SELECT CASE WHEN count(*) <> 1 OR min(release) <> expected
            THEN error('Natural Earth release is not ' || expected || ': ' || path || ' says ' || coalesce(string_agg(release, ' | '), 'nothing') || '; update the fetch URLs, the descriptors and this check together')
            ELSE min(release) END AS release
FROM v;

-- The countries of one shapefile, keyed and checked as the header says.
CREATE OR REPLACE MACRO ne_countries_of(path) AS TABLE
WITH raw AS (
  SELECT
    *,
    -- ISO_A3_EH is this country's own code unless another country carries it too and
    -- this one's ADM0_A3 is not that code.
    ISO_A3_EH IS NOT NULL AND ISO_A3_EH <> '-99'
      AND (ADM0_A3 = ISO_A3_EH OR count(*) OVER (PARTITION BY ISO_A3_EH) = 1) AS own_iso
  FROM ST_Read(path)
),
keyed AS (
  SELECT
    CASE WHEN own_iso THEN ISO_A3_EH ELSE ADM0_A3 END AS iso_a3,
    CASE WHEN ISO_A2_EH IS NOT NULL AND ISO_A2_EH <> '-99'
              AND (own_iso OR ISO_A3_EH = '-99') THEN ISO_A2_EH END AS iso_a2,
    -- Natural Earth's own ISO_A3 and ISO_A2 (-99 for France) are left out: DuckDB's
    -- names ignore case, so they would stand beside the keys above under the same names.
    * EXCLUDE (ISO_A3, ISO_A2, own_iso)
  FROM raw
),
checked AS (
  SELECT
    CASE
      WHEN iso_a3 IS NULL OR NOT regexp_full_match(iso_a3, '[A-Z]{3}')
        THEN error('Natural Earth country without a three-letter key: ' || coalesce(ADMIN, '?') || ' (ISO_A3_EH ' || coalesce(ISO_A3_EH, 'NULL') || ', ADM0_A3 ' || coalesce(ADM0_A3, 'NULL') || ')')
      WHEN iso_a2 IS NOT NULL AND NOT regexp_full_match(iso_a2, '[A-Z]{2}')
        THEN error('Natural Earth country with a malformed ISO_A2_EH: ' || ADMIN || ' (' || iso_a2 || ')')
      WHEN geom IS NULL OR ST_IsEmpty(geom)
        THEN error('Natural Earth country with no shape: ' || ADMIN)
      WHEN count(*) OVER (PARTITION BY iso_a3) > 1
        THEN error('Natural Earth key repeated: ' || iso_a3)
      ELSE true
    END AS ok,
    *
  FROM keyed
)
SELECT * EXCLUDE (ok) FROM checked WHERE ok;

CREATE OR REPLACE TABLE ne_release AS
SELECT * FROM ne_release_of('build/naturalearth/countries/ne_110m_admin_0_countries.VERSION.txt', '5.1.1')
UNION ALL BY NAME
SELECT * FROM ne_release_of('build/naturalearth/countries_50m/ne_50m_admin_0_countries.VERSION.txt', '5.1.1')
UNION ALL BY NAME
SELECT * FROM ne_release_of('build/naturalearth/countries_10m/ne_10m_admin_0_countries.VERSION.txt', '5.1.1')
UNION ALL BY NAME
SELECT * FROM ne_release_of('build/naturalearth/land_50m/ne_50m_land.VERSION.txt', '4.1.0')
UNION ALL BY NAME
SELECT * FROM ne_release_of('build/naturalearth/states_provinces_10m/ne_10m_admin_1_states_provinces.VERSION.txt', '5.1.1');

CREATE OR REPLACE TABLE ne_countries AS
SELECT * FROM ne_countries_of('build/naturalearth/countries/ne_110m_admin_0_countries.shp');

CREATE OR REPLACE TABLE ne_countries_50m AS
SELECT * FROM ne_countries_of('build/naturalearth/countries_50m/ne_50m_admin_0_countries.shp');

CREATE OR REPLACE TABLE ne_countries_10m AS
SELECT * FROM ne_countries_of('build/naturalearth/countries_10m/ne_10m_admin_0_countries.shp');

-- Land has no code to key on. Each polygon is one row, keyed by land_id, its position in
-- Natural Earth's file counted from 1 (ST_Read's OGC_FID, counted from 0), which is the
-- same on every read of one release but not a name the polygon keeps across releases.
-- One row per polygon rather than one MultiPolygon row keeps each row's GeoJSON a few
-- hundred kilobytes at most and keeps min_zoom, the zoom from which a web map shows it.
-- Every row's featurecla is 'Land' and scalerank 0, so neither is kept. The run fails on
-- a missing or empty shape or a missing min_zoom.
CREATE OR REPLACE TABLE ne_land_50m AS
WITH checked AS (
  SELECT
    CASE
      WHEN geom IS NULL OR ST_IsEmpty(geom)
        THEN error('Natural Earth land polygon with no shape: ' || (OGC_FID + 1))
      WHEN min_zoom IS NULL
        THEN error('Natural Earth land polygon with no min_zoom: ' || (OGC_FID + 1))
      ELSE true
    END AS ok,
    OGC_FID + 1 AS land_id,
    min_zoom,
    geom
  FROM ST_Read('build/naturalearth/land_50m/ne_50m_land.shp')
)
SELECT land_id, min_zoom, geom FROM checked WHERE ok;

-- The states and provinces at 1:10m, the one scale at which Natural Earth draws them for
-- the whole world. The key is adm1_code, Natural Earth's own code for each division
-- (AUS-2654 for New South Wales). ISO 3166-2 cannot be the key: release 5.1.1 gives one
-- code to more than one row 60 times, 155 rows in all (the 17 cities of Metro Manila all
-- carry PH-MNL, Bosnia's nine cantons BA-BIH, Lord Howe Island New South Wales's AU-NSW),
-- and gives 189 rows a code of its own making in place of one: a code ending in ~
-- (XK-X01~, -99-X04~ for Northern Cyprus) or, once, AI-X00. iso_3166_2 keeps Natural
-- Earth's code and is NULL for those 189.
--
-- iso_a3 is the key of the country the division belongs to in countries_10m, found
-- through Natural Earth's ADM0_A3, which both files carry: a division of the Indian Ocean
-- Territories (Christmas Island) takes IOA, as its country does there. The run fails on a
-- missing or repeated adm1_code, an ADM0_A3 that is not a 1:10m country, an iso_3166_2
-- kept that is not two capitals, a hyphen and one to three capitals or digits, or a shape
-- that is missing or empty. Seven slivers carry no name in any language (adm1_code ending
-- +99?, such as a piece of Antarctica) and are kept, so the map has no hole.
CREATE OR REPLACE TABLE ne_states_provinces_10m AS
WITH raw AS (
  SELECT * FROM ST_Read('build/naturalearth/states_provinces_10m/ne_10m_admin_1_states_provinces.shp')
),
keyed AS (
  SELECT
    r.*,
    CASE WHEN r.iso_3166_2 IS NULL OR r.iso_3166_2 LIKE '%~'
              OR regexp_full_match(r.iso_3166_2, '[A-Z]{2}-X[0-9]+') THEN NULL
         ELSE r.iso_3166_2 END AS iso_3166_2_kept,
    c.iso_a3 AS country_iso_a3
  FROM raw r
  LEFT JOIN ne_countries_10m c ON c.ADM0_A3 = r.adm0_a3
),
checked AS (
  SELECT
    CASE
      WHEN adm1_code IS NULL OR trim(adm1_code) = ''
        THEN error('Natural Earth state or province without an adm1_code: ' || coalesce(name, '?') || ' (' || coalesce(adm0_a3, 'NULL') || ')')
      WHEN count(*) OVER (PARTITION BY adm1_code) > 1
        THEN error('Natural Earth state or province key repeated: ' || adm1_code)
      WHEN country_iso_a3 IS NULL
        THEN error('Natural Earth state or province ' || adm1_code || ' belongs to ' || coalesce(adm0_a3, 'NULL') || ', which is not a 1:10m country')
      WHEN iso_3166_2_kept IS NOT NULL AND NOT regexp_full_match(iso_3166_2_kept, '[A-Z]{2}-[A-Z0-9]{1,3}')
        THEN error('Natural Earth state or province with a malformed iso_3166_2: ' || adm1_code || ' (' || iso_3166_2_kept || ')')
      WHEN geom IS NULL OR ST_IsEmpty(geom)
        THEN error('Natural Earth state or province with no shape: ' || adm1_code)
      ELSE true
    END AS ok,
    *
  FROM keyed
)
SELECT * EXCLUDE (ok, iso_3166_2) RENAME (iso_3166_2_kept AS iso_3166_2) FROM checked WHERE ok;
