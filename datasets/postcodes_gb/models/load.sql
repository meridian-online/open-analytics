-- Postcodes of England, Scotland and Wales: one row per postcode, live or terminated,
-- from the ONS Postcode Directory's national file and three of its name lookups.
--
--   * Data/ONSPD_<MON>_<YEAR>_UK.csv, one row per UK postcode, 55 columns. Every column
--     is read as text, so a zero-padded northing keeps its digits until it is cast.
--   * Documents/CTRY ..., RGN ... and LAD ... .csv, ONS's names for the country, region
--     and local authority district codes.
--
-- ROWS LEFT OUT. ONS's licence excludes Northern Ireland's rows (postcodes starting BT)
-- from the open grant, and nothing ONS states covers the rows of the Channel Islands
-- (GY, JE) and the Isle of Man (IM). The table keeps only rows whose country code is
-- England's, Scotland's or Wales's, and three guards hold that line, each failing the run:
--
--   1. In the source, the rows whose postcode starts BT and the rows whose country code
--      is Northern Ireland's (N92000002) must be the same rows; likewise GY and JE with
--      the Channel Islands' code (L93000001) and IM with the Isle of Man's (M83000003).
--      A file where prefix and country disagree is refused, since the country filter
--      alone would then let a row through.
--   2. The built table holds no postcode starting BT, GY, JE or IM and no country code
--      but the three. Asserted at the end of this model, and again on the exported
--      Parquet by the check_no_excluded_rows step.
--   3. A country code this model does not know is refused, not passed through.
--
-- The source rows sit in a temporary table for the length of this model, so the rows
-- left out are never written to the Protocol's database.
--
-- COLUMNS NOT READ. Only the columns named below are read. The Output Area
-- Classification and deprivation columns (oac01ind, oac11ind, oac21ind, imd20ind,
-- imd25ind) are never selected.
--
-- VINTAGES. ONS names a column for the vintage of its geography (lad26cd, lsoa21cd) and
-- a lookup's columns for the lookup's (LAD25CD). Each column is named here, and a file
-- that lacks one fails the run, so a release that moves a vintage is refused until a
-- person maps it.
--
-- The run also fails on: more or fewer than one national file, or a file name the
-- release cannot be read from; a row with no postcode, a postcode of another shape, or
-- one whose three forms (pcd7, pcd8, pcds) disagree; a repeated postcode; a date that is
-- not YYYYMM; a user type other than 0 or 1; a grid quality ONS does not use; a position
-- that disagrees with its grid quality or lies outside Great Britain's range; a code
-- repeated in a lookup; and a country, region or local authority code with no name.

-- 1. Every column the model reads must be in its file.
CREATE OR REPLACE TEMP TABLE onspd_headers AS
WITH need(file, col) AS (
  SELECT 'national file', unnest(['pcd7', 'pcd8', 'pcds', 'dointr', 'doterm', 'usrtypind', 'east1m',
    'north1m', 'gridind', 'lat', 'long', 'ctry26cd', 'rgn26cd', 'lad26cd', 'wd26cd', 'pcon24cd',
    'oa21cd', 'lsoa21cd', 'msoa21cd', 'ruc21ind'])
  UNION ALL SELECT 'country lookup', unnest(['CTRY25CD', 'CTRY25NM'])
  UNION ALL SELECT 'region lookup', unnest(['RGN25CD', 'RGN25NM'])
  UNION ALL SELECT 'local authority lookup', unnest(['LAD25CD', 'LAD25NM'])
),
have AS (
  SELECT 'national file' AS file, column_name AS col
  FROM (DESCRIBE SELECT * FROM read_csv('build/onspd/national/Data/ONSPD_*_UK.csv', header = true, all_varchar = true))
  UNION ALL
  SELECT 'country lookup', column_name
  FROM (DESCRIBE SELECT * FROM read_csv('build/onspd/names/Documents/CTRY Country names and codes UK as at *.csv', header = true, all_varchar = true))
  UNION ALL
  SELECT 'region lookup', column_name
  FROM (DESCRIBE SELECT * FROM read_csv('build/onspd/names/Documents/RGN Region names and codes EN as at *.csv', header = true, all_varchar = true))
  UNION ALL
  SELECT 'local authority lookup', column_name
  FROM (DESCRIBE SELECT * FROM read_csv('build/onspd/names/Documents/LAD Local Authority District names and codes UK as at *.csv', header = true, all_varchar = true))
)
SELECT CASE WHEN count(*) > 0
            THEN error('a source column is missing, so this release needs its columns mapped by a person: '
                       || string_agg(file || ' ' || col, ', ' ORDER BY file, col))
            ELSE true END AS ok
