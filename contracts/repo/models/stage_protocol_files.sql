COPY (
  SELECT
    regexp_extract(regexp_replace(filename, '^(\.\./)+', ''), '^([^/]+/[^/]+)/', 1) || '/arcform.yaml' AS protocol_manifest,
    regexp_replace(filename, '^(\.\./)+', '') AS rel_path,
    content
  FROM read_text([
    '../../datasets/**/*.yaml',
    '../../datasets/**/*.sql',
    '../../datasets/**/*.py',
    '../../examples/**/*.yaml',
    '../../examples/**/*.sql',
    '../../examples/**/*.py',
    '../../analyses/**/*.yaml',
    '../../analyses/**/*.sql',
    '../../analyses/**/*.py'
  ])
  WHERE regexp_matches(regexp_replace(filename, '^(\.\./)+', ''), '^[^/]+/[^/]+/')
    AND NOT regexp_matches(regexp_replace(filename, '^(\.\./)+', ''), '(^|/)(testdata|build)(/|$)')
    AND NOT regexp_matches(regexp_replace(filename, '^(\.\./)+', ''), '(^|/)test_[^/]+$')
    AND NOT regexp_matches(regexp_replace(filename, '^(\.\./)+', ''), '(^|/)tests\.yaml$')
  ORDER BY rel_path
) TO 'build/protocol_files.csv' (HEADER, DELIMITER ',');
