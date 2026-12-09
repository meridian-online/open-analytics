-- A published table's row count may move at most 10% from the last successful run's.
-- The calling Protocol's `measure_published_rows` measure step records one column per
-- table it publishes, each the row count of the Parquet its `publish` step reads, so
-- this run's count is `measures` and the last good run's is the newest in
-- `measure_history`. A first run, or a table whose last count was 0, has nothing to
-- compare and passes.
WITH previous AS (
  SELECT name, last(value ORDER BY run_at, run_id) AS previous_rows
  FROM measure_history
  WHERE starts_with(name, 'measure_published_rows.')
  GROUP BY name
)
SELECT
  m.name,
  p.previous_rows,
  m.value AS rows,
  round((m.value - p.previous_rows) / p.previous_rows, 4) AS change
FROM measures m
JOIN previous p USING (name)
WHERE starts_with(m.name, 'measure_published_rows.')
  AND p.previous_rows > 0
  AND abs(m.value - p.previous_rows) > 0.10 * p.previous_rows;
