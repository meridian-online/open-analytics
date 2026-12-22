-- Set up what ../../contracts/licence/*.sql reads for zcta_2020_outlines.
CREATE OR REPLACE VIEW contract_licence_descriptors AS
SELECT 'build/datapackage.json' AS package, content AS raw
FROM read_text('build/datapackage.json');

CREATE OR REPLACE VIEW contract_licence_notices AS
SELECT content AS raw
FROM read_text('../../datasets/licence-notices.json');
