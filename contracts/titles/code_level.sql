-- Every code must sit at the level the issuer codes titles to.
SELECT DISTINCT t.code, c.level
FROM contract_titles t
JOIN contract_code_list c ON c.code = t.code
WHERE c.level IS DISTINCT FROM (SELECT level FROM contract_title_level)
ORDER BY t.code;
