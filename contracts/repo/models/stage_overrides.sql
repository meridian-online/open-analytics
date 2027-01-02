COPY (
  SELECT
    regexp_replace(filename, '^(\.\./)+', '') AS rel_path,
    regexp_extract(regexp_replace(filename, '^(\.\./)+', ''), '^([^/]+/[^/]+)/', 1) || '/arcform.yaml' AS protocol_manifest,
    content AS raw
  FROM read_text([
    '../../datasets/*/*overrides.json',
    '../../examples/*/*overrides.json',
    '../../analyses/*/*overrides.json'
  ])
  ORDER BY rel_path
) TO 'build/overrides.csv' (HEADER, DELIMITER ',');
