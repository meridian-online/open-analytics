COPY (
  SELECT content AS raw
  FROM read_text('../../datasets/registry.json')
) TO 'build/registry.csv' (HEADER, DELIMITER ',');
