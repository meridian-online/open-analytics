COPY (SELECT * FROM read_csv('testdata/licence_descriptors.csv', header = true, all_varchar = true)) TO 'build/licence_descriptors.csv' (HEADER, DELIMITER ',');
