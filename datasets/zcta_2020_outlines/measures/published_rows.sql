-- Rows in the table the publish step's Parquet is exported from, so
-- contracts/row_count/within_bound.sql can hold it to the last successful run's count.
SELECT
  (SELECT count(*) FROM zcta_2020_outlines_out) AS census_zcta_2020_outlines;
