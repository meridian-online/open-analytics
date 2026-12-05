-- Label agreement stale-reason check (scoped to `contract_label_involving`):
-- Any reason in `label-agreement.json` naming a package in `contract_label_involving`
-- whose named packages are ALL present in `contract_label_packages` must match a current
-- difference at its exact pinned values (and each difference consumes at most one reason,
-- so a duplicate reason is stale too). Reasons naming an absent package are awaiting
-- that package's publish and are not judged stale here.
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
    list(ident || '=' || norm_val ORDER BY ident) AS sig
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
    list(f.ident || '=' || CASE WHEN f.label IS NULL THEN 'null' ELSE to_json(f.label)::VARCHAR END ORDER BY f.ident) AS sig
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
    '{' || string_agg(to_json(ident)::VARCHAR || ': ' || norm_val, ', ' ORDER BY ident) || '}' AS values_json,
    list(DISTINCT pkg) AS pkgs,
    bool_or(pkg NOT IN (SELECT package FROM present_pkgs)) AS has_absent_pkg
  FROM reason_kv
  GROUP BY reason_idx, kind, r_key, prop
),
matched AS (
  SELECT
    r.*,
    (d.diff_key IS NOT NULL) AS has_diff,
    row_number() OVER (
      PARTITION BY r.kind, r.r_key, r.prop, r.full_sig
      ORDER BY r.reason_idx
    ) AS dup_rank
  FROM reasons_compiled r
  LEFT JOIN all_diffs d
    ON d.kind = r.kind
   AND d.diff_key = r.r_key
   AND d.prop = r.prop
   AND d.sig = r.full_sig
)
SELECT
  reason_idx,
  kind,
  r_key AS key,
  prop AS property,
  values_json AS pinned_values
FROM matched
WHERE NOT has_absent_pkg
  AND EXISTS (
    SELECT 1 FROM contract_label_involving i WHERE list_contains(pkgs, i.package)
  )
  AND (NOT has_diff OR dup_rank > 1)
ORDER BY reason_idx;
