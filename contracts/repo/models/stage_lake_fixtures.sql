COPY (
  SELECT
    regexp_replace(filename, '^(\.\./)+', '') AS rel_path,
    sha256(content) AS digest
  FROM read_blob('../../datasets/*/testdata/lake_descriptors.json')
  ORDER BY rel_path
) TO 'build/lake_fixtures.csv' (HEADER, DELIMITER ',');
