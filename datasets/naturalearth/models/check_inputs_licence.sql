-- Set up what ../../contracts/licence/*.sql reads for naturalearth.
CREATE OR REPLACE VIEW contract_licence_descriptors AS
SELECT 'build/countries_110m.datapackage.json' AS package, content AS raw
FROM read_text('build/countries_110m.datapackage.json')
UNION ALL
SELECT 'build/countries_50m.datapackage.json' AS package, content AS raw
FROM read_text('build/countries_50m.datapackage.json')
UNION ALL
SELECT 'build/countries_10m.datapackage.json' AS package, content AS raw
FROM read_text('build/countries_10m.datapackage.json')
UNION ALL
SELECT 'build/land_50m.datapackage.json' AS package, content AS raw
FROM read_text('build/land_50m.datapackage.json')
UNION ALL
SELECT 'build/states_provinces_10m.datapackage.json' AS package, content AS raw
FROM read_text('build/states_provinces_10m.datapackage.json')
UNION ALL
SELECT 'build/country_names.datapackage.json' AS package, content AS raw
FROM read_text('build/country_names.datapackage.json');

CREATE OR REPLACE VIEW contract_licence_notices AS
SELECT content AS raw
FROM read_text('../../datasets/licence-notices.json');
