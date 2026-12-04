-- Every to_code must sit at the level the crosswalk pairs to.
SELECT DISTINCT x.to_code, c.level
FROM contract_crosswalk x
JOIN contract_code_list c ON c.code = x.to_code
WHERE c.level IS DISTINCT FROM (SELECT level FROM contract_crosswalk_shape)
ORDER BY x.to_code;
