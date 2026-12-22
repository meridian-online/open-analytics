-- Rows in the table the publish step's Parquet is exported from, so
-- contracts/row_count/within_bound.sql can hold it to the last successful run's count.
SELECT
  (SELECT count(*) FROM poa_2021_outlines_out) AS abs_poa_2021_outlines;
