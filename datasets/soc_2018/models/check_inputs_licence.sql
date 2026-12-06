-- Set up what ../../contracts/licence/*.sql reads for soc_2018.
CREATE OR REPLACE VIEW contract_licence_descriptors AS
SELECT 'build/soc_2018.datapackage.json' AS package, content AS raw
FROM read_text('build/soc_2018.datapackage.json')
UNION ALL
SELECT 'build/soc_2018_titles.datapackage.json' AS package, content AS raw
FROM read_text('build/soc_2018_titles.datapackage.json')
UNION ALL
SELECT 'build/soc_2010_to_2018.datapackage.json' AS package, content AS raw
FROM read_text('build/soc_2010_to_2018.datapackage.json');

CREATE OR REPLACE VIEW contract_licence_notices AS
SELECT content AS raw
FROM read_text('../../datasets/licence-notices.json');
