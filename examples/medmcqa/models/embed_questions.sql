-- generated: embed-text on corpus
-- operation: {"arguments":{"column":"question"},"on":"corpus","operation":"embed-text"}
LOAD subtoken;
BEGIN TRANSACTION;
CREATE OR REPLACE TABLE "embed_questions" AS
SELECT *, subtoken_embed(CAST(question AS VARCHAR)) AS __arc_vector
FROM corpus;
SELECT CASE WHEN count(*) > 0 THEN error('embed-text: the table made has a second column called ' || min(own.column_name) || ', a name this step uses for itself; rename that column of the table read, or the value it is named from, first') END
FROM duckdb_columns() AS own
JOIN duckdb_columns() AS added
  ON added.table_oid = own.table_oid
  AND added.database_oid = own.database_oid
  AND added.column_index > own.column_index
  AND regexp_replace(lower(added.column_name), '_[0-9]+$', '') = lower(own.column_name)
WHERE own.database_name = current_database()
  AND own.schema_name = current_schema()
  AND lower(own.table_name) = lower('embed_questions')
  AND lower(own.column_name) IN ('__arc_vector');
ALTER TABLE "embed_questions" RENAME COLUMN __arc_vector TO embedding;
COMMIT;
