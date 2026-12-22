CREATE OR REPLACE TABLE listed_companies AS
SELECT cik, min(company_name) AS company_name, count(*) AS securities
FROM read_parquet('build/listed.parquet')
GROUP BY cik
ORDER BY cik;
