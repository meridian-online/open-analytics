-- Every (from_code, to_code) pairing must appear at most once.
SELECT from_code, to_code, count(*) AS occurrences
FROM contract_crosswalk
WHERE from_code IS NOT NULL AND to_code IS NOT NULL
GROUP BY from_code, to_code
HAVING count(*) > 1
ORDER BY from_code, to_code;
