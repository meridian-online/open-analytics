-- Every code must appear at most once.
SELECT code, count(*) AS occurrences
FROM contract_code_list
WHERE code IS NOT NULL
GROUP BY code
HAVING count(*) > 1
ORDER BY code;
