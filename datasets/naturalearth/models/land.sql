-- The land table at 1:50m: one row per polygon of land Natural Earth draws, keyed on
-- land_id (see load.sql for how it is chosen), with the zoom from which a web map shows
-- it and its shape as GeoJSON text, so a reader needs neither the spatial extension nor
-- the network to draw it.
CREATE OR REPLACE TABLE land_50m_out AS
SELECT
  land_id::INTEGER AS land_id,
  min_zoom,
  ST_AsGeoJSON(geom) AS geom
FROM ne_land_50m;
