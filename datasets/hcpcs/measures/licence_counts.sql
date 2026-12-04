-- Record total codes and CPT-redacted row count for each run.
SELECT
  count(*) AS codes,
  count(*) FILTER (WHERE text_source = 'cms_cpt_redacted') AS redacted
FROM read_parquet('build/stage/hcpcs.parquet');
