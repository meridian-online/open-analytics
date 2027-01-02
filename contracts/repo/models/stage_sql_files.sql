COPY (
  SELECT
    regexp_replace(filename, '^(\.\./)+', '') AS rel_path,
    content
  FROM read_text([
    '../../datasets/**/*.sql',
    '../../contracts/**/*.sql',
    '../../examples/**/*.sql',
    '../../analyses/**/*.sql'
  ])
  WHERE NOT regexp_matches(regexp_replace(filename, '^(\.\./)+', ''), '(^|/)build(/|$)')
  ORDER BY rel_path
) TO 'build/sql_files.csv' (HEADER, DELIMITER ',');
