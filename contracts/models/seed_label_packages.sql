COPY (SELECT * FROM read_csv('testdata/label_packages.csv', header = true, all_varchar = true)) TO 'build/label_packages.csv' (HEADER, DELIMITER ',');
