-- Stands in for a Protocol's measures/published_rows.sql: the fixture code list's rows,
-- which contracts/row_count/within_bound.sql holds to measure_history.
SELECT count(*) AS code_list FROM contract_code_list;
