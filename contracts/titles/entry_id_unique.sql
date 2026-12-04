-- Every entry_id must appear at most once.
SELECT entry_id, count(*) AS occurrences
FROM contract_titles
WHERE entry_id IS NOT NULL
GROUP BY entry_id
HAVING count(*) > 1
ORDER BY entry_id;
