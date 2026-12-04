-- Every row must carry a declared level from contract_code_list_levels.
SELECT c.code, c.level
FROM contract_code_list c
WHERE c.level IS NULL
   OR NOT EXISTS (SELECT 1 FROM contract_code_list_levels l WHERE l.name = c.level)
ORDER BY c.code;
