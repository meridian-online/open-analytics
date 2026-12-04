COPY (SELECT * FROM read_csv('testdata/crosswalk.csv', header = true, all_varchar = true)) TO 'build/crosswalk.csv' (HEADER, DELIMITER ',');
