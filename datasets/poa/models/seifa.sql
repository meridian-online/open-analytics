-- abs/seifa_poa_2021: one row per Postal Area, with ABS's four SEIFA 2021 indexes side
-- by side, from the rows load.sql staged out of Tables 2 to 6.
--
-- An area in Table 6 has no score in the indexes Table 6 marks Y. Fourteen Postal Areas
-- have none in any index and three have one in IEO only (measured 2026-12-22); each is
-- a row here with its population and NULL in what ABS did not score. ABS's special
-- purpose codes in Table 6 (9494, 9797) are not Postal Areas and are left out, as
-- poa.sql leaves them out.
--
-- The tables repeat each area's population, state and two flags, so they are checked
-- to agree before one copy is kept, and Table 6 is checked against the index tables: an
-- area it marks as unscored must be absent from that index's table, and an area absent
-- from an index's table must be marked. An area with no score in any index has no row
-- in Tables 2 to 5, so ABS gives it no state and no flags, and they are NULL.
SELECT error('SEIFA tables disagree about Postal Area ' || poa_code || ': '
             || CASE WHEN count(DISTINCT usual_resident_population) > 1 THEN 'usual resident population'
                     WHEN count(DISTINCT state) > 1 THEN 'state'
                     WHEN count(DISTINCT caution) > 1 THEN 'the caution flag'
                     ELSE 'the crosses-boundaries flag' END
             || ' differs between ' || string_agg('Table ' || table_no, ', ' ORDER BY table_no))
FROM abs_seifa_index
GROUP BY poa_code
HAVING count(DISTINCT usual_resident_population) > 1 OR count(DISTINCT state) > 1
    OR count(DISTINCT caution) > 1 OR count(DISTINCT crosses_state_border) > 1
ORDER BY poa_code
LIMIT 1;

CREATE OR REPLACE TEMP TABLE seifa_scored AS
WITH areas AS (
  SELECT poa_code FROM abs_seifa_index
  UNION
  SELECT poa_code FROM abs_seifa_excluded
),
indexes AS (
  SELECT * FROM (VALUES ('irsd', 2), ('irsad', 3), ('ier', 4), ('ieo', 5)) v(index_name, table_no)
)
SELECT
  a.poa_code,
  i.index_name,
  i.table_no,
  s.poa_code IS NOT NULL AS scored,
  CASE i.index_name WHEN 'irsd' THEN x.irsd_excluded WHEN 'irsad' THEN x.irsad_excluded
                    WHEN 'ier' THEN x.ier_excluded ELSE x.ieo_excluded END AS excluded
FROM areas a
CROSS JOIN indexes i
LEFT JOIN abs_seifa_index s ON s.poa_code = a.poa_code AND s.index_name = i.index_name
LEFT JOIN abs_seifa_excluded x ON x.poa_code = a.poa_code;

SELECT error('SEIFA Table 6 says area ' || poa_code || ' has no ' || upper(index_name)
             || ' score, but Table ' || table_no || ' gives it one')
FROM seifa_scored
WHERE scored AND excluded IS TRUE
ORDER BY poa_code, table_no
LIMIT 1;

SELECT error('Postal Area ' || poa_code || ' has no ' || upper(index_name) || ' score in SEIFA Table ' || table_no
             || ', and Table 6 does not list it as left out of that index')
FROM seifa_scored
WHERE NOT scored AND excluded IS NOT TRUE
ORDER BY poa_code, table_no
LIMIT 1;

SELECT error('SEIFA Table 6 and Table ' || s.table_no || ' give Postal Area ' || s.poa_code
             || ' different usual resident populations: ' || x.usual_resident_population || ' and ' || s.usual_resident_population)
FROM abs_seifa_index s
JOIN abs_seifa_excluded x USING (poa_code)
WHERE s.usual_resident_population <> x.usual_resident_population
ORDER BY s.poa_code, s.table_no
LIMIT 1;

CREATE OR REPLACE TABLE seifa_poa_2021_out AS
WITH shared AS (
  SELECT poa_code,
         any_value(usual_resident_population) AS usual_resident_population,
         any_value(state) AS state,
         any_value(crosses_state_border) AS crosses_state_border,
         any_value(caution) AS caution
  FROM abs_seifa_index
  GROUP BY poa_code
),
areas AS (
  SELECT poa_code, usual_resident_population, state, crosses_state_border, caution FROM shared
  UNION ALL
  SELECT poa_code, usual_resident_population, NULL, NULL, NULL
  FROM abs_seifa_excluded
  WHERE poa_code NOT IN ('9494', '9797', 'ZZZZ')
    AND poa_code NOT IN (SELECT poa_code FROM shared)
)
SELECT
  a.poa_code,
  a.usual_resident_population,
  a.state,
  a.crosses_state_border,
  a.caution,
  irsd.score AS irsd_score,
  irsd.rank AS irsd_rank,
  irsd.decile AS irsd_decile,
  irsd.percentile AS irsd_percentile,
  irsd.state_rank AS irsd_state_rank,
  irsd.state_decile AS irsd_state_decile,
  irsd.state_percentile AS irsd_state_percentile,
  irsd.min_sa1_score AS irsd_min_sa1_score,
  irsd.max_sa1_score AS irsd_max_sa1_score,
  irsd.population_share_unscored AS irsd_population_share_unscored,
  irsad.score AS irsad_score,
  irsad.rank AS irsad_rank,
  irsad.decile AS irsad_decile,
  irsad.percentile AS irsad_percentile,
  irsad.state_rank AS irsad_state_rank,
  irsad.state_decile AS irsad_state_decile,
  irsad.state_percentile AS irsad_state_percentile,
  irsad.min_sa1_score AS irsad_min_sa1_score,
  irsad.max_sa1_score AS irsad_max_sa1_score,
  irsad.population_share_unscored AS irsad_population_share_unscored,
  ier.score AS ier_score,
  ier.rank AS ier_rank,
  ier.decile AS ier_decile,
  ier.percentile AS ier_percentile,
  ier.state_rank AS ier_state_rank,
  ier.state_decile AS ier_state_decile,
  ier.state_percentile AS ier_state_percentile,
  ier.min_sa1_score AS ier_min_sa1_score,
  ier.max_sa1_score AS ier_max_sa1_score,
  ier.population_share_unscored AS ier_population_share_unscored,
  ieo.score AS ieo_score,
  ieo.rank AS ieo_rank,
  ieo.decile AS ieo_decile,
  ieo.percentile AS ieo_percentile,
  ieo.state_rank AS ieo_state_rank,
  ieo.state_decile AS ieo_state_decile,
  ieo.state_percentile AS ieo_state_percentile,
  ieo.min_sa1_score AS ieo_min_sa1_score,
  ieo.max_sa1_score AS ieo_max_sa1_score,
  ieo.population_share_unscored AS ieo_population_share_unscored,
  'SEIFA 2021' AS release
FROM areas a
LEFT JOIN abs_seifa_index irsd ON irsd.poa_code = a.poa_code AND irsd.index_name = 'irsd'
LEFT JOIN abs_seifa_index irsad ON irsad.poa_code = a.poa_code AND irsad.index_name = 'irsad'
LEFT JOIN abs_seifa_index ier ON ier.poa_code = a.poa_code AND ier.index_name = 'ier'
LEFT JOIN abs_seifa_index ieo ON ieo.poa_code = a.poa_code AND ieo.index_name = 'ieo';
