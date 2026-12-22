CREATE OR REPLACE TABLE sources AS
SELECT * FROM read_parquet('build/sources.parquet') ORDER BY source;
