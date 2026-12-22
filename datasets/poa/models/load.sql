-- Stage the two ABS workbooks. Run by the `load` step (needs DuckDB's excel extension);
-- paths resolve from the Protocol directory.
--
-- THE ALLOCATION FILE (POA_2021_AUST.xlsx), measured 2026-12-22: one sheet,
-- POA_2021_AUST, with a header in row 1 and 368,286 rows below it, one per Mesh Block:
-- its eleven-digit code, the Postal Area it is allocated to (code and name, the name
-- repeating the code), Australia's code and name, its area in square kilometres and its
-- linked-data identifier. 2,644 Postal Area codes appear. Three are ABS's special
-- purpose codes, which are not places and carry no area: 9494 (no usual address), 9797
-- (migratory, offshore and shipping) and ZZZZ (outside Australia). They are staged, so
-- the checks below see them, and flagged `special`, so poa.sql leaves them out.
--
-- A Mesh Block's state or territory is the first digit of its code, which is how ABS
-- builds the code. The identifier in the file is the Mesh Block's, not the Postal
-- Area's; it is checked against ABS's pattern here, and poa.sql writes the Postal
-- Area's by the same pattern.
--
-- THE SEIFA WORKBOOK (Postal Area, Indexes, SEIFA 2021.xlsx), measured 2026-12-22: eight
-- sheets. Tables 2 to 5 hold one index each (IRSD, IRSAD, IER, IEO) in one layout: three
-- banner rows, the table's title in row 4, two group headings in row 5, the column
-- headings in row 6, one row per Postal Area from row 7, blank rows, and a copyright
-- line. Columns D and H are empty spacers. Tables 2 to 4 hold 2,624 Postal Areas and
-- Table 5 holds 2,627. Table 6 lists the 19 areas ABS left out of at least one index,
-- with a Y for each index the area has no score in.
--
-- Every sheet is read as text from an explicit range, with no header row, so a code
-- keeps its leading zero. The data ranges are open at the bottom, so a row ABS adds is
-- read. No step numbers the rows, so nothing rests on the order a scan delivers them:
-- the heading rows are read one row at a time, and below them every row must be a
-- Postal Area (a four-digit code in column A), the one copyright line, or blank.
--
-- Staging tables: abs_mesh_blocks, one row per Mesh Block; abs_seifa_index, one row per
-- Postal Area and index; abs_seifa_excluded, one row per area in Table 6.
INSTALL excel; LOAD excel;

-- ── The allocation file ──────────────────────────────────────────────────────────
SELECT CASE WHEN concat_ws('|', trim(A), trim(B), trim(C), trim(D), trim(E), trim(F), trim(G), coalesce(trim(H), ''))
              = 'MB_CODE_2021|POA_CODE_2021|POA_NAME_2021|AUS_CODE_2021|AUS_NAME_2021|AREA_ALBERS_SQKM|ASGS_LOCI_URI_2021|'
            THEN 1
       ELSE error('Postal Area allocation file header has changed: found '
                  || concat_ws('|', trim(A), trim(B), trim(C), trim(D), trim(E), trim(F), trim(G), coalesce(trim(H), ''))) END
FROM read_xlsx('build/abs/POA_2021_AUST.xlsx', sheet = 'POA_2021_AUST', header = false, all_varchar = true,
               stop_at_empty = false, range = 'A1:H1');

CREATE OR REPLACE TABLE abs_mesh_blocks AS
WITH src AS (
  SELECT trim(A) AS mb_code, trim(B) AS poa_code, nullif(trim(F), '') AS area, trim(G) AS uri
  FROM read_xlsx('build/abs/POA_2021_AUST.xlsx', sheet = 'POA_2021_AUST', header = false, all_varchar = true,
                 stop_at_empty = false, range = 'A2:G')
  WHERE coalesce(trim(A), trim(B), trim(C), trim(D), trim(E), trim(F), trim(G)) IS NOT NULL
),
coded AS (
  SELECT
    CASE WHEN mb_code IS NULL OR mb_code = ''
         THEN error('Postal Area allocation file has a row with no Mesh Block code, for Postal Area ' || coalesce(poa_code, 'NULL'))
         ELSE mb_code END AS mb_code,
    CASE WHEN poa_code IS NULL OR poa_code = ''
         THEN error('Mesh Block ' || coalesce(mb_code, 'NULL') || ' has no Postal Area code')
         WHEN NOT regexp_full_match(poa_code, '[0-9]{4}') AND poa_code <> 'ZZZZ'
         THEN error('Postal Area code is neither four digits nor ZZZZ: ' || poa_code || ' on Mesh Block ' || coalesce(mb_code, 'NULL'))
         ELSE poa_code END AS poa_code,
    area,
    uri
  FROM src
)
SELECT
  mb_code,
  poa_code,
  poa_code IN ('9494', '9797', 'ZZZZ') AS special,
  -- The state or territory, for a Mesh Block of a Postal Area. A special purpose code's
  -- Mesh Blocks are not places (ZZZZ's is ZZZZZZZZZZZ), so theirs is left NULL.
  CASE WHEN poa_code IN ('9494', '9797', 'ZZZZ') THEN NULL
       WHEN NOT regexp_full_match(mb_code, '[1-9][0-9]{10}')
       THEN error('Mesh Block code is not eleven digits starting 1 to 9, so it names no state or territory: '
                  || mb_code || ' in Postal Area ' || poa_code)
       ELSE left(mb_code, 1)::INTEGER END AS state_digit,
  CASE WHEN poa_code IN ('9494', '9797', 'ZZZZ') THEN NULL
       ELSE CASE left(mb_code, 1)
              WHEN '1' THEN 'NSW' WHEN '2' THEN 'VIC' WHEN '3' THEN 'QLD' WHEN '4' THEN 'SA'
              WHEN '5' THEN 'WA' WHEN '6' THEN 'TAS' WHEN '7' THEN 'NT' WHEN '8' THEN 'ACT'
              WHEN '9' THEN 'OT' END END AS state,
  CASE WHEN poa_code IN ('9494', '9797', 'ZZZZ') THEN NULL
       WHEN area IS NULL
       THEN error('Postal Area ' || poa_code || ' has a Mesh Block with no area: ' || mb_code)
       WHEN try_cast(area AS DOUBLE) IS NULL OR NOT isfinite(try_cast(area AS DOUBLE)) OR try_cast(area AS DOUBLE) < 0
       THEN error('Postal Area ' || poa_code || ' has a Mesh Block whose area is not a number of square kilometres: '
                  || area || ' on ' || mb_code)
       ELSE area::DOUBLE END AS area_sq_km,
  CASE WHEN uri IS DISTINCT FROM 'http://linked.data.gov.au/dataset/asgsed3/MB/' || mb_code
       THEN error('Mesh Block ' || mb_code || ' has an identifier that is not ABS''s linked-data address for it: '
                  || coalesce(uri, 'NULL'))
       ELSE uri END AS uri
FROM coded;

SELECT error('Postal Area allocation file lists a Mesh Block twice: ' || mb_code)
FROM abs_mesh_blocks
GROUP BY mb_code
HAVING count(*) > 1
ORDER BY mb_code
LIMIT 1;

SELECT CASE WHEN count(*) FILTER (WHERE NOT special) = 0
            THEN error('Postal Area allocation file holds no Mesh Block of a Postal Area') ELSE 1 END
FROM abs_mesh_blocks;

-- ── The SEIFA workbook: the heading rows of Tables 2 to 6 ────────────────────────
-- Each row is read on its own, so a missing or moved row is a row that does not match.
CREATE OR REPLACE TEMP TABLE seifa_headings AS
WITH found AS (
  SELECT 2 AS table_no, 4 AS row_no, * FROM read_xlsx('build/abs/seifa_poa_2021.xlsx', sheet = 'Table 2', header = false, all_varchar = true, stop_at_empty = false, range = 'A4:R4')
  UNION ALL SELECT 2, 5, * FROM read_xlsx('build/abs/seifa_poa_2021.xlsx', sheet = 'Table 2', header = false, all_varchar = true, stop_at_empty = false, range = 'A5:R5')
  UNION ALL SELECT 2, 6, * FROM read_xlsx('build/abs/seifa_poa_2021.xlsx', sheet = 'Table 2', header = false, all_varchar = true, stop_at_empty = false, range = 'A6:R6')
  UNION ALL SELECT 3, 4, * FROM read_xlsx('build/abs/seifa_poa_2021.xlsx', sheet = 'Table 3', header = false, all_varchar = true, stop_at_empty = false, range = 'A4:R4')
  UNION ALL SELECT 3, 5, * FROM read_xlsx('build/abs/seifa_poa_2021.xlsx', sheet = 'Table 3', header = false, all_varchar = true, stop_at_empty = false, range = 'A5:R5')
  UNION ALL SELECT 3, 6, * FROM read_xlsx('build/abs/seifa_poa_2021.xlsx', sheet = 'Table 3', header = false, all_varchar = true, stop_at_empty = false, range = 'A6:R6')
  UNION ALL SELECT 4, 4, * FROM read_xlsx('build/abs/seifa_poa_2021.xlsx', sheet = 'Table 4', header = false, all_varchar = true, stop_at_empty = false, range = 'A4:R4')
  UNION ALL SELECT 4, 5, * FROM read_xlsx('build/abs/seifa_poa_2021.xlsx', sheet = 'Table 4', header = false, all_varchar = true, stop_at_empty = false, range = 'A5:R5')
  UNION ALL SELECT 4, 6, * FROM read_xlsx('build/abs/seifa_poa_2021.xlsx', sheet = 'Table 4', header = false, all_varchar = true, stop_at_empty = false, range = 'A6:R6')
  UNION ALL SELECT 5, 4, * FROM read_xlsx('build/abs/seifa_poa_2021.xlsx', sheet = 'Table 5', header = false, all_varchar = true, stop_at_empty = false, range = 'A4:R4')
  UNION ALL SELECT 5, 5, * FROM read_xlsx('build/abs/seifa_poa_2021.xlsx', sheet = 'Table 5', header = false, all_varchar = true, stop_at_empty = false, range = 'A5:R5')
  UNION ALL SELECT 5, 6, * FROM read_xlsx('build/abs/seifa_poa_2021.xlsx', sheet = 'Table 5', header = false, all_varchar = true, stop_at_empty = false, range = 'A6:R6')
  UNION ALL SELECT 6, 4, * FROM read_xlsx('build/abs/seifa_poa_2021.xlsx', sheet = 'Table 6', header = false, all_varchar = true, stop_at_empty = false, range = 'A4:R4')
  UNION ALL SELECT 6, 5, * FROM read_xlsx('build/abs/seifa_poa_2021.xlsx', sheet = 'Table 6', header = false, all_varchar = true, stop_at_empty = false, range = 'A5:R5')
  UNION ALL SELECT 6, 6, * FROM read_xlsx('build/abs/seifa_poa_2021.xlsx', sheet = 'Table 6', header = false, all_varchar = true, stop_at_empty = false, range = 'A6:R6')
)
SELECT table_no, row_no,
       concat_ws('|', coalesce(trim(A), ''), coalesce(trim(B), ''), coalesce(trim(C), ''), coalesce(trim(D), ''),
                 coalesce(trim(E), ''), coalesce(trim(F), ''), coalesce(trim(G), ''), coalesce(trim(H), ''),
                 coalesce(trim(I), ''), coalesce(trim(J), ''), coalesce(trim(K), ''), coalesce(trim(L), ''),
                 coalesce(trim(M), ''), coalesce(trim(N), ''), coalesce(trim(O), ''), coalesce(trim(P), ''),
                 coalesce(trim(Q), ''), coalesce(trim(R), '')) AS cells
FROM found;

SELECT CASE WHEN f.cells IS NOT DISTINCT FROM e.cells THEN 1
       ELSE error('SEIFA workbook heading has moved in Table ' || e.table_no || ', row ' || e.row_no
                  || ': expected ' || e.cells || ', found ' || coalesce(f.cells, 'no row')) END
FROM (VALUES
  (2, 4, 'Table 2 Postal Area (POA) Index of Relative Socio-economic Disadvantage, 2021|||||||||||||||||'),
  (3, 4, 'Table 3 Postal Area (POA) Index of Relative Socio-economic Advantage and Disadvantage, 2021|||||||||||||||||'),
  (4, 4, 'Table 4 Postal Area (POA) Index of Economic Resources, 2021|||||||||||||||||'),
  (5, 4, 'Table 5 Postal Area (POA) Index of Education and Occupation, 2021|||||||||||||||||'),
  (6, 4, 'Table 6 Postal Area (POA) Excluded Areas, 2021|||||||||||||||||'),
  (2, 5, '||||Ranking within Australia||||Ranking within State or Territory|||||||||'),
  (3, 5, '||||Ranking within Australia||||Ranking within State or Territory|||||||||'),
  (4, 5, '||||Ranking within Australia||||Ranking within State or Territory|||||||||'),
  (5, 5, '||||Ranking within Australia||||Ranking within State or Territory|||||||||'),
  (6, 5, '||Area did not receive an index score|||||||||||||||'),
  (2, 6, '2021 Postal Area (POA) Code|Usual Resident Population|Score||Rank|Decile|Percentile||State|Rank|Decile|Percentile|Minimum score for SA1s in area|Maximum score for SA1s in area|% Usual Resident Population without an SA1 level score|Data should be used with caution - area not well represented by SA1s|POA crosses state or territory boundaries|'),
  (3, 6, '2021 Postal Area (POA) Code|Usual Resident Population|Score||Rank|Decile|Percentile||State|Rank|Decile|Percentile|Minimum score for SA1s in area|Maximum score for SA1s in area|% Usual Resident Population without an SA1 level score|Data should be used with caution - area not well represented by SA1s|POA crosses state or territory boundaries|'),
  (4, 6, '2021 Postal Area (POA) Code|Usual Resident Population|Score||Rank|Decile|Percentile||State|Rank|Decile|Percentile|Minimum score for SA1s in area|Maximum score for SA1s in area|% Usual Resident Population without an SA1 level score|Data should be used with caution - area not well represented by SA1s|POA crosses state or territory boundaries|'),
  (5, 6, '2021 Postal Area (POA) Code|Usual Resident Population|Score||Rank|Decile|Percentile||State|Rank|Decile|Percentile|Minimum score for SA1s in area|Maximum score for SA1s in area|% Usual Resident Population without an SA1 level score|Data should be used with caution - area not well represented by SA1s|POA crosses state or territory boundaries|'),
  (6, 6, '2021 Postal Area (POA) Code|Usual Resident Population|IRSD|IRSAD|IER|IEO||||||||||||')
) e(table_no, row_no, cells)
LEFT JOIN seifa_headings f USING (table_no, row_no);

-- ── The SEIFA workbook: the rows of Tables 2 to 5 ────────────────────────────────
CREATE OR REPLACE TEMP TABLE seifa_rows AS
WITH cells AS (
  SELECT 2 AS table_no, 'irsd' AS index_name, * FROM read_xlsx('build/abs/seifa_poa_2021.xlsx', sheet = 'Table 2', header = false, all_varchar = true, stop_at_empty = false, range = 'A7:Q')
  UNION ALL SELECT 3, 'irsad', * FROM read_xlsx('build/abs/seifa_poa_2021.xlsx', sheet = 'Table 3', header = false, all_varchar = true, stop_at_empty = false, range = 'A7:Q')
  UNION ALL SELECT 4, 'ier', * FROM read_xlsx('build/abs/seifa_poa_2021.xlsx', sheet = 'Table 4', header = false, all_varchar = true, stop_at_empty = false, range = 'A7:Q')
  UNION ALL SELECT 5, 'ieo', * FROM read_xlsx('build/abs/seifa_poa_2021.xlsx', sheet = 'Table 5', header = false, all_varchar = true, stop_at_empty = false, range = 'A7:Q')
)
SELECT table_no, index_name,
       nullif(trim(A), '') AS A, nullif(trim(B), '') AS B, nullif(trim(C), '') AS C, nullif(trim(D), '') AS D,
       nullif(trim(E), '') AS E, nullif(trim(F), '') AS F, nullif(trim(G), '') AS G, nullif(trim(H), '') AS H,
       nullif(trim(I), '') AS I, nullif(trim(J), '') AS J, nullif(trim(K), '') AS K, nullif(trim(L), '') AS L,
       nullif(trim(M), '') AS M, nullif(trim(N), '') AS N, nullif(trim(O), '') AS O, nullif(trim(P), '') AS P,
       nullif(trim(Q), '') AS Q
FROM cells
WHERE coalesce(nullif(trim(A), ''), nullif(trim(B), ''), nullif(trim(C), ''), nullif(trim(D), ''), nullif(trim(E), ''),
               nullif(trim(F), ''), nullif(trim(G), ''), nullif(trim(H), ''), nullif(trim(I), ''), nullif(trim(J), ''),
               nullif(trim(K), ''), nullif(trim(L), ''), nullif(trim(M), ''), nullif(trim(N), ''), nullif(trim(O), ''),
               nullif(trim(P), ''), nullif(trim(Q), '')) IS NOT NULL;

-- Below the headings a row is a Postal Area or the copyright line, and nothing else.
SELECT error('SEIFA Table ' || table_no || ' has a row below its headings that is neither a four-digit Postal Area code nor the copyright line: '
             || coalesce(A, 'no code') || ', ' || coalesce(B, 'NULL') || ', ' || coalesce(C, 'NULL'))
FROM seifa_rows
WHERE A IS NULL
   OR NOT (regexp_full_match(A, '[0-9]{4}') OR (A LIKE '© Commonwealth of Australia%' AND coalesce(B, C, E, F, G, I, J, K, L, M, N, O, P, Q) IS NULL))
ORDER BY table_no, A
LIMIT 1;

-- The copyright line closes each table. A table without it was cut short or reworked.
SELECT CASE WHEN n = 1 THEN 1
       ELSE error('SEIFA Table ' || t.table_no || ' should end in one copyright line and has ' || n) END
FROM (VALUES (2), (3), (4), (5)) t(table_no),
     LATERAL (SELECT count(*) AS n FROM seifa_rows r WHERE r.table_no = t.table_no AND r.A LIKE '©%');

CREATE OR REPLACE TABLE abs_seifa_index AS
WITH r AS (
  SELECT *, 'SEIFA Table ' || table_no || ', Postal Area ' || A || ': ' AS loc,
         (J IN ('NA', '-'))::INTEGER + (K IN ('NA', '-'))::INTEGER + (L IN ('NA', '-'))::INTEGER AS state_blanks
  FROM seifa_rows
  WHERE regexp_full_match(A, '[0-9]{4}')
)
SELECT
  index_name,
  table_no,
  A AS poa_code,
  CASE WHEN D IS NOT NULL OR H IS NOT NULL
       THEN error(loc || 'a spacer column holds a value, so the columns have moved: ' || coalesce(D, H))
       WHEN B IS NULL OR NOT regexp_full_match(B, '[0-9]+')
       THEN error(loc || 'usual resident population is not a whole number: ' || coalesce(B, 'NULL'))
       ELSE B::BIGINT END AS usual_resident_population,
  CASE WHEN try_cast(C AS DOUBLE) IS NULL OR NOT isfinite(try_cast(C AS DOUBLE))
       THEN error(loc || 'score is not a number: ' || coalesce(C, 'NULL'))
       ELSE C::DOUBLE END AS score,
  CASE WHEN E IS NULL OR NOT regexp_full_match(E, '[1-9][0-9]*')
       THEN error(loc || 'rank is not a whole number from 1: ' || coalesce(E, 'NULL'))
       ELSE E::INTEGER END AS rank,
  CASE WHEN F IS NULL OR NOT regexp_full_match(F, '[0-9]+') OR F::INTEGER NOT BETWEEN 1 AND 10
       THEN error(loc || 'decile is not 1 to 10: ' || coalesce(F, 'NULL'))
       ELSE F::INTEGER END AS decile,
  CASE WHEN G IS NULL OR NOT regexp_full_match(G, '[0-9]+') OR G::INTEGER NOT BETWEEN 1 AND 100
       THEN error(loc || 'percentile is not 1 to 100: ' || coalesce(G, 'NULL'))
       ELSE G::INTEGER END AS percentile,
  CASE WHEN I IS NULL OR I NOT IN ('NSW', 'VIC', 'QLD', 'SA', 'WA', 'TAS', 'NT', 'ACT', 'OT', 'Cross Border')
       THEN error(loc || 'state is not one ABS uses: ' || coalesce(I, 'NULL'))
       WHEN (I = 'Cross Border') <> (Q IS NOT DISTINCT FROM 'Y')
       THEN error(loc || 'state is ' || I || ' but the crosses-boundaries flag is ' || coalesce(Q, 'blank'))
       ELSE I END AS state,
  -- ABS prints NA in all three within-state columns for an area it ranks in no state:
  -- the cross-border areas and, in this release, the Other Territories.
  CASE WHEN state_blanks NOT IN (0, 3)
       THEN error(loc || 'only some of the within-state rank, decile and percentile are NA')
       WHEN state_blanks = 0 AND I = 'Cross Border'
       THEN error(loc || 'a cross-border area carries a within-state rank')
       WHEN state_blanks = 3 THEN NULL
       WHEN J IS NULL OR NOT regexp_full_match(J, '[1-9][0-9]*')
       THEN error(loc || 'within-state rank is not a whole number from 1: ' || coalesce(J, 'NULL'))
       ELSE J::INTEGER END AS state_rank,
  CASE WHEN state_blanks = 3 THEN NULL
       WHEN K IS NULL OR NOT regexp_full_match(K, '[0-9]+') OR K::INTEGER NOT BETWEEN 1 AND 10
       THEN error(loc || 'within-state decile is not 1 to 10: ' || coalesce(K, 'NULL'))
       ELSE K::INTEGER END AS state_decile,
  CASE WHEN state_blanks = 3 THEN NULL
       WHEN L IS NULL OR NOT regexp_full_match(L, '[0-9]+') OR L::INTEGER NOT BETWEEN 1 AND 100
       THEN error(loc || 'within-state percentile is not 1 to 100: ' || coalesce(L, 'NULL'))
       ELSE L::INTEGER END AS state_percentile,
  CASE WHEN try_cast(M AS DOUBLE) IS NULL OR NOT isfinite(try_cast(M AS DOUBLE))
       THEN error(loc || 'minimum SA1 score is not a number: ' || coalesce(M, 'NULL'))
       ELSE M::DOUBLE END AS min_sa1_score,
  CASE WHEN try_cast(N AS DOUBLE) IS NULL OR NOT isfinite(try_cast(N AS DOUBLE))
       THEN error(loc || 'maximum SA1 score is not a number: ' || coalesce(N, 'NULL'))
       ELSE N::DOUBLE END AS max_sa1_score,
  CASE WHEN try_cast(O AS DOUBLE) IS NULL OR try_cast(O AS DOUBLE) NOT BETWEEN 0 AND 1
       THEN error(loc || 'share of population without an SA1 score is not a fraction from 0 to 1: ' || coalesce(O, 'NULL'))
       ELSE O::DOUBLE END AS population_share_unscored,
  CASE WHEN P IS NULL THEN false WHEN P = 'Y' THEN true
       ELSE error(loc || 'caution flag is neither Y nor blank: ' || P) END AS caution,
  CASE WHEN Q IS NULL THEN false WHEN Q = 'Y' THEN true
       ELSE error(loc || 'crosses-boundaries flag is neither Y nor blank: ' || Q) END AS crosses_state_border
FROM r;

SELECT error('SEIFA Table ' || table_no || ' lists Postal Area ' || poa_code || ' twice')
FROM abs_seifa_index
GROUP BY table_no, poa_code
HAVING count(*) > 1
ORDER BY table_no, poa_code
LIMIT 1;

-- ── The SEIFA workbook: Table 6, the areas with no score in some index ───────────
CREATE OR REPLACE TEMP TABLE seifa_excluded_rows AS
SELECT nullif(trim(A), '') AS A, nullif(trim(B), '') AS B, nullif(trim(C), '') AS C,
       nullif(trim(D), '') AS D, nullif(trim(E), '') AS E, nullif(trim(F), '') AS F
FROM read_xlsx('build/abs/seifa_poa_2021.xlsx', sheet = 'Table 6', header = false, all_varchar = true,
               stop_at_empty = false, range = 'A7:F')
WHERE coalesce(nullif(trim(A), ''), nullif(trim(B), ''), nullif(trim(C), ''), nullif(trim(D), ''),
               nullif(trim(E), ''), nullif(trim(F), '')) IS NOT NULL;

SELECT error('SEIFA Table 6 has a row below its headings that is neither a four-digit Postal Area code nor the copyright line: '
             || coalesce(A, 'no code') || ', ' || coalesce(B, 'NULL'))
FROM seifa_excluded_rows
WHERE A IS NULL
   OR NOT (regexp_full_match(A, '[0-9]{4}') OR (A LIKE '© Commonwealth of Australia%' AND coalesce(B, C, D, E, F) IS NULL))
ORDER BY A
LIMIT 1;

SELECT CASE WHEN count(*) = 1 THEN 1
       ELSE error('SEIFA Table 6 should end in one copyright line and has ' || count(*)) END
FROM seifa_excluded_rows
WHERE A LIKE '©%';

CREATE OR REPLACE TABLE abs_seifa_excluded AS
SELECT
  A AS poa_code,
  CASE WHEN B IS NULL OR NOT regexp_full_match(B, '[0-9]+')
       THEN error('SEIFA Table 6, area ' || A || ': usual resident population is not a whole number: ' || coalesce(B, 'NULL'))
       ELSE B::BIGINT END AS usual_resident_population,
  CASE WHEN C IN ('Y', 'N') AND D IN ('Y', 'N') AND E IN ('Y', 'N') AND F IN ('Y', 'N') THEN C = 'Y'
       ELSE error('SEIFA Table 6, area ' || A || ': an index column is neither Y nor N: '
                  || concat_ws(', ', coalesce(C, 'blank'), coalesce(D, 'blank'), coalesce(E, 'blank'), coalesce(F, 'blank'))) END AS irsd_excluded,
  D = 'Y' AS irsad_excluded,
  E = 'Y' AS ier_excluded,
  F = 'Y' AS ieo_excluded
FROM seifa_excluded_rows
WHERE regexp_full_match(A, '[0-9]{4}');

SELECT error('SEIFA Table 6 lists area ' || poa_code || ' twice')
FROM abs_seifa_excluded
GROUP BY poa_code
HAVING count(*) > 1
ORDER BY poa_code
LIMIT 1;
