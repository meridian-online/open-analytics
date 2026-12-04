COPY (SELECT * FROM read_csv('testdata/titles.csv', header = true, all_varchar = true)) TO 'build/titles.csv' (HEADER, DELIMITER ',');
