-- Welsh Index of Multiple Deprivation (WIMD) 2025: one row per 2021 Lower layer Super
-- Output Area (LSOA) in Wales, from two StatsWales datasets and the area list of one.
--
-- Both datasets are CSV in long form, one value a line, with the columns
--   Data values, Data description, Area code, Area name, Domain (or Sub-domain), Notes
-- ranks.csv holds, for the index and each of its eight domains, every LSOA's Rank,
-- Decile, Quintile, Quartile and Group; sub_domain_ranks.csv holds the Rank on each of
-- eight sub-domains. Each also has a line per local authority and domain with no value
-- and the note "Not available", since the index is not made for local authorities; those
-- lines are left out. areas.json is StatsWales' list of the first dataset's variables:
-- its "Area name" variable lists each local authority with the LSOAs in it, which is
-- where local_authority_code and local_authority come from.
--
-- The run fails on: a changed header; a line that does not have six fields (DuckDB's
-- reader refuses it); an area code that is not W01 (an LSOA) or W06 (a local authority)
-- and six digits; a local authority line that carries a value; a domain, sub-domain or
-- kind of value this model does not name; a value that is not a whole number in its
-- range, which for a rank is 1 to 1,917, the number of 2021 LSOAs in Wales; an LSOA with
-- a value repeated or missing; a decile, quintile, quartile or group that is not the one
-- the Welsh Government's rank bands give; an LSOA with no name or two names; an LSOA in
-- no local authority or in two; and a file with no LSOA rows.
--
-- The quintile, quartile and group of each domain are checked and then left out of the
-- table: they follow from the domain's rank by the same bands. The index keeps all five.
--
-- `release` is the edition, 2025, a literal: the files do not state it, and the URLs
-- arcform.yaml fetches are that edition's datasets.

-- line_no is the line's place in its file: the reader keeps the file's order.
CREATE OR REPLACE TEMP TABLE wimd_file AS
SELECT 'ranks.csv' AS file, row_number() OVER () AS line_no, *
FROM read_csv('build/welsh_government/ranks.csv',
              header = false, auto_detect = false, delim = ',', quote = '"', escape = '"',
              columns = {'value': 'VARCHAR', 'kind': 'VARCHAR', 'area_code': 'VARCHAR',
                         'area_name': 'VARCHAR', 'domain': 'VARCHAR', 'note': 'VARCHAR'})
UNION ALL
SELECT 'sub_domain_ranks.csv', row_number() OVER (), *
FROM read_csv('build/welsh_government/sub_domain_ranks.csv',
              header = false, auto_detect = false, delim = ',', quote = '"', escape = '"',
              columns = {'value': 'VARCHAR', 'kind': 'VARCHAR', 'area_code': 'VARCHAR',
                         'area_name': 'VARCHAR', 'domain': 'VARCHAR', 'note': 'VARCHAR'});

SELECT CASE WHEN count(*) > 0
            THEN error('header has changed: ' || min(file || ' has "' || header || '"'))
            ELSE 'headers as expected' END AS header_check
FROM (
  SELECT file, concat_ws(',', value, kind, area_code, area_name, domain, note) AS header
  FROM wimd_file WHERE line_no = 1
)
WHERE header <> 'Data values,Data description,Area code,Area name,'
                || CASE file WHEN 'ranks.csv' THEN 'Domain' ELSE 'Sub-domain' END || ',Notes';

