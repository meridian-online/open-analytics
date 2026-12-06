-- Label agreement corrections check (scoped to `contract_label_involving`):
-- Every correction in `label-agreement.json` naming a package in
-- `contract_label_involving` is resolved by walking its `key` / `key[name=value]`
-- pointer against the package's descriptor. A correction passes only while its pinned
-- declaration still stands (`state = 'declared'`). It fails when the package or pointer
-- is missing/ambiguous, when the declaration moved, or when the fix landed.
WITH RECURSIVE pkg_docs AS (
  SELECT package, raw::JSON AS doc
  FROM contract_label_packages
  WHERE json_valid(raw) AND json_type(raw::JSON) = 'OBJECT'
),
ag_doc AS (
  SELECT raw::JSON AS doc
  FROM contract_label_agreement
  WHERE json_valid(raw) AND json_type(raw::JSON) = 'OBJECT'
    AND json_type(json_extract(raw::JSON, '$.corrections')) = 'ARRAY'
),
corrs AS (
  SELECT
    c.idx AS corr_idx,
    trim(json_extract_string(c.entry, '$.package'), ' ' || chr(9) || chr(10) || chr(13)) AS package,
    json_extract_string(c.entry, '$.pointer') AS pointer,
    json_extract_string(c.entry, '$.verdict') AS verdict,
    list_contains(json_keys(c.entry), 'declares_contains') AS is_contains,
    json_extract_string(c.entry, '$.declares_contains') AS declares_contains,
    CASE
      WHEN list_contains(json_keys(c.entry), 'declares') THEN
        CASE
          WHEN json_type(json_extract(c.entry, '$.declares')) = 'DOUBLE'
               AND json_extract(c.entry, '$.declares')::DOUBLE = trunc(json_extract(c.entry, '$.declares')::DOUBLE)
               AND abs(json_extract(c.entry, '$.declares')::DOUBLE) < 9007199254740992
            THEN (json_extract(c.entry, '$.declares')::BIGINT)::VARCHAR
          ELSE json(json_extract(c.entry, '$.declares'))::VARCHAR
        END
      ELSE NULL
    END AS norm_declares,
    list_contains(json_keys(c.entry), 'becomes') AS has_becomes,
    CASE
      WHEN list_contains(json_keys(c.entry), 'becomes') THEN
        CASE
          WHEN json_type(json_extract(c.entry, '$.becomes')) = 'DOUBLE'
               AND json_extract(c.entry, '$.becomes')::DOUBLE = trunc(json_extract(c.entry, '$.becomes')::DOUBLE)
               AND abs(json_extract(c.entry, '$.becomes')::DOUBLE) < 9007199254740992
            THEN (json_extract(c.entry, '$.becomes')::BIGINT)::VARCHAR
          ELSE json(json_extract(c.entry, '$.becomes'))::VARCHAR
        END
      ELSE NULL
    END AS norm_becomes
  FROM ag_doc a,
       unnest(from_json(json_extract(a.doc, '$.corrections'), '["JSON"]')) WITH ORDINALITY AS c(entry, idx)
  WHERE json_type(c.entry) = 'OBJECT'
    AND json_type(json_extract(c.entry, '$.package')) = 'VARCHAR'
    AND json_type(json_extract(c.entry, '$.pointer')) = 'VARCHAR'
    AND trim(json_extract_string(c.entry, '$.package'), ' ' || chr(9) || chr(10) || chr(13))
        IN (SELECT package FROM contract_label_involving)
),
steps AS (
  SELECT
    c.corr_idx,
    s.idx AS step_idx,
    regexp_extract(s.part, '^([^.\[\]]+)(?:\[name=([^.\[\]]+)\])?$', 1) AS step_key,
    nullif(regexp_extract(s.part, '^([^.\[\]]+)(?:\[name=([^.\[\]]+)\])?$', 2), '') AS step_sel
  FROM corrs c,
       unnest(string_split(c.pointer, '.')) WITH ORDINALITY AS s(part, idx)
),
max_steps AS (
  SELECT corr_idx, max(step_idx) AS max_idx
  FROM steps
  GROUP BY corr_idx
),
walk AS (
  SELECT
    c.corr_idx,
    0 AS step_idx,
    p.doc AS cur,
    CASE WHEN p.doc IS NULL THEN 'missing' ELSE 'ok' END AS st,
    CASE WHEN p.doc IS NULL THEN 'no descriptor for package ' || c.package ELSE '' END AS detail
  FROM corrs c
  LEFT JOIN pkg_docs p ON p.package = c.package
  UNION ALL
  SELECT
    w.corr_idx,
    s.step_idx,
    CASE
      WHEN w.st <> 'ok' THEN NULL
      WHEN json_type(w.cur) IS DISTINCT FROM 'OBJECT' OR NOT list_contains(json_keys(w.cur), s.step_key) THEN NULL
      WHEN s.step_sel IS NULL THEN
        json_extract(w.cur, '$."' || replace(replace(s.step_key, '\', '\\'), '"', '\"') || '"')
      WHEN json_type(json_extract(w.cur, '$."' || replace(replace(s.step_key, '\', '\\'), '"', '\"') || '"')) IS DISTINCT FROM 'ARRAY' THEN NULL
      WHEN len(list_filter(
        from_json(json_extract(w.cur, '$."' || replace(replace(s.step_key, '\', '\\'), '"', '\"') || '"'), '["JSON"]'),
        lambda e: json_type(e) = 'OBJECT' AND json_extract_string(e, '$.name') = s.step_sel
      )) = 1 THEN list_filter(
        from_json(json_extract(w.cur, '$."' || replace(replace(s.step_key, '\', '\\'), '"', '\"') || '"'), '["JSON"]'),
        lambda e: json_type(e) = 'OBJECT' AND json_extract_string(e, '$.name') = s.step_sel
      )[1]
      ELSE NULL
    END AS cur,
    CASE
      WHEN w.st <> 'ok' THEN w.st
      WHEN json_type(w.cur) IS DISTINCT FROM 'OBJECT' OR NOT list_contains(json_keys(w.cur), s.step_key) THEN 'missing'
      WHEN s.step_sel IS NULL THEN 'ok'
      WHEN json_type(json_extract(w.cur, '$."' || replace(replace(s.step_key, '\', '\\'), '"', '\"') || '"')) IS DISTINCT FROM 'ARRAY' THEN 'missing'
      WHEN len(list_filter(
        from_json(json_extract(w.cur, '$."' || replace(replace(s.step_key, '\', '\\'), '"', '\"') || '"'), '["JSON"]'),
        lambda e: json_type(e) = 'OBJECT' AND json_extract_string(e, '$.name') = s.step_sel
      )) <> 1 THEN 'missing'
      ELSE 'ok'
    END AS st,
    CASE
      WHEN w.st <> 'ok' THEN w.detail
      WHEN json_type(w.cur) IS DISTINCT FROM 'OBJECT' OR NOT list_contains(json_keys(w.cur), s.step_key)
        THEN 'nothing is declared at ' || s.step_key
      WHEN s.step_sel IS NULL THEN ''
      WHEN json_type(json_extract(w.cur, '$."' || replace(replace(s.step_key, '\', '\\'), '"', '\"') || '"')) IS DISTINCT FROM 'ARRAY'
        THEN s.step_key || ' is not a list'
      WHEN len(list_filter(
        from_json(json_extract(w.cur, '$."' || replace(replace(s.step_key, '\', '\\'), '"', '\"') || '"'), '["JSON"]'),
        lambda e: json_type(e) = 'OBJECT' AND json_extract_string(e, '$.name') = s.step_sel
      )) <> 1
        THEN s.step_key || '[name=' || s.step_sel || '] did not match exactly one element'
      ELSE ''
    END AS detail
  FROM walk w
  JOIN steps s ON s.corr_idx = w.corr_idx AND s.step_idx = w.step_idx + 1
),
resolved AS (
  SELECT
    c.*,
    w.cur,
    w.st,
    w.detail,
    CASE
      WHEN w.st <> 'ok' THEN NULL
      WHEN json_type(w.cur) = 'DOUBLE'
           AND w.cur::DOUBLE = trunc(w.cur::DOUBLE)
           AND abs(w.cur::DOUBLE) < 9007199254740992
        THEN (w.cur::BIGINT)::VARCHAR
      ELSE json(w.cur)::VARCHAR
    END AS norm_found
  FROM corrs c
  JOIN max_steps m ON m.corr_idx = c.corr_idx
  JOIN walk w ON w.corr_idx = c.corr_idx AND w.step_idx = m.max_idx
),
judged AS (
  SELECT
    corr_idx,
    package,
    pointer,
    norm_found,
    CASE
      WHEN st <> 'ok' THEN 'missing'
      WHEN is_contains THEN
        CASE
          WHEN json_type(cur) = 'VARCHAR' AND contains(json_extract_string(cur, '$'), declares_contains) THEN 'declared'
          WHEN verdict = 'wrong' THEN 'landed'
          ELSE 'moved'
        END
      WHEN norm_found = norm_declares THEN 'declared'
      WHEN has_becomes AND norm_found = norm_becomes THEN 'landed'
      ELSE 'moved'
    END AS state,
    CASE
      WHEN st <> 'ok' THEN detail
      WHEN is_contains THEN
        CASE
          WHEN json_type(cur) = 'VARCHAR' AND contains(json_extract_string(cur, '$'), declares_contains) THEN ''
          WHEN verdict = 'wrong' THEN 'the pinned phrase is gone - the correction is in place'
          ELSE 'the pinned phrase is gone from a declaration pinned as right'
        END
      WHEN norm_found = norm_declares THEN ''
      WHEN has_becomes AND norm_found = norm_becomes THEN 'the package now declares what this entry asked for'
      ELSE 'the package declares neither the pinned value nor the corrected one'
    END AS reason
  FROM resolved
)
SELECT
  corr_idx,
  package,
  pointer,
  state,
  norm_found AS found,
  reason
FROM judged
WHERE state <> 'declared'
ORDER BY corr_idx;
