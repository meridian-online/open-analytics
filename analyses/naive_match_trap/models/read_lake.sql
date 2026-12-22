-- The three sources at one lake snapshot, cut to the columns the analysis reads and saved
-- as files, so every later step and every test reads files and not the network.
INSTALL ducklake;
LOAD ducklake;
INSTALL httpfs;
LOAD httpfs;
ATTACH 'ducklake:https://openlake.meridian.online/catalog/open.ducklake' AS open_lake
  (READ_ONLY, SNAPSHOT_VERSION 39);

COPY (
  SELECT cik, company_name, ticker FROM open_lake.sec.company_tickers_exchange ORDER BY ALL
) TO 'build/listed.parquet' (FORMAT parquet, COMPRESSION zstd);

COPY (
  SELECT lei, legal_name, country, registration_status FROM open_lake.gleif.lei ORDER BY lei
) TO 'build/lei.parquet' (FORMAT parquet, COMPRESSION zstd);

-- Fund series are keyed by an SEC series ID, not a company's CIK, so they are left out.
COPY (
  SELECT key AS cik, lei, tier, method, category, as_of
  FROM open_lake.library.edgar_lei
  WHERE key_type = 'cik'
  ORDER BY ALL
) TO 'build/crosswalk.parquet' (FORMAT parquet, COMPRESSION zstd);

-- A table's date is the UTC date of the newest snapshot, up to the pinned one, whose
-- commit names it.
COPY (
  WITH records(source, records) AS (
    SELECT 'sec.company_tickers_exchange', count(*) FROM open_lake.sec.company_tickers_exchange
    UNION ALL SELECT 'gleif.lei', count(*) FROM open_lake.gleif.lei
    UNION ALL SELECT 'library.edgar_lei', count(*) FROM open_lake.library.edgar_lei
  )
  SELECT r.source,
         r.records,
         39 AS lake_snapshot,
         CAST(max(s.snapshot_time) AT TIME ZONE 'UTC' AS DATE) AS published_on,
         CAST(now() AT TIME ZONE 'UTC' AS DATE) AS read_on
  FROM records r
  JOIN ducklake_snapshots('open_lake') s
    ON s.snapshot_id <= 39
   AND list_contains(string_split(replace(s.commit_message, 'ducklake_write: ', ''), ', '), r.source)
  GROUP BY ALL
  ORDER BY r.source
) TO 'build/sources.parquet' (FORMAT parquet);

DETACH open_lake;
