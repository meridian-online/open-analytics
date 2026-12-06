-- Set up what ../../contracts/licence/*.sql reads for soc_2020.
CREATE OR REPLACE VIEW contract_licence_descriptors AS
SELECT 'build/soc_2020.datapackage.json' AS package, content AS raw
FROM read_text('build/soc_2020.datapackage.json')
UNION ALL
SELECT 'build/soc_2020_titles.datapackage.json' AS package, content AS raw
FROM read_text('build/soc_2020_titles.datapackage.json')
UNION ALL
SELECT 'build/soc_2010_to_2020.datapackage.json' AS package, content AS raw
FROM read_text('build/soc_2010_to_2020.datapackage.json');

CREATE OR REPLACE VIEW contract_licence_notices AS
SELECT content AS raw
FROM read_text('../../datasets/licence-notices.json');