FROM need
WHERE NOT EXISTS (SELECT 1 FROM have WHERE have.file = need.file AND have.col = need.col);

-- 2. The national file, read once: the columns the table is built from and no others.
CREATE OR REPLACE TEMP TABLE onspd_source AS
SELECT
  nullif(trim(pcd7), '') AS pcd7, nullif(trim(pcd8), '') AS pcd8, nullif(trim(pcds), '') AS pcds,
  nullif(trim(dointr), '') AS dointr, nullif(trim(doterm), '') AS doterm,
  nullif(trim(usrtypind), '') AS usrtypind,
  nullif(trim(east1m), '') AS east1m, nullif(trim(north1m), '') AS north1m,
  nullif(trim(gridind), '') AS gridind, nullif(trim(lat), '') AS lat, nullif(trim(long), '') AS long,
  nullif(trim(ctry26cd), '') AS ctry26cd, nullif(trim(rgn26cd), '') AS rgn26cd,
  nullif(trim(lad26cd), '') AS lad26cd, nullif(trim(wd26cd), '') AS wd26cd,
  nullif(trim(pcon24cd), '') AS pcon24cd, nullif(trim(oa21cd), '') AS oa21cd,
  nullif(trim(lsoa21cd), '') AS lsoa21cd, nullif(trim(msoa21cd), '') AS msoa21cd,
  nullif(trim(ruc21ind), '') AS ruc21ind,
  filename
FROM read_csv('build/onspd/national/Data/ONSPD_*_UK.csv', header = true, all_varchar = true, filename = true);

-- 3. Guards 3 and 1, in that order, over every source row, and the release from the
-- file's name. `area` is the test both guards share: the postcode's leading letters.
CREATE OR REPLACE TEMP TABLE onspd_guards AS
WITH flagged AS (
  SELECT
    pcds, ctry26cd, filename,
    upper(coalesce(pcds, '')) LIKE 'BT%' AS is_bt,
    upper(coalesce(pcds, '')) LIKE 'GY%' OR upper(coalesce(pcds, '')) LIKE 'JE%' AS is_gy_je,
    upper(coalesce(pcds, '')) LIKE 'IM%' AS is_im,
    replace(coalesce(pcd7, ''), ' ', '') <> replace(coalesce(pcds, ''), ' ', '')
      OR replace(coalesce(pcd8, ''), ' ', '') <> replace(coalesce(pcds, ''), ' ', '') AS forms_differ
  FROM onspd_source
)
SELECT
  CASE
    WHEN count(*) = 0 THEN error('the national file holds no rows')
    WHEN count(DISTINCT filename) <> 1
      THEN error('expected one national file, found ' || count(DISTINCT filename))
    WHEN count(*) FILTER (WHERE pcds IS NULL) > 0 THEN error('the national file holds a row with no postcode')
    WHEN count(*) FILTER (WHERE forms_differ) > 0
      THEN error('postcode whose pcd7, pcd8 and pcds forms disagree: ' || min(pcds) FILTER (WHERE forms_differ))
    -- Guard 3: a country code the model does not know.
    WHEN count(*) FILTER (WHERE ctry26cd IS NULL OR ctry26cd NOT IN
           ('E92000001', 'S92000003', 'W92000004', 'N92000002', 'L93000001', 'M83000003')) > 0
      THEN error('unknown country code: '
                 || coalesce(min(ctry26cd) FILTER (WHERE ctry26cd NOT IN
                      ('E92000001', 'S92000003', 'W92000004', 'N92000002', 'L93000001', 'M83000003')), 'blank')
                 || ' on '
                 || min(pcds) FILTER (WHERE ctry26cd IS NULL OR ctry26cd NOT IN
                      ('E92000001', 'S92000003', 'W92000004', 'N92000002', 'L93000001', 'M83000003')))
    -- Guard 1: prefix and country must pick out the same rows.
    WHEN count(*) FILTER (WHERE is_bt AND ctry26cd <> 'N92000002') > 0
      THEN error('postcode starting BT whose country code is not Northern Ireland''s (N92000002): '
                 || min(pcds) FILTER (WHERE is_bt AND ctry26cd <> 'N92000002'))
    WHEN count(*) FILTER (WHERE ctry26cd = 'N92000002' AND NOT is_bt) > 0
      THEN error('Northern Ireland row (N92000002) whose postcode does not start BT: '
                 || min(pcds) FILTER (WHERE ctry26cd = 'N92000002' AND NOT is_bt))
    WHEN count(*) FILTER (WHERE is_gy_je AND ctry26cd <> 'L93000001') > 0
      THEN error('postcode starting GY or JE whose country code is not the Channel Islands'' (L93000001): '
                 || min(pcds) FILTER (WHERE is_gy_je AND ctry26cd <> 'L93000001'))
    WHEN count(*) FILTER (WHERE ctry26cd = 'L93000001' AND NOT is_gy_je) > 0
      THEN error('Channel Islands row (L93000001) whose postcode does not start GY or JE: '
                 || min(pcds) FILTER (WHERE ctry26cd = 'L93000001' AND NOT is_gy_je))
    WHEN count(*) FILTER (WHERE is_im AND ctry26cd <> 'M83000003') > 0
      THEN error('postcode starting IM whose country code is not the Isle of Man''s (M83000003): '
                 || min(pcds) FILTER (WHERE is_im AND ctry26cd <> 'M83000003'))
    WHEN count(*) FILTER (WHERE ctry26cd = 'M83000003' AND NOT is_im) > 0
      THEN error('Isle of Man row (M83000003) whose postcode does not start IM: '
                 || min(pcds) FILTER (WHERE ctry26cd = 'M83000003' AND NOT is_im))
    WHEN count(*) - count(DISTINCT pcds) > 0 THEN error('the national file repeats a postcode')
    ELSE true
  END AS ok,
  any_value(filename) AS filename
