-- Rows in each table the publish step's Parquet is exported from, one column per
-- published table, so contracts/row_count/within_bound.sql can hold each to the last
-- successful run's count.
SELECT
  (SELECT count(*) FROM poa_2021_out) AS abs_poa_2021,
  (SELECT count(*) FROM seifa_poa_2021_out) AS abs_seifa_poa_2021;
