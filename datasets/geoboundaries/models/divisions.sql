-- One table per level: one row per division geoBoundaries draws at that level for a
-- country whose boundary is published, keyed on shape_id, with its country's ISO 3166-1
-- alpha-3 code, its ISO 3166-2 code where geoBoundaries gives one in ISO's shape, its
-- name, what the country calls divisions at that level, the source, licence and year of
-- its country file, and its simplified outline as GeoJSON text, so a reader needs neither
-- the spatial extension nor the network to draw it. source_url and licence_url are the
-- first web address in geoBoundaries' record, which a few records prefix with a word or
-- follow with a second address, and NULL where it holds none. See load.sql for the
-- other columns' rules.
CREATE OR REPLACE MACRO gb_level(lvl) AS TABLE
SELECT
  d.shape_id,
  d.iso_a3,
  d.iso_3166_2,
  d.name,
  nullif(trim(b.boundaryCanonical), '') AS division_type,
  d.boundary_id,
  CAST(b.boundaryYearRepresented AS SMALLINT) AS boundary_year,
  b.boundarySource AS source,
  nullif(regexp_extract(b.boundarySourceURL, 'https?://[^\s;,]+'), '') AS source_url,
  b.licence,
  b.boundaryLicense AS licence_title,
  nullif(regexp_extract(b.licenseSource, 'https?://[^\s;,]+'), '') AS licence_url,
  d.geom::JSON AS geom
FROM gb_divisions d
JOIN gb_boundaries b ON b.boundaryID = d.boundary_id AND b.level = d.level
WHERE d.level = lvl;

CREATE OR REPLACE TABLE adm2_simplified_out AS SELECT * FROM gb_level('ADM2');
CREATE OR REPLACE TABLE adm3_simplified_out AS SELECT * FROM gb_level('ADM3');
