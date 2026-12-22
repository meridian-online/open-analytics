-- Guard 2, on the Parquet the publish is exported as: a row is returned, and the run
-- fails, for every postcode starting BT, GY, JE or IM and for every row whose country
-- code is not England's, Scotland's or Wales's. Northern Ireland's rows are outside
-- ONS's open licence, and nothing ONS states covers the Channel Islands' and the Isle
-- of Man's. models/load.sql asserts the same on the table before the export.
SELECT postcode, country_code
FROM read_parquet('build/stage/postcodes_gb.parquet')
WHERE regexp_matches(upper(postcode), '^(BT|GY|JE|IM)')
   OR regexp_matches(upper(postcode_compact), '^(BT|GY|JE|IM)')
   OR regexp_matches(upper(outcode), '^(BT|GY|JE|IM)')
   OR country_code IS NULL
   OR country_code NOT IN ('E92000001', 'S92000003', 'W92000004')
   OR country IS NULL
   OR country NOT IN ('England', 'Scotland', 'Wales');
