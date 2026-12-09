-- Rows in each table the publish step's Parquet is exported from, one column per
-- published table, so contracts/row_count/within_bound.sql can hold each to the last
-- successful run's count.
SELECT
  (SELECT count(*) FROM schedule_b_2021_to_2022_out) AS census_schedule_b_2021_to_2022;
