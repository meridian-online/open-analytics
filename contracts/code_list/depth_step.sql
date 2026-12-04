-- Every child row's depth must be its parent's depth plus one.
SELECT c.code, c.depth, c.parent_code, p.depth AS parent_depth
FROM contract_code_list c
JOIN contract_code_list p ON p.code = c.parent_code
WHERE c.depth IS DISTINCT FROM p.depth + 1
ORDER BY c.code;
