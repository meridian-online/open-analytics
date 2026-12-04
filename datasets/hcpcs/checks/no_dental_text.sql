-- No description, short description or corpus may name a D-series dental code.
SELECT code, description, short_description
FROM read_parquet('build/stage/hcpcs.parquet')
WHERE regexp_matches(
        concat_ws(' ', description, description_full, short_description, corpus),
        '(?i)\bd[0-9]{4}\b'
      )
ORDER BY code;
