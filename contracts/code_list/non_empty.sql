-- A hosted code list must hold at least one row.
SELECT count(*) AS row_count
FROM contract_code_list
HAVING count(*) = 0;
