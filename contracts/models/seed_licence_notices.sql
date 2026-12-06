COPY (SELECT * FROM read_csv('testdata/licence_notices.csv', header = true, all_varchar = true)) TO 'build/licence_notices.csv' (HEADER, DELIMITER ',');
