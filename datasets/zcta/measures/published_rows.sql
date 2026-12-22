-- Rows in each table the publish step's Parquet is exported from, one column per
-- published table, so contracts/row_count/within_bound.sql can hold each to the last
-- successful run's count.
SELECT
  (SELECT count(*) FROM zcta_2020_out) AS census_zcta_2020,
  (SELECT count(*) FROM acs_zcta_out) AS census_acs_zcta;
