-- Load the fetched MedMCQA Parquet into a table so `embed_questions` (`embed-text`)
-- can read it. `embed-text` reads and writes DuckDB tables, so the fetched Parquet is
-- loaded once here before embedding.
CREATE OR REPLACE TABLE corpus AS
SELECT *
FROM read_parquet('build/medmcqa.src.parquet');
