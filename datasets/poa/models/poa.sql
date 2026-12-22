-- abs/poa_2021: one row per Postal Area, from the Mesh Blocks load.sql staged. ABS's
-- three special purpose codes (9494, 9797, ZZZZ) are not places and are left out.
--
-- An area's size is its Mesh Blocks' areas summed, rounded to the four decimal places
-- ABS prints them to, which gives the figure ABS's own boundary file carries for every
-- Postal Area (measured 2026-12-22). `state` is the state or territory holding most of
-- the area's Mesh Blocks, and `states` lists every one it lies in, most Mesh Blocks
-- first, so `state` is always its first entry. A tie goes to the larger area, then to
-- the lower state digit. ABS draws Mesh Blocks around dwellings, so counting them puts
-- each of the 15 cross-border areas in the state its postcode belongs to, where land
-- area puts four of them (2611, 2618, 4377, 4383) in a neighbour that holds fewer of
-- their Mesh Blocks over more land. The identifier follows ABS's linked-data pattern for a Postal Area, which
-- its boundary file prints and its allocation file does not.
CREATE OR REPLACE TABLE poa_2021_out AS
WITH by_state AS (
  SELECT poa_code, state_digit, state, round(sum(area_sq_km), 4) AS area_sq_km, count(*) AS mesh_blocks
  FROM abs_mesh_blocks
  WHERE NOT special
  GROUP BY poa_code, state_digit, state
),
areas AS (
  SELECT
    poa_code,
    round(sum(area_sq_km), 4) AS area_sq_km,
    sum(mesh_blocks)::INTEGER AS mesh_blocks,
    first(state ORDER BY mesh_blocks DESC, area_sq_km DESC, state_digit) AS state,
    string_agg(state, ',' ORDER BY mesh_blocks DESC, area_sq_km DESC, state_digit) AS states,
    count(*) > 1 AS crosses_state_border
  FROM by_state
  GROUP BY poa_code
)
SELECT
  poa_code,
  CASE WHEN area_sq_km > 0 THEN area_sq_km
       ELSE error('Postal Area ' || poa_code || ' has no area') END AS area_sq_km,
  mesh_blocks,
  state,
  states,
  crosses_state_border,
  'http://linked.data.gov.au/dataset/asgsed3/POA/' || poa_code AS uri,
  'ASGS Edition 3 (2021)' AS release
FROM areas;
