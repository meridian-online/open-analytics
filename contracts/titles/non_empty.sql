-- A job-title index must hold at least one row.
SELECT count(*) AS row_count
FROM contract_titles
HAVING count(*) = 0;
