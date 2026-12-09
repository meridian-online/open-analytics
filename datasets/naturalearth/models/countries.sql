-- The countries tables, one per scale (1:110m, 1:50m and 1:10m): one row per Natural
-- Earth country, keyed on iso_a3 (see load.sql for how the key is chosen), with its shape
-- as GeoJSON text, so a reader needs neither the spatial extension nor the network to
-- draw it.
CREATE OR REPLACE MACRO ne_countries_out(t) AS TABLE
SELECT
  iso_a3,
  iso_a2,
  NAME AS name,
  CONTINENT AS continent,
  ST_AsGeoJSON(geom) AS geom
FROM query_table(t);

CREATE OR REPLACE TABLE countries_110m_out AS SELECT * FROM ne_countries_out('ne_countries');

CREATE OR REPLACE TABLE countries_50m_out AS SELECT * FROM ne_countries_out('ne_countries_50m');

CREATE OR REPLACE TABLE countries_10m_out AS SELECT * FROM ne_countries_out('ne_countries_10m');
