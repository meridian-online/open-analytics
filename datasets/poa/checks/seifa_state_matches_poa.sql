-- For a Postal Area in one state or territory, the state SEIFA prints must be the one
-- its Mesh Blocks' codes give. This is what proves the reading of a Mesh Block code's
-- first digit as its state, against ABS's own column. Returns each area that disagrees.
SELECT p.poa_code, p.state AS state_from_mesh_blocks, s.state AS state_in_seifa
FROM read_parquet('build/poa_2021.parquet') p
JOIN read_parquet('build/seifa_poa_2021.parquet') s USING (poa_code)
WHERE NOT p.crosses_state_border
  AND s.state IS NOT NULL
  AND s.state IS DISTINCT FROM p.state
ORDER BY p.poa_code;
