-- Rows in each table the publish step's Parquet is exported from, one column per
-- published table, so contracts/row_count/within_bound.sql can hold each to the last
-- successful run's count.
SELECT
  (SELECT count(*) FROM postcodes_gb_out) AS ons_postcodes_gb;
