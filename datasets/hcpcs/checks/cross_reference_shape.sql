-- Every cross-reference must be an HCPCS Level II code outside the D series (no CPT or CDT).
SELECT code, cross_reference_codes
FROM read_parquet('build/stage/hcpcs.parquet')
WHERE len(list_filter(
        coalesce(cross_reference_codes, []),
        lambda x: NOT regexp_full_match(x, '[A-CE-Z][0-9]{4}')
      )) > 0
ORDER BY code;
