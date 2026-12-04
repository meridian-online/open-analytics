COPY (SELECT * FROM read_csv('testdata/code_list.csv', header = true, all_varchar = true)) TO 'build/code_list.csv' (HEADER, DELIMITER ',');
