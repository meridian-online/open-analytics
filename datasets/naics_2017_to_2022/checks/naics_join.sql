-- Refuse a build where any pairing's to_code is missing from census/naics_2022's code list.
-- The declared join is complete: Census's concordance bridges to the 2022 national industries.
SELECT x.to_code
FROM read_parquet('build/stage/naics_2017_to_2022.parquet') x
WHERE NOT EXISTS (SELECT 1 FROM naics n WHERE n.code = x.to_code);
