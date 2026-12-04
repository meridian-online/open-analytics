-- contract_crosswalk_shape must hold exactly one row with non-NULL from_pattern and level.
SELECT count(*) AS row_count, count(from_pattern) AS pattern_count, count(level) AS level_count
FROM contract_crosswalk_shape
HAVING count(*) <> 1 OR count(from_pattern) <> 1 OR count(level) <> 1;
