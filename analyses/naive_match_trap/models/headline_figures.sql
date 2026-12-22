-- One row per figure in report.md, named rule1 to rule4 where it belongs to a rule.
CREATE OR REPLACE TABLE headline_figures AS
WITH o AS (SELECT * FROM company_outcomes),
by_rule AS (
  SELECT 'rule' || rule_number || '_' || u.name AS figure, u.value
  FROM (
    SELECT rule_number,
           count(*) FILTER (lei_records > 0) AS any_match,
           count(*) FILTER (lei_records > 1) AS several,
           count(*) FILTER (crosswalk_links_it AND outcome = 'One match, same LEI as the crosswalk') AS linked_same,
           count(*) FILTER (crosswalk_links_it AND outcome = 'One match, a different LEI') AS linked_different,
           count(*) FILTER (crosswalk_links_it AND outcome = 'Several matches') AS linked_several,
           count(*) FILTER (crosswalk_links_it AND outcome = 'No match') AS linked_none,
           count(*) FILTER (registered_outcome = 'One match, right') AS registered_right,
           count(*) FILTER (registered_outcome = 'One match, wrong') AS registered_wrong,
           count(*) FILTER (registered_outcome = 'Several matches') AS registered_several,
           count(*) FILTER (registered_outcome = 'No match') AS registered_none
    FROM o GROUP BY rule_number
  ) t,
  LATERAL (VALUES ('any_match', any_match), ('several', several),
                  ('linked_same', linked_same), ('linked_different', linked_different),
                  ('linked_several', linked_several), ('linked_none', linked_none),
                  ('registered_right', registered_right), ('registered_wrong', registered_wrong),
                  ('registered_several', registered_several), ('registered_none', registered_none)) u(name, value)
),
-- Does keeping only issued and lapsed LEI records clear the ambiguity?
current_records AS (
  SELECT m.cik FROM name_matches m
  JOIN name_keys l ON l.side = 'lei' AND l.id = m.lei
  WHERE m.rule_number = 4 AND l.registration_status IN ('ISSUED', 'LAPSED')
  GROUP BY m.cik HAVING count(*) > 1
)
SELECT figure, CAST(value AS BIGINT) AS value FROM (
  SELECT * FROM by_rule
  -- What the last rule adds to the third, the two numbers in the main chart's title.
  UNION ALL SELECT 'rule4_added_same', sum(CASE WHEN figure = 'rule4_linked_same' THEN value ELSE -value END) FROM by_rule WHERE figure IN ('rule3_linked_same', 'rule4_linked_same')
  UNION ALL SELECT 'rule4_added_several', sum(CASE WHEN figure = 'rule4_linked_several' THEN value ELSE -value END) FROM by_rule WHERE figure IN ('rule3_linked_several', 'rule4_linked_several')
  UNION ALL SELECT 'companies', count(DISTINCT cik) FROM o
  UNION ALL SELECT 'linked', count(DISTINCT cik) FROM o WHERE crosswalk_links_it
  UNION ALL SELECT 'registered', count(DISTINCT cik) FROM o WHERE registered
  UNION ALL SELECT 'lei_records', records FROM sources WHERE source = 'gleif.lei'
  UNION ALL SELECT 'not_linked', count(DISTINCT cik) FROM o WHERE NOT crosswalk_links_it
  UNION ALL SELECT 'linked_by_name_only', count(DISTINCT cik) FROM o WHERE crosswalk_links_it AND NOT registered
  UNION ALL SELECT 'rule4_registered_one_match', count(*) FROM o WHERE rule_number = 4 AND registered AND lei_records = 1
  UNION ALL SELECT 'registered_funds', count(*) FROM crosswalk_links WHERE registered_fund
  UNION ALL SELECT 'rule4_several_current_records', count(*) FROM current_records
  UNION ALL SELECT 'rule4_orion_records', max(lei_records) FROM o WHERE rule_number = 4 AND company_name = 'Orion S.A.'
  UNION ALL SELECT 'rule4_abb_records', max(lei_records) FROM o WHERE rule_number = 4 AND company_name = 'ABB LTD'
  UNION ALL SELECT 'rule4_abbvie_records', max(lei_records) FROM o WHERE rule_number = 4 AND company_name = 'AbbVie Inc.'
)
ORDER BY figure;
