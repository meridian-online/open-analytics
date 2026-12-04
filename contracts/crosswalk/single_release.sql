-- A crosswalk snapshot must carry one distinct release.
SELECT count(*) AS release_count,
       string_agg(release, ', ' ORDER BY release) AS releases
FROM (SELECT DISTINCT release FROM contract_crosswalk WHERE release IS NOT NULL)
HAVING count(*) > 1;
