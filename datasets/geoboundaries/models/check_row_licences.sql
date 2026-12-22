-- Each table's descriptor carries a licences[] entry, with the notice its licence asks
-- for, for every licence its rows are under, and names no licence no row is under. CC BY
-- 4.0 is always named, for geoBoundaries' own work, which it releases under CC BY 4.0.
WITH rows_in AS (
  SELECT DISTINCT 'adm2_simplified' AS table_name, licence FROM read_parquet('build/adm2_simplified.parquet')
  UNION
  SELECT DISTINCT 'adm3_simplified', licence FROM read_parquet('build/adm3_simplified.parquet')
  UNION
  SELECT 'adm2_simplified', 'CC-BY-4.0'
  UNION
  SELECT 'adm3_simplified', 'CC-BY-4.0'
)
SELECT r.table_name, r.licence, 'rows are under this licence, but the descriptor names no licences[] entry for it' AS detail
FROM rows_in r
WHERE NOT EXISTS (SELECT 1 FROM gb_descriptor_licences d WHERE d.table_name = r.table_name AND d.licence = r.licence)
UNION ALL
SELECT d.table_name, d.licence, 'the descriptor names this licence, but no row is under it'
FROM gb_descriptor_licences d
WHERE NOT EXISTS (SELECT 1 FROM rows_in r WHERE r.table_name = d.table_name AND r.licence = d.licence);
