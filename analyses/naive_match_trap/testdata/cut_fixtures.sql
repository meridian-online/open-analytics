-- Cut the test fixtures from the files a full run read. Run from the Protocol folder after
-- `arc run`: duckdb -init /dev/null < testdata/cut_fixtures.sql
--
-- The fixtures are real rows, so `arc test` reproduces every committed figure offline. The
-- LEI fixture holds each record a rule matches, each record the crosswalk links, and the
-- records that would match only if letters outside ASCII were thrown away.
ATTACH 'build/naive_match_trap.db' AS run (READ_ONLY);
CREATE TEMP TABLE bare AS
  SELECT DISTINCT regexp_replace(trim(regexp_replace(regexp_replace(lower(strip_accents(company_name)),
           '[^a-z0-9 ]', '', 'g'), ' +', ' ', 'g')),
           '( (inc|incorporated|corp|corporation|co|company|ltd|limited|llc|lp|plc|sa|nv|ag))+$', '') AS key
  FROM run.listed_companies;
COPY (FROM 'build/listed.parquet') TO 'testdata/listed.parquet' (FORMAT parquet, COMPRESSION zstd);
COPY (FROM 'build/sources.parquet') TO 'testdata/sources.parquet' (FORMAT parquet);
COPY (
  SELECT * FROM 'build/crosswalk.parquet'
  WHERE CAST(cik AS BIGINT) IN (SELECT cik FROM run.listed_companies) ORDER BY ALL
) TO 'testdata/crosswalk.parquet' (FORMAT parquet, COMPRESSION zstd);
COPY (
  SELECT * FROM 'build/lei.parquet'
  WHERE lei IN (SELECT id FROM run.name_keys WHERE side = 'lei')
     OR lei IN (SELECT unnest(leis) FROM run.crosswalk_links)
     OR (regexp_matches(legal_name, '[^\x00-\x7F]')
         AND regexp_replace(trim(regexp_replace(regexp_replace(lower(strip_accents(legal_name)),
               '[^a-z0-9 ]', '', 'g'), ' +', ' ', 'g')),
               '( (inc|incorporated|corp|corporation|co|company|ltd|limited|llc|lp|plc|sa|nv|ag))+$', '')
             IN (SELECT key FROM bare WHERE key <> ''))
  ORDER BY lei
) TO 'testdata/lei.parquet' (FORMAT parquet, COMPRESSION zstd);
-- Kroger is CIK 56873.
COPY (
  SELECT * FROM 'testdata/crosswalk.parquet' WHERE cik <> '56873' ORDER BY ALL
) TO 'testdata/crosswalk_without_kroger.parquet' (FORMAT parquet, COMPRESSION zstd);
