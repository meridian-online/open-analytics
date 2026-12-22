-- Set up what ../../contracts/licence/*.sql reads for zcta_2020.
CREATE OR REPLACE VIEW contract_licence_descriptors AS
SELECT 'build/zcta_2020.datapackage.json' AS package, content AS raw
FROM read_text('build/zcta_2020.datapackage.json')
UNION ALL
SELECT 'build/acs_zcta.datapackage.json' AS package, content AS raw
FROM read_text('build/acs_zcta.datapackage.json');

CREATE OR REPLACE VIEW contract_licence_notices AS
SELECT content AS raw
FROM read_text('../../datasets/licence-notices.json');
