-- Label agreement (strict, scoped to `contract_label_involving`):
-- Every concept difference (fields sharing `x-finetype-label`, excluding NULL and
-- `unknown`, differing on `type`, `format`, or any `constraints.<k>`) and every
-- field-name difference (fields sharing a name across packages differing on
-- `x-finetype-label`) involving a package in `contract_label_involving` must be closed by
-- a matching pinned reason in `label-agreement.json` (either exact, or an awaiting reason
-- whose absent packages are not in `contract_label_packages` and whose present members
-- match the difference's values exactly). A correction never closes a difference.
WITH pkg_docs AS (
  SELECT package, raw::JSON AS doc
  FROM contract_label_packages
  WHERE json_valid(raw) AND json_type(raw::JSON) = 'OBJECT'
    AND json_type(json_extract(raw::JSON, '$.resources')) = 'ARRAY'
),
present_pkgs AS (
  SELECT DISTINCT package FROM pkg_docs
),
fields AS (
  SELECT
    p.package,
    trim(json_extract_string(f.fld, '$.name'), ' ' || chr(9) || chr(10) || chr(13)) AS field_name,
    p.package || '.' || trim(json_extract_string(f.fld, '$.name'), ' ' || chr(9) || chr(10) || chr(13)) AS ident,
    CASE
      WHEN json_type(json_extract(f.fld, '$."x-finetype-label"')) = 'VARCHAR'
        THEN json_extract_string(f.fld, '$."x-finetype-label"')
      ELSE NULL
    END AS label,
    f.fld
  FROM pkg_docs p,
       unnest(from_json(json_extract(p.doc, '$.resources'), '["JSON"]')) AS r(res),
       unnest(from_json(json_extract(r.res, '$.schema.fields'), '["JSON"]')) AS f(fld)
  WHERE json_type(r.res) = 'OBJECT'
    AND json_type(json_extract(r.res, '$.schema')) = 'OBJECT'
    AND json_type(json_extract(r.res, '$.schema.fields')) = 'ARRAY'
    AND json_type(f.fld) = 'OBJECT'
    AND json_type(json_extract(f.fld, '$.name')) = 'VARCHAR'
),
field_props AS (
  SELECT ident, 'type' AS prop, json_extract(fld, '$.type') AS val
  FROM fields
  WHERE json_extract(fld, '$.type') IS NOT NULL
  UNION ALL
  SELECT ident, 'format' AS prop, json_extract(fld, '$.format') AS val
  FROM fields
  WHERE json_extract(fld, '$.format') IS NOT NULL
  UNION ALL
  SELECT
    f.ident,
    'constraints.' || k.ck AS prop,
    json_extract(json_extract(f.fld, '$.constraints'), '$."' || replace(replace(k.ck, '\', '\\'), '"', '\"') || '"') AS val
  FROM fields f,
       unnest(json_keys(json_extract(f.fld, '$.constraints'))) AS k(ck)
  WHERE json_type(json_extract(f.fld, '$.constraints')) = 'OBJECT'
),
concept_groups AS (
  SELECT label
  FROM fields
  WHERE label IS NOT NULL AND label <> 'unknown'
  GROUP BY label
  HAVING count(*) > 1
),
concept_group_props AS (
  SELECT DISTINCT f.label, fp.prop
  FROM fields f
  JOIN concept_groups g ON g.label = f.label
  JOIN field_props fp ON fp.ident = f.ident
),
concept_grid AS (
  SELECT
    gp.label AS diff_key,
    gp.prop,
    f.package,
    f.ident,
    CASE
      WHEN fp.val IS NULL THEN 'null'
      WHEN json_type(fp.val) = 'DOUBLE'
           AND fp.val::DOUBLE = trunc(fp.val::DOUBLE)
           AND abs(fp.val::DOUBLE) < 9007199254740992
        THEN (fp.val::BIGINT)::VARCHAR
      ELSE json(fp.val)::VARCHAR
    END AS norm_val
  FROM concept_group_props gp
  JOIN fields f ON f.label = gp.label
  LEFT JOIN field_props fp ON fp.ident = f.ident AND fp.prop = gp.prop
),
concept_diffs AS (
  SELECT
    'concept' AS kind,
    diff_key,
    prop,
    list(ident || '=' || norm_val ORDER BY ident) AS sig,
    '{' || string_agg(to_json(ident)::VARCHAR || ': ' || norm_val, ', ' ORDER BY ident) || '}' AS values_json,
    list(DISTINCT package) AS pkgs
  FROM concept_grid
  GROUP BY diff_key, prop
  HAVING count(DISTINCT norm_val) > 1
),
name_groups AS (
  SELECT field_name
  FROM fields
  GROUP BY field_name
  HAVING count(DISTINCT package) > 1
),
name_diffs AS (
  SELECT
    'field' AS kind,
    f.field_name AS diff_key,
    'x-finetype-label' AS prop,
    list(f.ident || '=' || CASE WHEN f.label IS NULL THEN 'null' ELSE to_json(f.label)::VARCHAR END ORDER BY f.ident) AS sig,
    '{' || string_agg(
      to_json(f.ident)::VARCHAR || ': ' || CASE WHEN f.label IS NULL THEN 'null' ELSE to_json(f.label)::VARCHAR END,
      ', ' ORDER BY f.ident
    ) || '}' AS values_json,
    list(DISTINCT f.package) AS pkgs
  FROM fields f
  JOIN name_groups g ON g.field_name = f.field_name
  GROUP BY f.field_name
  HAVING count(DISTINCT CASE WHEN f.label IS NULL THEN 'null' ELSE to_json(f.label)::VARCHAR END) > 1
),
all_diffs AS (
  SELECT * FROM concept_diffs
  UNION ALL
  SELECT * FROM name_diffs
),
involving_diffs AS (
  SELECT d.*
  FROM all_diffs d
  WHERE EXISTS (
    SELECT 1 FROM contract_label_involving i WHERE list_contains(d.pkgs, i.package)
  )
),
ag_doc AS (
  SELECT raw::JSON AS doc
  FROM contract_label_agreement
  WHERE json_valid(raw) AND json_type(raw::JSON) = 'OBJECT'
    AND json_type(json_extract(raw::JSON, '$.reasons')) = 'ARRAY'
),
reason_entries AS (
  SELECT
    r.idx AS reason_idx,
    CASE WHEN list_contains(json_keys(r.entry), 'concept') THEN 'concept' ELSE 'field' END AS kind,
    trim(
      CASE
        WHEN list_contains(json_keys(r.entry), 'concept') THEN json_extract_string(r.entry, '$.concept')
        ELSE json_extract_string(r.entry, '$.field')
      END,
      ' ' || chr(9) || chr(10) || chr(13)
    ) AS r_key,
    trim(json_extract_string(r.entry, '$.property'), ' ' || chr(9) || chr(10) || chr(13)) AS prop,
    json_extract(r.entry, '$.values') AS vals
  FROM ag_doc a,
       unnest(from_json(json_extract(a.doc, '$.reasons'), '["JSON"]')) WITH ORDINALITY AS r(entry, idx)
  WHERE json_type(r.entry) = 'OBJECT'
    AND json_type(json_extract(r.entry, '$.values')) = 'OBJECT'
),
reason_kv AS (
  SELECT
    re.reason_idx,
    re.kind,
    re.r_key,
    re.prop,
    k.ident,
    split_part(k.ident, '.', 1) AS pkg,
    CASE
      WHEN json_extract(re.vals, '$."' || replace(replace(k.ident, '\', '\\'), '"', '\"') || '"') IS NULL THEN 'null'
      WHEN json_type(json_extract(re.vals, '$."' || replace(replace(k.ident, '\', '\\'), '"', '\"') || '"')) = 'DOUBLE'
           AND json_extract(re.vals, '$."' || replace(replace(k.ident, '\', '\\'), '"', '\"') || '"')::DOUBLE
               = trunc(json_extract(re.vals, '$."' || replace(replace(k.ident, '\', '\\'), '"', '\"') || '"')::DOUBLE)
           AND abs(json_extract(re.vals, '$."' || replace(replace(k.ident, '\', '\\'), '"', '\"') || '"')::DOUBLE) < 9007199254740992
        THEN (json_extract(re.vals, '$."' || replace(replace(k.ident, '\', '\\'), '"', '\"') || '"')::BIGINT)::VARCHAR
      ELSE json(json_extract(re.vals, '$."' || replace(replace(k.ident, '\', '\\'), '"', '\"') || '"'))::VARCHAR
    END AS norm_val
  FROM reason_entries re,
       unnest(json_keys(re.vals)) AS k(ident)
),
reasons_compiled AS (
  SELECT
    reason_idx,
    kind,
    r_key,
    prop,
    list(ident || '=' || norm_val ORDER BY ident) AS full_sig,
    list(ident || '=' || norm_val ORDER BY ident)
      FILTER (WHERE pkg IN (SELECT package FROM present_pkgs)) AS present_sig,
    bool_or(pkg NOT IN (SELECT package FROM present_pkgs)) AS has_absent_pkg
  FROM reason_kv
  GROUP BY reason_idx, kind, r_key, prop
)
SELECT
  d.kind,
  d.diff_key AS key,
  d.prop AS property,
  d.values_json AS values
FROM involving_diffs d
WHERE NOT EXISTS (
  SELECT 1
  FROM reasons_compiled r
  WHERE r.kind = d.kind
    AND r.r_key = d.diff_key
    AND r.prop = d.prop
    AND (
      r.full_sig = d.sig
      OR (r.has_absent_pkg AND r.present_sig = d.sig)
    )
)
ORDER BY d.kind, d.diff_key, d.prop;
