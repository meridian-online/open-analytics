-- Set up what ../../contracts/licence/*.sql reads for poa_2021.
CREATE OR REPLACE VIEW contract_licence_descriptors AS
SELECT 'build/poa_2021.datapackage.json' AS package, content AS raw
FROM read_text('build/poa_2021.datapackage.json')
UNION ALL
SELECT 'build/seifa_poa_2021.datapackage.json' AS package, content AS raw
FROM read_text('build/seifa_poa_2021.datapackage.json');

CREATE OR REPLACE VIEW contract_licence_notices AS
SELECT content AS raw
FROM read_text('../../datasets/licence-notices.json');
