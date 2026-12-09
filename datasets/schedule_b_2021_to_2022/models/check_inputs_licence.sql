-- Set up what ../../contracts/licence/*.sql reads for schedule_b_2021_to_2022.
CREATE OR REPLACE VIEW contract_licence_descriptors AS
SELECT 'build/datapackage.json' AS package, content AS raw
FROM read_text('build/datapackage.json');

CREATE OR REPLACE VIEW contract_licence_notices AS
SELECT content AS raw
FROM read_text('../../datasets/licence-notices.json');
