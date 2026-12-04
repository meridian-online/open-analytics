-- No ADA dental (CDT) D-series code may appear in the exported file.
SELECT code
FROM read_parquet('build/stage/hcpcs.parquet')
WHERE code LIKE 'D%'
ORDER BY code;
