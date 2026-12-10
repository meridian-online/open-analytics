-- Set up what ../../contracts/licence/*.sql reads for geoboundaries, and the licences
-- each table's descriptor names, which check_row_licences.sql holds to its rows.
CREATE OR REPLACE VIEW contract_licence_descriptors AS
SELECT 'build/adm2_simplified.datapackage.json' AS package, content AS raw
FROM read_text('build/adm2_simplified.datapackage.json')
UNION ALL
SELECT 'build/adm3_simplified.datapackage.json' AS package, content AS raw
FROM read_text('build/adm3_simplified.datapackage.json');

CREATE OR REPLACE VIEW contract_licence_notices AS
SELECT content AS raw
FROM read_text('../../datasets/licence-notices.json');

CREATE OR REPLACE TABLE gb_descriptor_licences AS
SELECT
  regexp_extract(package, '^build/(.+)\.datapackage\.json$', 1) AS table_name,
  json_extract_string(e, '$.name') AS licence
FROM contract_licence_descriptors,
     unnest(from_json(json_extract(raw::JSON, '$.licenses'), '["JSON"]')) AS t(e);
