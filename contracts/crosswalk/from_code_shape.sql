-- Every non-NULL from_code must match the earlier edition's code pattern.
SELECT DISTINCT from_code
FROM contract_crosswalk
WHERE from_code IS NOT NULL
  AND NOT regexp_full_match(from_code, (SELECT from_pattern FROM contract_crosswalk_shape))
ORDER BY from_code;
