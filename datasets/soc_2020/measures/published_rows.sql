-- Rows in each table the publish step's Parquet is exported from, one column per
-- published table, so contracts/row_count/within_bound.sql can hold each to the last
-- successful run's count.
SELECT
  (SELECT count(*) FROM soc_2020_out) AS ons_soc_2020,
  (SELECT count(*) FROM soc_2020_titles_out) AS ons_soc_2020_titles,
  (SELECT count(*) FROM soc_2010_to_2020_out) AS ons_soc_2010_to_2020;