FROM flagged;

CREATE OR REPLACE TEMP TABLE onspd_release AS
SELECT CASE
         WHEN NOT ok THEN NULL
         WHEN mon IS NULL OR year = ''
           THEN error('national file name does not parse as ONSPD_<MON>_<YEAR>_UK.csv: ' || filename)
         ELSE mon || ' ' || year
       END AS release
FROM (
  SELECT ok, filename,
         regexp_extract(filename, 'ONSPD_[A-Z]{3}_([0-9]{4})_UK\.csv$', 1) AS year,
         CASE regexp_extract(filename, 'ONSPD_([A-Z]{3})_[0-9]{4}_UK\.csv$', 1)
           WHEN 'JAN' THEN 'January' WHEN 'FEB' THEN 'February' WHEN 'MAR' THEN 'March'
           WHEN 'APR' THEN 'April' WHEN 'MAY' THEN 'May' WHEN 'JUN' THEN 'June'
           WHEN 'JUL' THEN 'July' WHEN 'AUG' THEN 'August' WHEN 'SEP' THEN 'September'
           WHEN 'OCT' THEN 'October' WHEN 'NOV' THEN 'November' WHEN 'DEC' THEN 'December'
         END AS mon
  FROM onspd_guards
);

-- 4. ONS's names. The local authority lookup covers the UK; only England's, Scotland's
-- and Wales's districts are read from it, so no Northern Ireland name can be joined.
CREATE OR REPLACE TEMP TABLE onspd_names AS
WITH listed AS (
  SELECT 'country' AS kind, trim(CTRY25CD) AS code, trim(CTRY25NM) AS name
  FROM read_csv('build/onspd/names/Documents/CTRY Country names and codes UK as at *.csv', header = true, all_varchar = true)
  WHERE trim(CTRY25CD) IN ('E92000001', 'S92000003', 'W92000004')
  UNION ALL
  SELECT 'region', trim(RGN25CD), trim(RGN25NM)
  FROM read_csv('build/onspd/names/Documents/RGN Region names and codes EN as at *.csv', header = true, all_varchar = true)
  WHERE trim(RGN25CD) <> ''
  UNION ALL
  SELECT 'local authority', trim(LAD25CD), trim(LAD25NM)
  FROM read_csv('build/onspd/names/Documents/LAD Local Authority District names and codes UK as at *.csv', header = true, all_varchar = true)
  WHERE regexp_matches(trim(LAD25CD), '^[ESW]')
),
checked AS (
  SELECT CASE
           WHEN (SELECT count(*) FROM (SELECT kind, code FROM listed GROUP BY ALL HAVING count(*) > 1)) > 0
             THEN error('a name lookup repeats a code: '
                        || (SELECT min(kind || ' ' || code) FROM (SELECT kind, code FROM listed GROUP BY ALL HAVING count(*) > 1)))
           WHEN (SELECT count(*) FROM listed WHERE name IS NULL OR name = '') > 0
             THEN error('a name lookup lists a code with no name: '
                        || (SELECT min(kind || ' ' || code) FROM listed WHERE name IS NULL OR name = ''))
           ELSE true END AS ok
)
SELECT listed.* FROM listed CROSS JOIN checked WHERE checked.ok;

