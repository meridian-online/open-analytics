-- Load staged repository inputs into views that every check reads.
CREATE OR REPLACE VIEW repo_registry AS
SELECT raw::VARCHAR AS raw
FROM read_csv('build/registry.csv', header = true, all_varchar = true, max_line_size = 10485760);

CREATE OR REPLACE VIEW repo_protocol_manifests AS
SELECT rel_path::VARCHAR AS rel_path, content::VARCHAR AS content
FROM read_csv('build/protocol_manifests.csv', header = true, all_varchar = true, max_line_size = 10485760);

CREATE OR REPLACE VIEW repo_protocol_files AS
SELECT
  protocol_manifest::VARCHAR AS protocol_manifest,
  rel_path::VARCHAR AS rel_path,
  content::VARCHAR AS content
FROM read_csv('build/protocol_files.csv', header = true, all_varchar = true, max_line_size = 10485760);

CREATE OR REPLACE VIEW repo_overrides AS
SELECT
  rel_path::VARCHAR AS rel_path,
  protocol_manifest::VARCHAR AS protocol_manifest,
  raw::VARCHAR AS raw
FROM read_csv('build/overrides.csv', header = true, all_varchar = true, max_line_size = 10485760);

CREATE OR REPLACE VIEW contract_licence_descriptors AS
SELECT package::VARCHAR AS package, raw::VARCHAR AS raw
FROM read_csv('build/example_descriptors.csv', header = true, all_varchar = true, max_line_size = 10485760);

CREATE OR REPLACE VIEW repo_lake_fixtures AS
SELECT rel_path::VARCHAR AS rel_path, digest::VARCHAR AS digest
FROM read_csv('build/lake_fixtures.csv', header = true, all_varchar = true);

CREATE OR REPLACE VIEW repo_sql_files AS
SELECT rel_path::VARCHAR AS rel_path, content::VARCHAR AS content
FROM read_csv('build/sql_files.csv', header = true, all_varchar = true, max_line_size = 10485760);
