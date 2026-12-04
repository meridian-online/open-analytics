COPY (SELECT * FROM read_csv('testdata/title_level.csv', header = true, all_varchar = true)) TO 'build/title_level.csv' (HEADER, DELIMITER ',');
