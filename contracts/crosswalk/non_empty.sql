-- An edition crosswalk must hold at least one row.
SELECT count(*) AS row_count
FROM contract_crosswalk
HAVING count(*) = 0;