-- Every value an LSOA has: the file, the domain and kind of value the source names, the
-- start of the column it becomes, and the highest value it can take.
CREATE OR REPLACE TEMP TABLE wimd_expected AS
WITH domains(domain, prefix) AS (
  VALUES
    ('WIMD', 'wimd'),
    ('Income', 'income'),
    ('Employment', 'employment'),
    ('Health', 'health'),
    ('Education', 'education'),
    ('Access to services', 'access_to_services'),
    ('Housing', 'housing'),
    ('Community safety', 'community_safety'),
    ('Physical environment', 'physical_environment')
),
kinds(kind, suffix, highest) AS (
  VALUES ('Rank', 'rank', 1917), ('Decile', 'decile', 10), ('Quintile', 'quintile', 5),
         ('Quartile', 'quartile', 4), ('Group', 'group', 5)
),
sub_domains(domain, prefix) AS (
  VALUES
    ('Access to services: physical access', 'physical_access'),
    ('Access to services: digital access', 'digital_access'),
    ('Housing: availability', 'housing_availability'),
    ('Housing: conditions', 'housing_conditions'),
    ('Physical environment: air quality', 'air_quality'),
    ('Physical environment: flood risk', 'flood_risk'),
    ('Physical environment: green space', 'green_space'),
    ('Physical environment: noise pollution', 'noise_pollution')
)
SELECT 'ranks.csv' AS file, domain, kind, prefix, prefix || '_' || suffix AS column_name, highest
FROM domains CROSS JOIN kinds
UNION ALL
SELECT 'sub_domain_ranks.csv', domain, 'Rank', prefix, prefix || '_rank', 1917
FROM sub_domains;

-- One row per value, each line held to its shape. An area name is trimmed: StatsWales
-- has one with a space after it (Llanfoist Fawr 1).
CREATE OR REPLACE TEMP TABLE wimd_value AS
SELECT
  f.file, f.area_code AS lsoa_code,
  CASE WHEN f.area_name IS NULL OR trim(f.area_name) = ''
         THEN error('LSOA has no name: ' || f.area_code)
       ELSE trim(f.area_name) END AS lsoa_name,
  f.kind, e.prefix, e.column_name,
  CASE WHEN e.column_name IS NULL
         THEN error('value not expected in ' || f.file || ': ' || coalesce(f.kind, '') || ' of '
                    || coalesce(f.domain, '') || ' (line ' || f.line_no || ')')
       WHEN f.value IS NULL OR NOT regexp_full_match(f.value, '[0-9]{1,4}')
            OR f.value::INTEGER NOT BETWEEN 1 AND e.highest
         THEN error(e.column_name || ' is not a whole number from 1 to ' || e.highest || ': '
                    || f.area_code || ' has ' || coalesce(f.value, ''))
       ELSE f.value::INTEGER END AS value
FROM (
  SELECT *,
    CASE WHEN area_code IS NULL OR NOT regexp_full_match(area_code, 'W0[16][0-9]{6}')
           THEN error('area code is not W01 or W06 and six digits: ' || coalesce(area_code, '')
                      || ' (' || file || ' line ' || line_no || ')')
         WHEN area_code LIKE 'W06%' AND value IS NOT NULL
           THEN error('local authority has a value: ' || area_code || ' (' || file || ' line ' || line_no || ')')
         ELSE area_code LIKE 'W01%' END AS is_lsoa
  FROM wimd_file
  WHERE line_no > 1
) f
LEFT JOIN wimd_expected e USING (file, domain, kind)
WHERE f.is_lsoa;

SELECT CASE WHEN count(*) = 0 THEN error('ranks.csv holds no LSOA rows')
            ELSE count(DISTINCT lsoa_code) END AS lsoas
FROM wimd_value WHERE file = 'ranks.csv';

SELECT CASE WHEN count(*) > 0
            THEN error('LSOA has a value more than once: ' || min(lsoa_code || ' ' || column_name))
            ELSE 'each value once' END AS repeated_check
FROM (SELECT lsoa_code, column_name FROM wimd_value GROUP BY ALL HAVING count(*) > 1);

SELECT CASE WHEN count(*) > 0
            THEN error('LSOA is missing a value: ' || min(lsoa_code || ' ' || column_name))
            ELSE 'every value present' END AS missing_check
FROM (
  SELECT l.lsoa_code, e.column_name
  FROM (SELECT DISTINCT lsoa_code FROM wimd_value) l CROSS JOIN wimd_expected e
  EXCEPT
  SELECT lsoa_code, column_name FROM wimd_value
);

SELECT CASE WHEN count(*) > 0 THEN error('LSOA has more than one name: ' || min(lsoa_code))
            ELSE 'one name each' END AS name_check
FROM (SELECT lsoa_code FROM wimd_value GROUP BY lsoa_code HAVING count(DISTINCT lsoa_name) > 1);

