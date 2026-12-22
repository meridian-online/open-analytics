CREATE OR REPLACE TABLE mismatches AS
SELECT o.company_name,
       n.legal_name AS name_match, n.country AS name_match_country, n.lei AS name_match_lei,
       c.legal_name AS crosswalk_name, c.country AS crosswalk_country, x.leis[1] AS crosswalk_lei,
       o.registered AS crosswalk_link_is_registered
FROM company_outcomes o
JOIN name_matches m ON m.rule_number = o.rule_number AND m.cik = o.cik
JOIN crosswalk_links x ON x.cik = o.cik
JOIN read_parquet('build/lei.parquet') n ON n.lei = m.lei
LEFT JOIN read_parquet('build/lei.parquet') c ON c.lei = x.leis[1]
WHERE o.rule_number = 4 AND o.outcome = 'One match, a different LEI'
ORDER BY o.company_name;
