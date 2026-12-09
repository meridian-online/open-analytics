-- Rows in each table the publish step's Parquet is exported from, one column per
-- published table, so contracts/row_count/within_bound.sql can hold each to the last
-- successful run's count.
SELECT
  (SELECT count(*) FROM soc_2018_out) AS bls_soc_2018,
  (SELECT count(*) FROM soc_2018_titles_out) AS bls_soc_2018_titles,
  (SELECT count(*) FROM soc_2010_to_2018_out) AS bls_soc_2010_to_2018;
