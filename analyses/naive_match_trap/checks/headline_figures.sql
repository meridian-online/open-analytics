-- Every figure in the table and the file, side by side, wherever they differ.
SELECT coalesce(h.figure, f.figure) AS figure, h.value AS from_the_data, f.value AS committed
FROM headline_figures h
FULL JOIN read_csv('figures.csv', header = true, columns = {'figure': 'VARCHAR', 'value': 'BIGINT'}) f
  ON f.figure = h.figure
WHERE h.value IS DISTINCT FROM f.value;
