-- USITC's outline of the schedule, as the outline Protocol in ../hts/outline built it
-- from the export this Run fetched (the `outline` step): `hts_outline`, one row per
-- USITC row, and `hts_levels`, the text for every code prefix. See that Protocol's
-- models/outline.sql for their columns.
CREATE OR REPLACE TABLE hts_outline AS
SELECT * FROM read_parquet('build/hts_outline.parquet');

CREATE OR REPLACE TABLE hts_levels AS
SELECT * FROM read_parquet('build/hts_levels.parquet');
