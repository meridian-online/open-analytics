-- No description, short description or corpus may contain a CPT-shaped code word.
SELECT code, description, short_description
FROM read_parquet('build/stage/hcpcs.parquet')
WHERE regexp_matches(
        concat_ws(' ', description, description_full, short_description, corpus),
        '(?i)\b([0-9]{5}|[0-9]{4}[ft])\b'
      )
ORDER BY code;
