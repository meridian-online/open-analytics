COPY (
  SELECT
    regexp_extract(regexp_replace(filename, '^(\.\./)+', ''), '^examples/([^/]+)/datapackage\.json$', 1) AS package,
    content AS raw
  FROM read_text('../../examples/*/datapackage.json')
  ORDER BY package
) TO 'build/example_descriptors.csv' (HEADER, DELIMITER ',');
