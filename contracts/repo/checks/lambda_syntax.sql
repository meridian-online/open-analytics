-- Refuse any shipped SQL file that sets, resets or pragmas DuckDB's deprecated
-- `lambda_syntax` option, and refuse an emptied or missing SQL root.
--
-- Comments (line `--` and nested block `/* ... */`) and string literals (`'...'`,
-- `E'...'`/`e'...'` with backslash escapes, and dollar-quoted `$$...$$` /
-- `$tag$...$tag$`) are blanked to spaces while keeping newlines, so prose explaining
-- the old setting is ignored and line numbers stay intact. Double-quoted identifiers
-- are kept verbatim because `"lambda_syntax"` names the setting.
WITH RECURSIVE required_roots(root) AS (
  VALUES ('datasets'), ('contracts'), ('examples'), ('analyses')
),
shipped AS (
  SELECT
    split_part(rel_path, '/', 1) AS root,
    rel_path,
    replace(coalesce(content, ''), chr(13), '') AS sql
  FROM repo_sql_files
  WHERE NOT regexp_matches(rel_path, '(^|/)build(/|$)')
),
empty_roots AS (
  SELECT
    r.root AS subject,
    r.root || ': root holds no shipped .sql file' AS detail
  FROM required_roots r
  WHERE NOT EXISTS (
    SELECT 1 FROM shipped s WHERE s.root = r.root
  )
),
candidates AS (
  SELECT
    rel_path,
    sql,
    length(sql) AS n
  FROM shipped
  WHERE regexp_matches(sql, '(?i)lambda_syntax')
),
scan(rel_path, sql, n, pos, depth, out) AS (
  SELECT rel_path, sql, n, 1::BIGINT, 0::INTEGER, ''::VARCHAR
  FROM candidates
  UNION ALL
  SELECT
    s.rel_path,
    s.sql,
    s.n,
    step.next_pos,
    step.next_depth,
    s.out || step.chunk
  FROM scan s
  CROSS JOIN LATERAL (
    SELECT
      substr(s.sql, s.pos) AS rem,
      strpos(substr(s.sql, s.pos), '--') AS p_dash,
      strpos(substr(s.sql, s.pos), '/*') AS p_blk,
      strpos(substr(s.sql, s.pos), '*/') AS p_end,
      strpos(substr(s.sql, s.pos), '''') AS p_sq,
      strpos(substr(s.sql, s.pos), '"') AS p_dq,
      strpos(substr(s.sql, s.pos), '$') AS p_dol
  ) d
  CROSS JOIN LATERAL (
    SELECT least(
      CASE WHEN d.p_dash > 0 THEN d.p_dash END,
      CASE WHEN d.p_blk > 0 THEN d.p_blk END,
      CASE WHEN d.p_sq > 0 THEN d.p_sq END,
      CASE WHEN d.p_dq > 0 THEN d.p_dq END,
      CASE WHEN d.p_dol > 0 THEN d.p_dol END
    ) AS min_p
  ) m
  CROSS JOIN LATERAL (
    SELECT
      CASE
        WHEN s.depth = 0 AND m.min_p = d.p_dash THEN strpos(substr(d.rem, d.p_dash), chr(10))
        ELSE 0
      END AS dash_nl,
      CASE
        WHEN s.depth = 0 AND m.min_p = d.p_sq
          AND d.p_sq >= 2
          AND (s.pos + d.p_sq - 1) >= 2
          AND substr(s.sql, s.pos + d.p_sq - 2, 1) IN ('E', 'e')
          AND ((s.pos + d.p_sq - 1) = 2 OR NOT regexp_matches(substr(s.sql, s.pos + d.p_sq - 3, 1), '[A-Za-z0-9_$]'))
        THEN true
        ELSE false
      END AS is_esc,
      CASE
        WHEN s.depth = 0 AND m.min_p = d.p_sq THEN substr(d.rem, d.p_sq)
        ELSE ''
      END AS sq_tail,
      CASE
        WHEN s.depth = 0 AND m.min_p = d.p_dq THEN regexp_extract(substr(d.rem, d.p_dq), '^"(?:""|[^"])*"')
        ELSE ''
      END AS dq_tok,
      CASE
        WHEN s.depth = 0 AND m.min_p = d.p_dol
          AND ((s.pos + d.p_dol - 1) = 1 OR NOT regexp_matches(substr(s.sql, s.pos + d.p_dol - 2, 1), '[A-Za-z0-9_$]'))
        THEN regexp_extract(substr(d.rem, d.p_dol), '^\$(?:[A-Za-z_][A-Za-z0-9_]*)?\$')
        ELSE ''
      END AS dol_tag
  ) tok
  CROSS JOIN LATERAL (
    SELECT
      CASE
        WHEN s.depth = 0 AND m.min_p = d.p_sq AND tok.is_esc THEN
          regexp_extract(tok.sq_tail, '(?s)^''(?:\\.|''''|[^''\\])*''')
        WHEN s.depth = 0 AND m.min_p = d.p_sq THEN
          regexp_extract(tok.sq_tail, '^''(?:''''|[^''])*''')
        ELSE ''
      END AS sq_tok,
      CASE
        WHEN tok.dol_tag <> '' THEN
          strpos(substr(d.rem, d.p_dol + length(tok.dol_tag)), tok.dol_tag)
        ELSE 0
      END AS dol_close
  ) span
  CROSS JOIN LATERAL (
    SELECT
      CASE
        WHEN s.depth > 0 AND d.p_blk = 0 AND d.p_end = 0 THEN s.n + 1
        WHEN s.depth > 0 AND d.p_blk > 0 AND (d.p_end = 0 OR d.p_blk < d.p_end) THEN s.pos + d.p_blk + 1
        WHEN s.depth > 0 THEN s.pos + d.p_end + 1
        WHEN m.min_p IS NULL THEN s.n + 1
        WHEN m.min_p = d.p_dash AND tok.dash_nl = 0 THEN s.n + 1
        WHEN m.min_p = d.p_dash THEN s.pos + d.p_dash - 1 + tok.dash_nl
        WHEN m.min_p = d.p_blk THEN s.pos + d.p_blk + 1
        WHEN m.min_p = d.p_sq AND length(span.sq_tok) > 0 THEN s.pos + d.p_sq - 1 + length(span.sq_tok)
        WHEN m.min_p = d.p_sq THEN s.n + 1
        WHEN m.min_p = d.p_dq AND length(tok.dq_tok) > 0 THEN s.pos + d.p_dq - 1 + length(tok.dq_tok)
        WHEN m.min_p = d.p_dq THEN s.n + 1
        WHEN tok.dol_tag <> '' AND span.dol_close > 0 THEN s.pos + d.p_dol - 1 + 2 * length(tok.dol_tag) + span.dol_close - 1
        WHEN tok.dol_tag <> '' THEN s.n + 1
        ELSE s.pos + d.p_dol
      END AS next_pos,
      CASE
        WHEN s.depth > 0 AND d.p_blk = 0 AND d.p_end = 0 THEN s.depth
        WHEN s.depth > 0 AND d.p_blk > 0 AND (d.p_end = 0 OR d.p_blk < d.p_end) THEN s.depth + 1
        WHEN s.depth > 0 THEN s.depth - 1
        WHEN m.min_p = d.p_blk THEN 1
        ELSE 0
      END AS next_depth,
      CASE
        WHEN s.depth > 0 AND d.p_blk = 0 AND d.p_end = 0 THEN
          regexp_replace(d.rem, '[^\n]', ' ', 'g')
        WHEN s.depth > 0 AND d.p_blk > 0 AND (d.p_end = 0 OR d.p_blk < d.p_end) THEN
          regexp_replace(substr(d.rem, 1, d.p_blk + 1), '[^\n]', ' ', 'g')
        WHEN s.depth > 0 THEN
          regexp_replace(substr(d.rem, 1, d.p_end + 1), '[^\n]', ' ', 'g')
        WHEN m.min_p IS NULL THEN d.rem
        WHEN m.min_p = d.p_dash AND tok.dash_nl = 0 THEN
          substr(d.rem, 1, d.p_dash - 1) || repeat(' ', length(d.rem) - d.p_dash + 1)
        WHEN m.min_p = d.p_dash THEN
          substr(d.rem, 1, d.p_dash - 1) || repeat(' ', tok.dash_nl - 1) || chr(10)
        WHEN m.min_p = d.p_blk THEN
          substr(d.rem, 1, d.p_blk - 1) || '  '
        WHEN m.min_p = d.p_sq AND tok.is_esc AND length(span.sq_tok) > 0 THEN
          substr(d.rem, 1, d.p_sq - 2) || ' ' || regexp_replace(span.sq_tok, '[^\n]', ' ', 'g')
        WHEN m.min_p = d.p_sq AND tok.is_esc THEN
          substr(d.rem, 1, d.p_sq - 2) || regexp_replace(substr(d.rem, d.p_sq - 1), '[^\n]', ' ', 'g')
        WHEN m.min_p = d.p_sq AND length(span.sq_tok) > 0 THEN
          substr(d.rem, 1, d.p_sq - 1) || regexp_replace(span.sq_tok, '[^\n]', ' ', 'g')
        WHEN m.min_p = d.p_sq THEN
          substr(d.rem, 1, d.p_sq - 1) || regexp_replace(tok.sq_tail, '[^\n]', ' ', 'g')
        WHEN m.min_p = d.p_dq AND length(tok.dq_tok) > 0 THEN
          substr(d.rem, 1, d.p_dq - 1 + length(tok.dq_tok))
        WHEN m.min_p = d.p_dq THEN d.rem
        WHEN tok.dol_tag <> '' AND span.dol_close > 0 THEN
          substr(d.rem, 1, d.p_dol - 1) || regexp_replace(
            substr(d.rem, d.p_dol, 2 * length(tok.dol_tag) + span.dol_close - 1),
            '[^\n]', ' ', 'g'
          )
        WHEN tok.dol_tag <> '' THEN
          substr(d.rem, 1, d.p_dol - 1) || regexp_replace(substr(d.rem, d.p_dol), '[^\n]', ' ', 'g')
        ELSE
          substr(d.rem, 1, d.p_dol)
      END AS chunk
  ) step
  WHERE s.pos <= s.n
),
blanked AS (
  SELECT rel_path, sql, out AS cleaned
  FROM scan
  WHERE pos > n
),
findings AS (
  SELECT
    rel_path AS subject,
    rel_path || ':' || line_no || ': ' || trim(string_split(sql, chr(10))[line_no])
      || ' (sets DuckDB''s deprecated lambda_syntax; write each lambda as `lambda x: ...` and remove the statement)' AS detail
  FROM (
    SELECT
      rel_path,
      sql,
      1 + length(prefix) - length(replace(prefix, chr(10), '')) AS line_no
    FROM (
      SELECT
        rel_path,
        sql,
        regexp_extract(
          cleaned,
          '(?is)^(.*?)\b(?:SET|RESET|PRAGMA)\s+(?:(?:GLOBAL|SESSION|LOCAL)\s+)?"?lambda_syntax"?\b',
          1
        ) AS prefix
      FROM blanked
      WHERE regexp_matches(
        cleaned,
        '(?i)\b(?:SET|RESET|PRAGMA)\s+(?:(?:GLOBAL|SESSION|LOCAL)\s+)?"?lambda_syntax"?\b'
      )
    )
  )
)
SELECT subject, detail FROM empty_roots
UNION ALL
SELECT subject, detail FROM findings
ORDER BY subject, detail;