-- 5. The table: England's, Scotland's and Wales's rows, each field checked as it is read.
CREATE OR REPLACE TABLE postcodes_gb_out AS
WITH kept AS (
  SELECT s.*, s.gridind = '9' AS unplaced
  FROM onspd_source s
  WHERE s.ctry26cd IN ('E92000001', 'S92000003', 'W92000004')
),
shaped AS (
  SELECT
    CASE WHEN pcds IS NULL OR NOT regexp_full_match(pcds, '([A-Z]{1,2}[0-9][0-9A-Z]?|GIR|NPT) [0-9][A-Z]{2}')
           THEN error('postcode of an unexpected shape: ' || pcds)
         ELSE pcds END AS postcode,
    CASE WHEN dointr IS NULL OR NOT regexp_full_match(dointr, '[0-9]{4}(0[1-9]|1[0-2])')
           THEN error('date of introduction is not YYYYMM on ' || pcds || ': ' || coalesce(dointr, 'blank'))
         ELSE substr(dointr, 1, 4) || '-' || substr(dointr, 5, 2) END AS date_introduced,
    CASE WHEN doterm IS NULL THEN NULL
         WHEN NOT regexp_full_match(doterm, '[0-9]{4}(0[1-9]|1[0-2])')
           THEN error('date of termination is not YYYYMM on ' || pcds || ': ' || doterm)
         ELSE substr(doterm, 1, 4) || '-' || substr(doterm, 5, 2) END AS date_terminated,
    CASE usrtypind WHEN '0' THEN 'small' WHEN '1' THEN 'large'
         ELSE error('user type is not 0 or 1 on ' || pcds || ': ' || coalesce(usrtypind, 'blank')) END AS user_type,
    CASE WHEN gridind IS NULL OR NOT regexp_full_match(gridind, '[1-689]')
           THEN error('grid quality is not one ONS uses (1 to 6, 8, 9) on ' || pcds || ': ' || coalesce(gridind, 'blank'))
         WHEN unplaced AND (east1m IS NOT NULL OR north1m IS NOT NULL
                            OR try_cast(lat AS DOUBLE) IS DISTINCT FROM 99.999999
                            OR try_cast(long AS DOUBLE) IS DISTINCT FROM 0)
           THEN error('postcode with grid quality 9 (no position) that carries a position: ' || pcds)
         WHEN NOT unplaced AND (try_cast(east1m AS INTEGER) IS NULL OR try_cast(north1m AS INTEGER) IS NULL
                                OR try_cast(lat AS DOUBLE) IS NULL OR try_cast(long AS DOUBLE) IS NULL)
           THEN error('postcode with a grid quality below 9 and no position: ' || pcds)
         WHEN NOT unplaced AND (try_cast(lat AS DOUBLE) NOT BETWEEN 49 AND 61.5
                                OR try_cast(long AS DOUBLE) NOT BETWEEN -9.5 AND 2.5
                                OR try_cast(east1m AS INTEGER) NOT BETWEEN 0 AND 700000
                                OR try_cast(north1m AS INTEGER) NOT BETWEEN 0 AND 1300000)
           THEN error('position outside Great Britain''s range on ' || pcds)
         ELSE gridind::INTEGER END AS grid_quality,
    CASE WHEN unplaced THEN NULL ELSE try_cast(east1m AS INTEGER) END AS easting,
    CASE WHEN unplaced THEN NULL ELSE try_cast(north1m AS INTEGER) END AS northing,
    CASE WHEN unplaced THEN NULL ELSE try_cast(lat AS DOUBLE) END AS latitude,
    CASE WHEN unplaced THEN NULL ELSE try_cast(long AS DOUBLE) END AS longitude,
    doterm IS NULL AS live,
    ctry26cd AS country_code,
    -- ONS's pseudo codes (a letter and eight nines, and ZZZ9 in the rural-urban column)
    -- mean "not applicable" and become NULL.
    CASE WHEN regexp_full_match(rgn26cd, '[A-Z]9{8}') THEN NULL ELSE rgn26cd END AS region_code,
    CASE WHEN regexp_full_match(lad26cd, '[A-Z]9{8}') THEN NULL ELSE lad26cd END AS local_authority_code,
    CASE WHEN regexp_full_match(wd26cd, '[A-Z]9{8}') THEN NULL ELSE wd26cd END AS ward_code,
    CASE WHEN regexp_full_match(pcon24cd, '[A-Z]9{8}') THEN NULL ELSE pcon24cd END AS constituency_code,
    CASE WHEN regexp_full_match(oa21cd, '[A-Z]9{8}') THEN NULL ELSE oa21cd END AS oa21_code,
    CASE WHEN regexp_full_match(lsoa21cd, '[A-Z]9{8}') THEN NULL ELSE lsoa21cd END AS lsoa21_code,
    CASE WHEN regexp_full_match(msoa21cd, '[A-Z]9{8}') THEN NULL ELSE msoa21cd END AS msoa21_code,
    CASE WHEN ruc21ind = 'ZZZ9' THEN NULL ELSE ruc21ind END AS rural_urban_2021
  FROM kept
)
SELECT
  p.postcode,
  replace(p.postcode, ' ', '') AS postcode_compact,
  split_part(p.postcode, ' ', 1) AS outcode,
  p.live, p.date_introduced, p.date_terminated, p.user_type,
  p.easting, p.northing, p.grid_quality, p.latitude, p.longitude,
  p.country_code,
  CASE WHEN c.name IS NULL
         THEN error('country code with no name in ONS''s country lookup: ' || p.country_code)
       ELSE c.name END AS country,
  p.region_code,
  CASE WHEN p.region_code IS NOT NULL AND r.name IS NULL
         THEN error('region code with no name in ONS''s region lookup: ' || p.region_code || ' on ' || p.postcode)
       ELSE r.name END AS region,
  p.local_authority_code,
  CASE WHEN p.local_authority_code IS NOT NULL AND l.name IS NULL
         THEN error('local authority code with no name in ONS''s local authority lookup: '
                    || p.local_authority_code || ' on ' || p.postcode)
       ELSE l.name END AS local_authority,
  p.ward_code, p.constituency_code, p.oa21_code, p.lsoa21_code, p.msoa21_code,
  p.rural_urban_2021,
  rel.release
