-- Every HCPCS Level II code must be one uppercase letter followed by four digits.
SELECT code
FROM read_parquet('build/stage/hcpcs.parquet')
WHERE NOT regexp_full_match(code, '[A-Z][0-9]{4}')
ORDER BY code;