-- The last rank in each decile, quintile, quartile and deprivation group, from the
-- guidance sheet of the Welsh Government's spreadsheet of ranks.
SELECT CASE WHEN count(*) > 0
            THEN error('grouping does not follow from the rank: '
                       || min(lsoa_code || ' ' || column_name || ' is ' || value || ' at rank ' || rank))
            ELSE 'groupings follow the ranks' END AS band_check
FROM (
  SELECT g.lsoa_code, g.column_name, g.value, r.value AS rank,
    CASE g.kind
      WHEN 'Decile' THEN [191, 382, 574, 766, 958, 1149, 1341, 1533, 1724, 1917]
      WHEN 'Quintile' THEN [382, 766, 1149, 1533, 1917]
      WHEN 'Quartile' THEN [479, 958, 1437, 1917]
      WHEN 'Group' THEN [191, 382, 574, 958, 1917]
    END AS last_ranks
  FROM wimd_value g
  JOIN wimd_value r ON r.lsoa_code = g.lsoa_code AND r.prefix = g.prefix AND r.file = g.file AND r.kind = 'Rank'
  WHERE g.kind <> 'Rank'
)
WHERE value <> 1 + len(list_filter(last_ranks, lambda last_rank: last_rank < rank));

-- Each LSOA under its local authority.
CREATE OR REPLACE TEMP TABLE wimd_area AS
WITH authorities AS (
  SELECT unnest("values") AS la
  FROM read_json('build/welsh_government/areas.json',
                 columns = {'factTableColumn': 'VARCHAR',
                            'values': 'STRUCT(reference VARCHAR, description VARCHAR, children STRUCT(reference VARCHAR, description VARCHAR)[])[]'})
  WHERE "factTableColumn" = 'Areacode_pub'
)
SELECT
  unnest(la.children).reference AS lsoa_code,
  CASE WHEN la.reference IS NULL OR NOT regexp_full_match(la.reference, 'W06[0-9]{6}')
         THEN error('local authority code is not W06 and six digits: ' || coalesce(la.reference, ''))
       ELSE la.reference END AS local_authority_code,
  CASE WHEN la.description IS NULL OR trim(la.description) = ''
         THEN error('local authority has no name: ' || la.reference)
       ELSE trim(la.description) END AS local_authority
FROM authorities;

SELECT CASE WHEN count(*) > 0
            THEN error('LSOA is not in exactly one local authority: ' || min(lsoa_code || ' is in ' || n))
            ELSE 'one local authority each' END AS authority_check
FROM (
  SELECT l.lsoa_code, count(a.lsoa_code) AS n
  FROM (SELECT DISTINCT lsoa_code FROM wimd_value) l LEFT JOIN wimd_area a USING (lsoa_code)
  GROUP BY l.lsoa_code
)
WHERE n <> 1;

CREATE OR REPLACE TABLE wimd AS
WITH wide AS (
  PIVOT (SELECT lsoa_code, lsoa_name, column_name, value FROM wimd_value)
  ON column_name IN (
    'wimd_rank', 'wimd_decile', 'wimd_quintile', 'wimd_quartile', 'wimd_group',
    'income_rank', 'income_decile', 'employment_rank', 'employment_decile',
    'health_rank', 'health_decile', 'education_rank', 'education_decile',
    'access_to_services_rank', 'access_to_services_decile', 'housing_rank', 'housing_decile',
    'community_safety_rank', 'community_safety_decile',
    'physical_environment_rank', 'physical_environment_decile',
    'physical_access_rank', 'digital_access_rank', 'housing_availability_rank', 'housing_conditions_rank',
    'air_quality_rank', 'flood_risk_rank', 'green_space_rank', 'noise_pollution_rank')
  USING first(value)
  GROUP BY lsoa_code, lsoa_name
)
SELECT
  w.lsoa_code, w.lsoa_name, a.local_authority_code, a.local_authority,
  w.* EXCLUDE (lsoa_code, lsoa_name),
  '2025' AS release
FROM wide w JOIN wimd_area a USING (lsoa_code);
