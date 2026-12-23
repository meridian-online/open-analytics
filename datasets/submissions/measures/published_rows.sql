-- Rows in the table the published Parquet is exported from, for
-- contracts/row_count/within_bound.sql to hold to the last successful run's.
SELECT (SELECT count(*) FROM submissions_out) AS sec_submissions;
