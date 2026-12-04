-- Only rows at the top level (pos = 0) may have a NULL parent_code.
SELECT c.code, c.level
FROM contract_code_list c
WHERE c.parent_code IS NULL
  AND c.level IS DISTINCT FROM (SELECT name FROM contract_code_list_levels WHERE pos = 0)
ORDER BY c.code;
