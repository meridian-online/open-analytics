COPY (SELECT * FROM read_csv('testdata/label_agreement.csv', header = true, all_varchar = true)) TO 'build/label_agreement.csv' (HEADER, DELIMITER ',');
