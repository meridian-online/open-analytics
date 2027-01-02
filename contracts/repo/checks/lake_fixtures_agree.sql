-- Every Protocol's `testdata/lake_descriptors.json` is the same bundle.
WITH summary AS (
  SELECT
    count(*) AS copy_count,
    count(DISTINCT digest) AS digest_count
  FROM repo_lake_fixtures
),
too_few AS (
  SELECT
    '(lake_fixtures)' AS subject,
    'fewer than two Protocols carry a lake_descriptors.json fixture (' || copy_count || ' found)' AS detail
  FROM summary
  WHERE copy_count < 2
),
diverged AS (
  SELECT
    digest AS subject,
    'lake_descriptors.json copies disagree; regenerate every copy together: ' || string_agg(rel_path, ', ' ORDER BY rel_path) AS detail
  FROM repo_lake_fixtures
  WHERE (SELECT digest_count FROM summary) > 1
  GROUP BY digest
)
SELECT subject, detail FROM too_few
UNION ALL
SELECT subject, detail FROM diverged
ORDER BY subject;
