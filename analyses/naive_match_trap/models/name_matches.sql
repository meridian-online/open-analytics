-- A name left empty once its punctuation goes would match every other empty one, so an
-- empty key matches nothing.
CREATE OR REPLACE TABLE name_matches AS
WITH keys AS (
  SELECT side, id, 1 AS rule_number, key_exact AS key FROM name_keys
  UNION ALL SELECT side, id, 2, key_case FROM name_keys
  UNION ALL SELECT side, id, 3, key_plain FROM name_keys
  UNION ALL SELECT side, id, 4, key_suffix FROM name_keys
)
SELECT c.rule_number, CAST(c.id AS BIGINT) AS cik, l.id AS lei
FROM keys c
JOIN keys l ON l.side = 'lei' AND l.rule_number = c.rule_number AND l.key = c.key
WHERE c.side = 'company' AND c.key <> ''
ORDER BY ALL;
