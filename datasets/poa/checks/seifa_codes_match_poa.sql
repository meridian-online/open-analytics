-- abs/seifa_poa_2021 and abs/poa_2021 must hold the same Postal Area codes: SEIFA 2021
-- is built on the 2021 Postal Areas, so a code in one and not the other means the two
-- workbooks are of different editions, or one was cut short. Returns each code with the
-- table that lacks it.
SELECT poa_code, 'not in abs/seifa_poa_2021' AS problem
FROM read_parquet('build/poa_2021.parquet')
WHERE poa_code NOT IN (SELECT poa_code FROM read_parquet('build/seifa_poa_2021.parquet'))
UNION ALL
SELECT poa_code, 'not in abs/poa_2021' AS problem
FROM read_parquet('build/seifa_poa_2021.parquet')
WHERE poa_code NOT IN (SELECT poa_code FROM read_parquet('build/poa_2021.parquet'))
ORDER BY poa_code;
