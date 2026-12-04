-- Every row's depth must equal its level's 0-based position in contract_code_list_levels.
SELECT c.code, c.level, c.depth, l.pos AS expected_depth
FROM contract_code_list c
JOIN contract_code_list_levels l ON l.name = c.level
WHERE c.depth IS DISTINCT FROM l.pos
ORDER BY c.code;
