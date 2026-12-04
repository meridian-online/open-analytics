-- Every non-NULL code must exist in the code list built in the same Run.
SELECT DISTINCT t.code
FROM contract_titles t
WHERE t.code IS NOT NULL
  AND NOT EXISTS (SELECT 1 FROM contract_code_list c WHERE c.code = t.code)
ORDER BY t.code;
