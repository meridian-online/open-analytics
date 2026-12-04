-- Every non-NULL parent_code must name a code in the same code list.
SELECT c.code, c.parent_code
FROM contract_code_list c
WHERE c.parent_code IS NOT NULL
  AND NOT EXISTS (SELECT 1 FROM contract_code_list p WHERE p.code = c.parent_code)
ORDER BY c.code;
