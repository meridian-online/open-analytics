-- Rows in each table the publish step's Parquet is exported from, one column per
-- published table, so contracts/row_count/within_bound.sql can hold each to the last
-- successful run's count.
SELECT
  (SELECT count(*) FROM adm2_simplified_out) AS geoboundaries_adm2_simplified,
  (SELECT count(*) FROM adm3_simplified_out) AS geoboundaries_adm3_simplified;
