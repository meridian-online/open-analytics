-- Label agreement input guard:
-- Every package descriptor must be a valid JSON object with a non-empty `resources` list,
-- each resource carrying a non-empty `name` and non-empty `schema.fields`, each field
-- carrying a non-empty `name` unique across the package's resources and an object
-- `constraints` (when present). `label-agreement.json` must be a valid JSON object
-- whose `reasons` and optional `corrections` follow the pinned schema (no index-form
-- pointers).
WITH pkg_empty AS (
  SELECT '(packages)' AS loc, 'no package descriptors supplied to label agreement' AS detail
  WHERE NOT EXISTS (SELECT 1 FROM contract_label_packages)
),
pkg_parsed AS (
  SELECT
    package,
    json_valid(raw) AS is_valid,
    CASE WHEN json_valid(raw) THEN raw::JSON ELSE NULL END AS doc
  FROM contract_label_packages
),
pkg_doc_err AS (
  SELECT package AS loc, 'descriptor is not a valid JSON object' AS detail
  FROM pkg_parsed
  WHERE NOT is_valid OR json_type(doc) IS DISTINCT FROM 'OBJECT'
),
pkg_res_missing AS (
  SELECT package AS loc, 'descriptor declares no non-empty resources list' AS detail
  FROM pkg_parsed
  WHERE is_valid AND json_type(doc) = 'OBJECT'
    AND (
      json_type(json_extract(doc, '$.resources')) IS DISTINCT FROM 'ARRAY'
      OR json_array_length(json_extract(doc, '$.resources')) = 0
    )
),
resources AS (
  SELECT
    p.package,
    r.idx AS res_idx,
    r.res
  FROM pkg_parsed p,
       unnest(from_json(json_extract(p.doc, '$.resources'), '["JSON"]')) WITH ORDINALITY AS r(res, idx)
  WHERE p.is_valid AND json_type(p.doc) = 'OBJECT'
    AND json_type(json_extract(p.doc, '$.resources')) = 'ARRAY'
    AND json_array_length(json_extract(p.doc, '$.resources')) > 0
),
res_err AS (
  SELECT
    package || '.resources[' || (res_idx - 1) || ']' AS loc,
    CASE
      WHEN json_type(res) IS DISTINCT FROM 'OBJECT' THEN 'resource is not a JSON object'
      WHEN json_type(json_extract(res, '$.name')) IS DISTINCT FROM 'VARCHAR'
        OR trim(json_extract_string(res, '$.name'), ' ' || chr(9) || chr(10) || chr(13)) = ''
        THEN 'resource declares no non-empty name'
      WHEN json_type(json_extract(res, '$.schema')) IS DISTINCT FROM 'OBJECT'
        OR json_type(json_extract(res, '$.schema.fields')) IS DISTINCT FROM 'ARRAY'
        OR json_array_length(json_extract(res, '$.schema.fields')) = 0
        THEN 'resource declares no non-empty schema.fields list'
    END AS detail
  FROM resources
  WHERE json_type(res) IS DISTINCT FROM 'OBJECT'
     OR json_type(json_extract(res, '$.name')) IS DISTINCT FROM 'VARCHAR'
     OR trim(json_extract_string(res, '$.name'), ' ' || chr(9) || chr(10) || chr(13)) = ''
     OR json_type(json_extract(res, '$.schema')) IS DISTINCT FROM 'OBJECT'
     OR json_type(json_extract(res, '$.schema.fields')) IS DISTINCT FROM 'ARRAY'
     OR json_array_length(json_extract(res, '$.schema.fields')) = 0
),
fields AS (
  SELECT
    r.package,
    trim(json_extract_string(r.res, '$.name'), ' ' || chr(9) || chr(10) || chr(13)) AS res_name,
    f.idx AS field_idx,
    f.fld
  FROM resources r,
       unnest(from_json(json_extract(r.res, '$.schema.fields'), '["JSON"]')) WITH ORDINALITY AS f(fld, idx)
  WHERE json_type(r.res) = 'OBJECT'
    AND json_type(json_extract(r.res, '$.name')) = 'VARCHAR'
    AND trim(json_extract_string(r.res, '$.name'), ' ' || chr(9) || chr(10) || chr(13)) <> ''
    AND json_type(json_extract(r.res, '$.schema')) = 'OBJECT'
    AND json_type(json_extract(r.res, '$.schema.fields')) = 'ARRAY'
    AND json_array_length(json_extract(r.res, '$.schema.fields')) > 0
),
field_err AS (
  SELECT
    package || '.' || res_name || '.fields[' || (field_idx - 1) || ']' AS loc,
    CASE
      WHEN json_type(fld) IS DISTINCT FROM 'OBJECT' THEN 'field is not a JSON object'
      WHEN json_type(json_extract(fld, '$.name')) IS DISTINCT FROM 'VARCHAR'
        OR trim(json_extract_string(fld, '$.name'), ' ' || chr(9) || chr(10) || chr(13)) = ''
        THEN 'field declares no non-empty name'
      ELSE 'field constraints is not a JSON object'
    END AS detail
  FROM fields
  WHERE json_type(fld) IS DISTINCT FROM 'OBJECT'
     OR json_type(json_extract(fld, '$.name')) IS DISTINCT FROM 'VARCHAR'
     OR trim(json_extract_string(fld, '$.name'), ' ' || chr(9) || chr(10) || chr(13)) = ''
     OR (
       json_extract(fld, '$.constraints') IS NOT NULL
       AND json_type(json_extract(fld, '$.constraints')) NOT IN ('OBJECT', 'NULL')
     )
),
dup_fields AS (
  SELECT
    package || '.' || trim(json_extract_string(fld, '$.name'), ' ' || chr(9) || chr(10) || chr(13)) AS loc,
    'package declares duplicate field name across its resources' AS detail
  FROM fields
  WHERE json_type(fld) = 'OBJECT'
    AND json_type(json_extract(fld, '$.name')) = 'VARCHAR'
    AND trim(json_extract_string(fld, '$.name'), ' ' || chr(9) || chr(10) || chr(13)) <> ''
  GROUP BY package, trim(json_extract_string(fld, '$.name'), ' ' || chr(9) || chr(10) || chr(13))
  HAVING count(*) > 1
),
-- Agreement document validation
ag_count_err AS (
  SELECT 'label-agreement.json' AS loc,
         'expected one label-agreement document, got ' || count(*) AS detail
  FROM contract_label_agreement
  HAVING count(*) <> 1
),
ag_parsed AS (
  SELECT
    json_valid(raw) AS is_valid,
    CASE WHEN json_valid(raw) THEN raw::JSON ELSE NULL END AS doc
  FROM contract_label_agreement
),
ag_root_err AS (
  SELECT 'label-agreement.json' AS loc,
         CASE
           WHEN NOT is_valid OR json_type(doc) IS DISTINCT FROM 'OBJECT'
             THEN 'label-agreement.json is not a valid JSON object'
           WHEN len(json_keys(doc)) > 0 AND json_type(json_extract(doc, '$.reasons')) IS DISTINCT FROM 'ARRAY'
             THEN 'label-agreement.json declares no reasons list'
           WHEN json_extract(doc, '$.corrections') IS NOT NULL
                AND json_type(json_extract(doc, '$.corrections')) IS DISTINCT FROM 'ARRAY'
             THEN 'label-agreement.json corrections is not a list'
         END AS detail
  FROM ag_parsed
  WHERE NOT is_valid
     OR json_type(doc) IS DISTINCT FROM 'OBJECT'
     OR (len(json_keys(doc)) > 0 AND json_type(json_extract(doc, '$.reasons')) IS DISTINCT FROM 'ARRAY')
     OR (json_extract(doc, '$.corrections') IS NOT NULL
         AND json_type(json_extract(doc, '$.corrections')) IS DISTINCT FROM 'ARRAY')
),
reasons AS (
  SELECT
    r.idx AS reason_idx,
    r.entry
  FROM ag_parsed a,
       unnest(from_json(json_extract(a.doc, '$.reasons'), '["JSON"]')) WITH ORDINALITY AS r(entry, idx)
  WHERE a.is_valid AND json_type(a.doc) = 'OBJECT'
    AND json_type(json_extract(a.doc, '$.reasons')) = 'ARRAY'
),
reason_err AS (
  SELECT
    'label-agreement.json reasons[' || (reason_idx - 1) || ']' AS loc,
    CASE
      WHEN json_type(entry) IS DISTINCT FROM 'OBJECT' THEN 'reason entry is not an object'
      WHEN (list_contains(json_keys(entry), 'concept')::INTEGER + list_contains(json_keys(entry), 'field')::INTEGER) <> 1
        THEN 'must declare exactly one of concept or field'
      WHEN list_contains(json_keys(entry), 'concept')
        AND (json_type(json_extract(entry, '$.concept')) IS DISTINCT FROM 'VARCHAR'
             OR trim(json_extract_string(entry, '$.concept'), ' ' || chr(9) || chr(10) || chr(13)) = '')
        THEN 'concept is not a non-empty string'
      WHEN list_contains(json_keys(entry), 'field')
        AND (json_type(json_extract(entry, '$.field')) IS DISTINCT FROM 'VARCHAR'
             OR trim(json_extract_string(entry, '$.field'), ' ' || chr(9) || chr(10) || chr(13)) = '')
        THEN 'field is not a non-empty string'
      WHEN json_type(json_extract(entry, '$.property')) IS DISTINCT FROM 'VARCHAR'
        OR trim(json_extract_string(entry, '$.property'), ' ' || chr(9) || chr(10) || chr(13)) = ''
        THEN 'property is not a non-empty string'
      WHEN json_type(json_extract(entry, '$.values')) IS DISTINCT FROM 'OBJECT'
        OR len(json_keys(json_extract(entry, '$.values'))) < 2
        THEN 'values must be an object naming at least two <package>.<field> identifiers'
      WHEN json_type(json_extract(entry, '$.reason')) IS DISTINCT FROM 'VARCHAR'
        OR trim(json_extract_string(entry, '$.reason'), ' ' || chr(9) || chr(10) || chr(13)) = ''
        THEN 'carries no non-empty reason'
    END AS detail
  FROM reasons
  WHERE json_type(entry) IS DISTINCT FROM 'OBJECT'
     OR (list_contains(json_keys(entry), 'concept')::INTEGER + list_contains(json_keys(entry), 'field')::INTEGER) <> 1
     OR (list_contains(json_keys(entry), 'concept')
         AND (json_type(json_extract(entry, '$.concept')) IS DISTINCT FROM 'VARCHAR'
              OR trim(json_extract_string(entry, '$.concept'), ' ' || chr(9) || chr(10) || chr(13)) = ''))
     OR (list_contains(json_keys(entry), 'field')
         AND (json_type(json_extract(entry, '$.field')) IS DISTINCT FROM 'VARCHAR'
              OR trim(json_extract_string(entry, '$.field'), ' ' || chr(9) || chr(10) || chr(13)) = ''))
     OR json_type(json_extract(entry, '$.property')) IS DISTINCT FROM 'VARCHAR'
     OR trim(json_extract_string(entry, '$.property'), ' ' || chr(9) || chr(10) || chr(13)) = ''
     OR json_type(json_extract(entry, '$.values')) IS DISTINCT FROM 'OBJECT'
     OR len(json_keys(json_extract(entry, '$.values'))) < 2
     OR json_type(json_extract(entry, '$.reason')) IS DISTINCT FROM 'VARCHAR'
     OR trim(json_extract_string(entry, '$.reason'), ' ' || chr(9) || chr(10) || chr(13)) = ''
),
corrections AS (
  SELECT
    c.idx AS corr_idx,
    c.entry
  FROM ag_parsed a,
       unnest(from_json(json_extract(a.doc, '$.corrections'), '["JSON"]')) WITH ORDINALITY AS c(entry, idx)
  WHERE a.is_valid AND json_type(a.doc) = 'OBJECT'
    AND json_type(json_extract(a.doc, '$.corrections')) = 'ARRAY'
),
corr_checked AS (
  SELECT
    corr_idx,
    entry,
    json_type(entry) = 'OBJECT' AS is_obj,
    CASE WHEN json_type(entry) = 'OBJECT' THEN json_keys(entry) ELSE [] END AS ks,
    CASE WHEN json_type(entry) = 'OBJECT' AND json_type(json_extract(entry, '$.pointer')) = 'VARCHAR'
      THEN json_extract_string(entry, '$.pointer') ELSE NULL END AS ptr,
    CASE WHEN json_type(entry) = 'OBJECT' AND json_type(json_extract(entry, '$.verdict')) = 'VARCHAR'
      THEN json_extract_string(entry, '$.verdict') ELSE NULL END AS verdict,
    CASE
      WHEN json_type(entry) = 'OBJECT' AND list_contains(json_keys(entry), 'declares') THEN
        CASE
          WHEN json_type(json_extract(entry, '$.declares')) = 'DOUBLE'
               AND json_extract(entry, '$.declares')::DOUBLE = trunc(json_extract(entry, '$.declares')::DOUBLE)
               AND abs(json_extract(entry, '$.declares')::DOUBLE) < 9007199254740992
            THEN (json_extract(entry, '$.declares')::BIGINT)::VARCHAR
          ELSE json(json_extract(entry, '$.declares'))::VARCHAR
        END
      ELSE NULL
    END AS norm_declares,
    CASE
      WHEN json_type(entry) = 'OBJECT' AND list_contains(json_keys(entry), 'becomes') THEN
        CASE
          WHEN json_type(json_extract(entry, '$.becomes')) = 'DOUBLE'
               AND json_extract(entry, '$.becomes')::DOUBLE = trunc(json_extract(entry, '$.becomes')::DOUBLE)
               AND abs(json_extract(entry, '$.becomes')::DOUBLE) < 9007199254740992
            THEN (json_extract(entry, '$.becomes')::BIGINT)::VARCHAR
          ELSE json(json_extract(entry, '$.becomes'))::VARCHAR
        END
      ELSE NULL
    END AS norm_becomes
  FROM corrections
),
corr_bad_pointer AS (
  SELECT DISTINCT corr_idx
  FROM corr_checked,
       unnest(string_split(ptr, '.')) AS s(part)
  WHERE is_obj AND ptr IS NOT NULL
    AND (
      trim(ptr, ' ' || chr(9) || chr(10) || chr(13)) = ''
      OR NOT regexp_full_match(s.part, '[^.\[\]]+(?:\[name=[^.\[\]]+\])?')
    )
),
corr_err AS (
  SELECT
    'label-agreement.json corrections[' || (c.corr_idx - 1) || ']' AS loc,
    CASE
      WHEN NOT c.is_obj THEN 'correction entry is not an object'
      WHEN json_type(json_extract(c.entry, '$.package')) IS DISTINCT FROM 'VARCHAR'
        OR trim(json_extract_string(c.entry, '$.package'), ' ' || chr(9) || chr(10) || chr(13)) = ''
        THEN 'package is not a non-empty string'
      WHEN c.ptr IS NULL OR EXISTS (SELECT 1 FROM corr_bad_pointer bp WHERE bp.corr_idx = c.corr_idx)
        THEN 'pointer is missing or not dot-separated key / key[name=value] steps (no index form)'
      WHEN c.verdict NOT IN ('wrong', 'right') OR c.verdict IS NULL
        THEN 'verdict must be wrong or right'
      WHEN (list_contains(c.ks, 'declares')::INTEGER + list_contains(c.ks, 'declares_contains')::INTEGER) <> 1
        THEN 'must declare exactly one of declares or declares_contains'
      WHEN list_contains(c.ks, 'declares_contains')
        AND (json_type(json_extract(c.entry, '$.declares_contains')) IS DISTINCT FROM 'VARCHAR'
             OR trim(json_extract_string(c.entry, '$.declares_contains'), ' ' || chr(9) || chr(10) || chr(13)) = '')
        THEN 'declares_contains is not a non-empty string'
      WHEN c.verdict = 'wrong' AND NOT list_contains(c.ks, 'declares_contains')
        AND NOT list_contains(c.ks, 'becomes')
        THEN 'verdict wrong without declares_contains must name becomes'
      WHEN c.verdict = 'wrong' AND NOT list_contains(c.ks, 'declares_contains')
        AND c.norm_becomes = c.norm_declares
        THEN 'becomes equals the already-declared value'
      WHEN (c.verdict = 'right' OR list_contains(c.ks, 'declares_contains'))
        AND list_contains(c.ks, 'becomes')
        THEN 'must not name becomes with verdict right or declares_contains'
      WHEN c.verdict = 'right'
        AND (json_type(json_extract(c.entry, '$.disagrees')) IS DISTINCT FROM 'VARCHAR'
             OR trim(json_extract_string(c.entry, '$.disagrees'), ' ' || chr(9) || chr(10) || chr(13)) = '')
        THEN 'verdict right must name disagrees'
      WHEN c.verdict = 'wrong'
        AND json_extract(c.entry, '$.disagrees') IS NOT NULL
        AND NOT (json_type(json_extract(c.entry, '$.disagrees')) = 'VARCHAR'
                 AND json_extract_string(c.entry, '$.disagrees') = '')
        THEN 'verdict wrong must not name disagrees'
      WHEN json_type(json_extract(c.entry, '$.blocked_on')) IS DISTINCT FROM 'VARCHAR'
        OR trim(json_extract_string(c.entry, '$.blocked_on'), ' ' || chr(9) || chr(10) || chr(13)) = ''
        THEN 'carries no non-empty blocked_on'
      WHEN json_type(json_extract(c.entry, '$.reason')) IS DISTINCT FROM 'VARCHAR'
        OR trim(json_extract_string(c.entry, '$.reason'), ' ' || chr(9) || chr(10) || chr(13)) = ''
        THEN 'carries no non-empty reason'
    END AS detail
  FROM corr_checked c
  WHERE NOT c.is_obj
     OR json_type(json_extract(c.entry, '$.package')) IS DISTINCT FROM 'VARCHAR'
     OR trim(json_extract_string(c.entry, '$.package'), ' ' || chr(9) || chr(10) || chr(13)) = ''
     OR c.ptr IS NULL
     OR EXISTS (SELECT 1 FROM corr_bad_pointer bp WHERE bp.corr_idx = c.corr_idx)
     OR c.verdict NOT IN ('wrong', 'right') OR c.verdict IS NULL
     OR (list_contains(c.ks, 'declares')::INTEGER + list_contains(c.ks, 'declares_contains')::INTEGER) <> 1
     OR (list_contains(c.ks, 'declares_contains')
         AND (json_type(json_extract(c.entry, '$.declares_contains')) IS DISTINCT FROM 'VARCHAR'
              OR trim(json_extract_string(c.entry, '$.declares_contains'), ' ' || chr(9) || chr(10) || chr(13)) = ''))
     OR (c.verdict = 'wrong' AND NOT list_contains(c.ks, 'declares_contains') AND NOT list_contains(c.ks, 'becomes'))
     OR (c.verdict = 'wrong' AND NOT list_contains(c.ks, 'declares_contains') AND c.norm_becomes = c.norm_declares)
     OR ((c.verdict = 'right' OR list_contains(c.ks, 'declares_contains')) AND list_contains(c.ks, 'becomes'))
     OR (c.verdict = 'right'
         AND (json_type(json_extract(c.entry, '$.disagrees')) IS DISTINCT FROM 'VARCHAR'
              OR trim(json_extract_string(c.entry, '$.disagrees'), ' ' || chr(9) || chr(10) || chr(13)) = ''))
     OR (c.verdict = 'wrong'
         AND json_extract(c.entry, '$.disagrees') IS NOT NULL
         AND NOT (json_type(json_extract(c.entry, '$.disagrees')) = 'VARCHAR'
                  AND json_extract_string(c.entry, '$.disagrees') = ''))
     OR json_type(json_extract(c.entry, '$.blocked_on')) IS DISTINCT FROM 'VARCHAR'
     OR trim(json_extract_string(c.entry, '$.blocked_on'), ' ' || chr(9) || chr(10) || chr(13)) = ''
     OR json_type(json_extract(c.entry, '$.reason')) IS DISTINCT FROM 'VARCHAR'
     OR trim(json_extract_string(c.entry, '$.reason'), ' ' || chr(9) || chr(10) || chr(13)) = ''
)
SELECT loc, detail FROM pkg_empty
UNION ALL
SELECT loc, detail FROM pkg_doc_err
UNION ALL
SELECT loc, detail FROM pkg_res_missing
UNION ALL
SELECT loc, detail FROM res_err
UNION ALL
SELECT loc, detail FROM field_err
UNION ALL
SELECT loc, detail FROM dup_fields
UNION ALL
SELECT loc, detail FROM ag_count_err
UNION ALL
SELECT loc, detail FROM ag_root_err
UNION ALL
SELECT loc, detail FROM reason_err
UNION ALL
SELECT loc, detail FROM corr_err
ORDER BY loc;
