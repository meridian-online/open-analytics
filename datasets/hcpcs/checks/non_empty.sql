-- The exported HCPCS file must hold at least one row.
SELECT count(*) AS row_count
FROM read_parquet('build/stage/hcpcs.parquet')
HAVING count(*) = 0;
