CREATE OR REPLACE TABLE shared_names AS
SELECT company_name, lei_records
FROM company_outcomes
WHERE rule_number = 4 AND lei_records > 1
ORDER BY lei_records DESC, company_name
LIMIT 15;
