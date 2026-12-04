-- Natural Earth's countries (admin_0_countries) at two scales, 1:110m and 1:50m: one row
-- per country or territory Natural Earth draws, 177 and 242 in release 5.1.1, read from
-- each shapefile with the spatial extension's ST_Read.
--
-- The release is read from each archive's VERSION.txt and must be the one the
-- descriptors name (5.1.1), so a new release fails the run until a person updates the
-- URLs, the descriptors and this check together, as a new Census vintage does for FIPS.
--
-- iso_a3 is the key. Natural Earth sets ISO_A3 to -99 where ISO's code is disputed or
-- missing, and gives the code a map should use in ISO_A3_EH ("either here"): France and
-- Norway carry -99 in ISO_A3 and FRA and NOR in ISO_A3_EH. The key is Natural Earth's own
-- ADM0_A3 instead where ISO_A3_EH is -99 (Northern Cyprus CYN, Somaliland SOL, Kosovo KOS,
-- and at 1:50m Siachen Glacier KAS), and where ISO_A3_EH is another country's code: at
-- 1:50m the Indian Ocean Territories and the Ashmore and Cartier Islands carry Australia's
-- AUS, so they take IOA and ATC, and Australia, whose ADM0_A3 is AUS, keeps it. So every
-- country has a key and none is dropped. iso_a2 takes ISO_A2_EH the same way, and is NULL
-- where Natural Earth has no code or the code is another country's (AU for those two).
--
-- The run fails on a missing or repeated key, an iso_a2 that is not two capitals, or a
-- shape that is missing or empty. Shapes are not tested for validity: Natural Earth's
-- outlines are drawn as published.

INSTALL spatial;
LOAD spatial;

CREATE OR REPLACE MACRO ne_release_of(path) AS TABLE
WITH v AS (
  SELECT trim(line) AS release
  FROM read_csv(path,
                columns = {'line': 'VARCHAR'}, delim = chr(1), quote = '', escape = '',
                header = false)
  WHERE trim(line) <> ''
)
SELECT CASE WHEN count(*) <> 1 OR min(release) <> '5.1.1'
            THEN error('Natural Earth release is not 5.1.1: ' || path || ' says ' || coalesce(string_agg(release, ' | '), 'nothing') || '; update the fetch URLs, the descriptors and this check together')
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
SELECT * FROM ne_release_of('build/naturalearth/countries/ne_110m_admin_0_countries.VERSION.txt')
UNION ALL BY NAME
SELECT * FROM ne_release_of('build/naturalearth/countries_50m/ne_50m_admin_0_countries.VERSION.txt');

CREATE OR REPLACE TABLE ne_countries AS
SELECT * FROM ne_countries_of('build/naturalearth/countries/ne_110m_admin_0_countries.shp');

CREATE OR REPLACE TABLE ne_countries_50m AS
SELECT * FROM ne_countries_of('build/naturalearth/countries_50m/ne_50m_admin_0_countries.shp');