FROM shaped p
CROSS JOIN onspd_release rel
LEFT JOIN onspd_names c ON c.kind = 'country' AND c.code = p.country_code
LEFT JOIN onspd_names r ON r.kind = 'region' AND r.code = p.region_code
LEFT JOIN onspd_names l ON l.kind = 'local authority' AND l.code = p.local_authority_code;

-- 6. Guard 2, on the table as built: no excluded row, no country but the three.
CREATE OR REPLACE TEMP TABLE onspd_built_guard AS
SELECT CASE
         WHEN count(*) = 0 THEN error('the built table holds no rows')
         WHEN count(*) FILTER (WHERE regexp_matches(upper(postcode), '^(BT|GY|JE|IM)')
                                  OR regexp_matches(upper(postcode_compact), '^(BT|GY|JE|IM)')) > 0
           THEN error('the built table holds a postcode starting BT, GY, JE or IM: '
                      || min(postcode) FILTER (WHERE regexp_matches(upper(postcode), '^(BT|GY|JE|IM)')
                                                  OR regexp_matches(upper(postcode_compact), '^(BT|GY|JE|IM)')))
         WHEN count(*) FILTER (WHERE country_code IS NULL
                                  OR country_code NOT IN ('E92000001', 'S92000003', 'W92000004')) > 0
           THEN error('the built table holds a country code other than England''s, Scotland''s or Wales''s')
         WHEN count(*) - count(DISTINCT postcode) > 0 THEN error('the built table repeats a postcode')
         ELSE true END AS ok
FROM postcodes_gb_out;

DROP TABLE onspd_source;
