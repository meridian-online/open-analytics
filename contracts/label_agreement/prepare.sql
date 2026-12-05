-- Shared views for ../../contracts/label_agreement/open_differences.sql and
-- ../../contracts/label_agreement/stale_reasons.sql.
-- Computes every concept difference (grouped by `x-finetype-label`, excluding NULL and
-- `unknown`) and field-name difference (grouped by field `name` across packages) from
-- `contract_label_packages`, plus every compiled reason from `contract_label_agreement`.
-- Malformed JSON is guarded so `inputs_valid.sql` reports input faults cleanly.

CREATE OR REPLACE VIEW contract_label_differences AS
WITH pkg_docs AS (
  SELECT package, raw::JSON AS doc
  FROM contract_label_packages
  WHERE json_valid(raw) AND json_type(raw::JSON) = 'OBJECT'
    AND json_type(json_extract(raw::JSON, '$.resources')) = 'ARRAY'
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
)
SELECT * FROM concept_diffs
UNION ALL
SELECT * FROM name_diffs;

CREATE OR REPLACE VIEW contract_label_reasons AS
WITH present_pkgs AS (
  SELECT DISTINCT package
  FROM contract_label_packages
  WHERE json_valid(raw) AND json_type(raw::JSON) = 'OBJECT'
    AND json_type(json_extract(raw::JSON, '$.resources')) = 'ARRAY'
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
)
SELECT
  reason_idx,
  kind,
  r_key,
  prop,
  list(ident || '=' || norm_val ORDER BY ident) AS full_sig,
  list(ident || '=' || norm_val ORDER BY ident)
    FILTER (WHERE pkg IN (SELECT package FROM present_pkgs)) AS present_sig,
  '{' || string_agg(to_json(ident)::VARCHAR || ': ' || norm_val, ', ' ORDER BY ident) || '}' AS values_json,
  list(DISTINCT pkg) AS pkgs,
  bool_or(pkg NOT IN (SELECT package FROM present_pkgs)) AS has_absent_pkg
FROM reason_kv
GROUP BY reason_idx, kind, r_key, prop;
