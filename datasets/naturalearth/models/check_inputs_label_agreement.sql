-- Set up what ../../contracts/label_agreement/*.sql reads for naturalearth.
-- Overlays this build's per-table descriptors onto the open lake bundle, mapped from lake
-- table names through datasets/registry.json: a single-table Protocol's table is the
-- package named by the Protocol's slug, and each table of a multi-table Protocol is a
-- package named by its table, as each of this build's tables is here.
CREATE OR REPLACE TABLE contract_label_involving AS
SELECT 'countries_110m' AS package
UNION ALL
SELECT 'countries_50m' AS package
UNION ALL
SELECT 'countries_10m' AS package
UNION ALL
SELECT 'land_50m' AS package
UNION ALL
SELECT 'states_provinces_10m' AS package
UNION ALL
SELECT 'country_names' AS package;

CREATE OR REPLACE VIEW contract_label_packages AS
WITH reg AS (
  SELECT
    json_extract_string(d, '$.schema') || '.' || json_extract_string(d, '$.name') AS table_name,
    CASE
      WHEN count(*) OVER (PARTITION BY json_extract_string(d, '$.protocol')) = 1
        THEN regexp_extract(json_extract_string(d, '$.protocol'), '^datasets/([^/]+)/arcform\.yaml$', 1)
      ELSE json_extract_string(d, '$.name')
    END AS package
  FROM (
    SELECT unnest(from_json(json_extract(content::JSON, '$.datasets'), '["JSON"]')) AS d
    FROM read_text('../../datasets/registry.json')
  )
  WHERE json_extract_string(d, '$.protocol') IS NOT NULL
),
bundle AS (
  SELECT
    CASE
      WHEN NOT json_valid(content) OR json_type(content::JSON) <> 'OBJECT'
        THEN error('build/lake_descriptors.json is not a JSON object')
      ELSE content::JSON
    END AS doc
  FROM read_text('build/lake_descriptors.json')
),
from_lake AS (
  SELECT
    r.package,
    json_extract(b.doc, '$."' || replace(replace(r.table_name, '\', '\\'), '"', '\"') || '"')::VARCHAR AS raw
  FROM reg r, bundle b
  WHERE r.package NOT IN ('countries_110m', 'countries_50m', 'countries_10m', 'land_50m', 'states_provinces_10m', 'country_names')
    AND list_contains(json_keys(b.doc), r.table_name)
)
SELECT 'countries_110m' AS package, content AS raw
FROM read_text('build/countries_110m.datapackage.json')
UNION ALL
SELECT 'countries_50m' AS package, content AS raw
FROM read_text('build/countries_50m.datapackage.json')
UNION ALL
SELECT 'countries_10m' AS package, content AS raw
FROM read_text('build/countries_10m.datapackage.json')
UNION ALL
SELECT 'land_50m' AS package, content AS raw
FROM read_text('build/land_50m.datapackage.json')
UNION ALL
SELECT 'states_provinces_10m' AS package, content AS raw
FROM read_text('build/states_provinces_10m.datapackage.json')
UNION ALL
SELECT 'country_names' AS package, content AS raw
FROM read_text('build/country_names.datapackage.json')
UNION ALL
SELECT package, raw FROM from_lake;

CREATE OR REPLACE VIEW contract_label_agreement AS
SELECT content AS raw
FROM read_text('../../datasets/label-agreement.json');
