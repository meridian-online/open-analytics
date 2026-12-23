-- SEIFA's flag that a Postal Area crosses a state or territory boundary must agree with
-- what its Mesh Blocks show. An area SEIFA scores in no index carries no flag and is not
-- compared. Returns each area that disagrees.
SELECT p.poa_code, p.states AS states_from_mesh_blocks, s.state AS state_in_seifa,
       s.crosses_state_border AS crosses_in_seifa
FROM read_parquet('build/poa_2021.parquet') p
JOIN read_parquet('build/seifa_poa_2021.parquet') s USING (poa_code)
WHERE s.crosses_state_border IS NOT NULL
  AND s.crosses_state_border <> p.crosses_state_border
ORDER BY p.poa_code;
