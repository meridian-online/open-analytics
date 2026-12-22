CREATE OR REPLACE TABLE company_outcomes AS
WITH rules(rule_number, rule) AS (
  VALUES (1, '1. Exact text'),
         (2, '2. Ignore case'),
         (3, '3. Ignore punctuation'),
         (4, '4. Ignore legal suffix')
),
matched AS (
  SELECT rule_number, cik, list(lei ORDER BY lei) AS leis FROM name_matches GROUP BY ALL
)
SELECT r.rule_number, r.rule, c.cik, c.company_name,
       coalesce(len(m.leis), 0) AS lei_records,
       x.cik IS NOT NULL AS crosswalk_links_it,
       CASE
         WHEN len(m.leis) > 1 THEN 'Several matches'
         WHEN len(m.leis) = 1 AND x.cik IS NULL THEN 'One match, crosswalk has none'
         WHEN len(m.leis) = 1 AND list_has_any(m.leis, x.leis) THEN 'One match, same LEI as the crosswalk'
         WHEN len(m.leis) = 1 THEN 'One match, a different LEI'
         ELSE 'No match'
       END AS outcome,
       x.registered_leis IS NOT NULL AS registered,
       CASE
         WHEN x.registered_leis IS NULL THEN NULL
         WHEN len(m.leis) > 1 THEN 'Several matches'
         WHEN len(m.leis) = 1 AND list_has_any(m.leis, x.registered_leis) THEN 'One match, right'
         WHEN len(m.leis) = 1 THEN 'One match, wrong'
         ELSE 'No match'
       END AS registered_outcome
FROM rules r
CROSS JOIN listed_companies c
LEFT JOIN matched m ON m.rule_number = r.rule_number AND m.cik = c.cik
LEFT JOIN crosswalk_links x ON x.cik = c.cik
ORDER BY r.rule_number, c.cik;
