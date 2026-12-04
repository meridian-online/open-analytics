-- Every non-NULL to_code must exist in the code list built in the same Run.
SELECT DISTINCT x.to_code
FROM contract_crosswalk x
WHERE x.to_code IS NOT NULL
  AND NOT EXISTS (SELECT 1 FROM contract_code_list c WHERE c.code = x.to_code)
ORDER BY x.to_code;
