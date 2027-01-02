COPY (
  SELECT
    regexp_replace(filename, '^(\.\./)+', '') AS rel_path,
    content
  FROM read_text([
    '../../datasets/*/arcform.yaml',
    '../../examples/*/arcform.yaml',
    '../../analyses/*/arcform.yaml'
  ])
  ORDER BY rel_path
) TO 'build/protocol_manifests.csv' (HEADER, DELIMITER ',');
