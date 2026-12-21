-- Brightfield draws bars of one category over each other and does not stack them, so each
-- bar runs from zero to `running_total` and the longest is drawn first: what shows of each
-- is its own `companies`. The row order is the drawing order.
CREATE OR REPLACE TABLE linked_outcomes AS
WITH counted AS (
  SELECT rule, outcome, companies FROM outcomes_by_rule WHERE crosswalk_links_it
)
SELECT rule, outcome, companies,
       CAST(sum(companies) OVER (PARTITION BY rule ORDER BY list_position(
         ['One match, same LEI as the crosswalk', 'One match, a different LEI', 'Several matches', 'No match'], outcome)) AS BIGINT) AS running_total
FROM counted
ORDER BY rule, running_total DESC;
