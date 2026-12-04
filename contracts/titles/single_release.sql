-- A title index snapshot must carry one distinct release.
SELECT count(*) AS release_count,
       string_agg(release, ', ' ORDER BY release) AS releases
FROM (SELECT DISTINCT release FROM contract_titles WHERE release IS NOT NULL)
HAVING count(*) > 1;
