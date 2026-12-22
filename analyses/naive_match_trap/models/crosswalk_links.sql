-- The crosswalk asserts its `authoritative` and `confirmed` links. `candidate` and
-- `ambiguous` rows are surfaced for a person to judge, so they are not counted as answers.
-- Only `authoritative` links are independent of names: they come from GLEIF's record of a
-- company's SEC registration or from the SEC's Form N-CEN. A `confirmed` link is itself an
-- exact match on a cleaned name.
CREATE OR REPLACE TABLE crosswalk_links AS
SELECT CAST(cik AS BIGINT) AS cik,
       list(DISTINCT lei ORDER BY lei) AS leis,
       list(DISTINCT lei ORDER BY lei) FILTER (tier = 'authoritative') AS registered_leis,
       coalesce(bool_or(category = 'FUND') FILTER (tier = 'authoritative'), false) AS registered_fund
FROM read_parquet('build/crosswalk.parquet')
WHERE tier IN ('authoritative', 'confirmed')
  AND CAST(cik AS BIGINT) IN (SELECT cik FROM listed_companies)
GROUP BY 1
ORDER BY 1;
