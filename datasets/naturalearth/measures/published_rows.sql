-- Rows in each table the publish step's Parquet is exported from, one column per
-- published table, so contracts/row_count/within_bound.sql can hold each to the last
-- successful run's count.
SELECT
  (SELECT count(*) FROM countries_110m_out) AS naturalearth_countries_110m,
  (SELECT count(*) FROM countries_50m_out) AS naturalearth_countries_50m,
  (SELECT count(*) FROM countries_10m_out) AS naturalearth_countries_10m,
  (SELECT count(*) FROM land_50m_out) AS naturalearth_land_50m,
  (SELECT count(*) FROM states_provinces_10m_out) AS naturalearth_states_provinces_10m,
  (SELECT count(*) FROM country_names_out) AS naturalearth_country_names;
