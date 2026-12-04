COPY (SELECT * FROM read_csv('testdata/crosswalk_shape.csv', header = true, all_varchar = true)) TO 'build/crosswalk_shape.csv' (HEADER, DELIMITER ',');
