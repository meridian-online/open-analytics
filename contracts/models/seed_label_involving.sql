COPY (SELECT * FROM read_csv('testdata/label_involving.csv', header = true, all_varchar = true)) TO 'build/label_involving.csv' (HEADER, DELIMITER ',');
