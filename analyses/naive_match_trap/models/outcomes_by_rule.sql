CREATE OR REPLACE TABLE outcomes_by_rule AS
SELECT rule, crosswalk_links_it, outcome, count(*) AS companies
FROM company_outcomes
GROUP BY ALL
ORDER BY ALL;
