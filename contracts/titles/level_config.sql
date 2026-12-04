-- contract_title_level must hold exactly one row with a non-NULL level.
SELECT count(*) AS row_count, count(level) AS non_null_count
FROM contract_title_level
HAVING count(*) <> 1 OR count(level) <> 1;
