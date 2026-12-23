-- The descriptor declares that every to_code is a national industry of census/naics_2022,
-- so refuse a crosswalk with a 2022 code the published table lacks, or holds at another
-- level. Returns each such code.
SELECT DISTINCT x.to_code
FROM read_parquet('build/naics_2017_to_2022.parquet') x
WHERE NOT EXISTS (
  SELECT 1 FROM read_parquet('build/naics_2022.parquet') n
  WHERE n.code = x.to_code AND n.level = 'national_industry'
)
ORDER BY x.to_code;
