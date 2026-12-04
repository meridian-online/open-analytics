COPY (SELECT * FROM read_csv('testdata/code_list_levels.csv', header = true, all_varchar = true)) TO 'build/code_list_levels.csv' (HEADER, DELIMITER ',');
