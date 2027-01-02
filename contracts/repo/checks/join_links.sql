-- Each declared join (`x-joins` in `datasets/*/*overrides.json`) points to the website
-- address of a published table, names its resource, and names columns declared in both
-- tables' overrides files.
WITH all_overrides AS (
  SELECT
    rel_path,
    raw,
    json_valid(raw) AS is_valid,
    CASE WHEN json_valid(raw) THEN raw::JSON ELSE NULL END AS doc
  FROM repo_overrides
),
bad_override_json AS (
  SELECT
    rel_path AS subject,
    rel_path || ': overrides file is not a valid JSON object' AS detail
  FROM all_overrides
  WHERE NOT is_valid OR json_type(doc) IS DISTINCT FROM 'OBJECT'
),
bad_x_joins_shape AS (
  SELECT
    rel_path AS subject,
    rel_path || ': `x-joins` must be an object with a `joins` array' AS detail
  FROM all_overrides
  WHERE is_valid
    AND json_type(doc) = 'OBJECT'
    AND json_exists(doc, '$."x-joins"')
    AND json_type(json_extract(doc, '$."x-joins"')) <> 'NULL'
    AND (
      json_type(json_extract(doc, '$."x-joins"')) IS DISTINCT FROM 'OBJECT'
      OR NOT json_exists(doc, '$."x-joins".joins')
      OR json_type(json_extract(doc, '$."x-joins".joins')) IS DISTINCT FROM 'ARRAY'
    )
),
dataset_overrides AS (
  SELECT rel_path, raw, is_valid, doc
  FROM all_overrides
  WHERE starts_with(rel_path, 'datasets/')
),
published_tables AS (
  SELECT DISTINCT
    regexp_extract(m.rel_path, '^datasets/([^/]+)/arcform\.yaml$', 1) AS folder,
    tbl AS table_name
  FROM repo_protocol_manifests m,
       unnest(regexp_extract_all(m.content, '(?m)^[ \t]+- table: (\S+)[ \t]*$', 1)) AS u(tbl)
  WHERE starts_with(m.rel_path, 'datasets/')
),
folder_counts AS (
  SELECT folder, count(*) AS table_count
  FROM published_tables
  GROUP BY folder
),
table_owners AS (
  SELECT
    pt.table_name,
    pt.folder,
    fc.table_count > 1 AS is_multi
  FROM published_tables pt
  JOIN folder_counts fc ON fc.folder = pt.folder
),
joins AS (
  SELECT
    o.rel_path AS own_rel,
    j.idx AS join_idx,
    o.doc AS own_doc,
    j.item AS join_obj,
    o.rel_path || ' join ''' || coalesce(json_extract_string(j.item, '$.name'), 'None') || '''' AS label,
    json_extract(j.item, '$.fields') AS local_fields_json,
    json_extract(j.item, '$.where') AS where_json,
    json_extract_string(j.item, '$.package') AS package_url,
    json_extract(j.item, '$.reference') AS ref_json,
    json_extract_string(j.item, '$.reference.resource') AS ref_resource,
    json_extract(j.item, '$.reference.fields') AS ref_fields_json
  FROM dataset_overrides o,
       unnest(from_json(json_extract(o.doc, '$."x-joins".joins'), '["JSON"]')) WITH ORDINALITY AS j(item, idx)
  WHERE o.is_valid
    AND json_type(o.doc) = 'OBJECT'
    AND json_type(json_extract(o.doc, '$."x-joins".joins')) = 'ARRAY'
),
no_joins_err AS (
  SELECT '(joins)' AS subject, 'no shipped overrides declare a join' AS detail
  WHERE NOT EXISTS (SELECT 1 FROM joins)
),
own_field_keys AS (
  SELECT
    o.rel_path,
    k AS col
  FROM dataset_overrides o,
       unnest(json_keys(json_extract(o.doc, '$.fields'))) AS t(k)
  WHERE o.is_valid
    AND json_type(o.doc) = 'OBJECT'
    AND json_type(json_extract(o.doc, '$.fields')) = 'OBJECT'
),
local_cols_parsed AS (
  SELECT
    j.own_rel,
    j.join_idx,
    j.label,
    CASE
      WHEN json_type(j.local_fields_json) = 'VARCHAR'
        AND json_extract_string(j.local_fields_json, '$') <> ''
        THEN [json_extract_string(j.local_fields_json, '$')]
      WHEN json_type(j.local_fields_json) = 'ARRAY'
        AND json_array_length(j.local_fields_json) > 0
        AND NOT EXISTS (
          SELECT 1
          FROM unnest(from_json(j.local_fields_json, '["JSON"]')) AS x(el)
          WHERE json_type(el) IS DISTINCT FROM 'VARCHAR' OR json_extract_string(el, '$') = ''
        )
        THEN from_json(j.local_fields_json, '["VARCHAR"]')
      ELSE NULL
    END AS local_cols
  FROM joins j
),
bad_local_fields_shape AS (
  SELECT label AS subject, label || ': declares no `fields`' AS detail
  FROM local_cols_parsed
  WHERE local_cols IS NULL
),
missing_local_cols AS (
  SELECT
    p.label AS subject,
    p.label || ': field ''' || c.col || ''' is not in ' || p.own_rel || '''s `fields`' AS detail
  FROM local_cols_parsed p,
       unnest(p.local_cols) AS c(col)
  WHERE p.local_cols IS NOT NULL
    AND NOT EXISTS (
      SELECT 1 FROM own_field_keys k WHERE k.rel_path = p.own_rel AND k.col = c.col
    )
),
where_errs AS (
  SELECT
    j.label AS subject,
    CASE
      WHEN json_type(j.where_json) IS DISTINCT FROM 'OBJECT'
        OR json_type(json_extract(j.where_json, '$.field')) IS DISTINCT FROM 'VARCHAR'
        OR json_extract_string(j.where_json, '$.field') = ''
        THEN j.label || ': `where` names no `field`'
      ELSE j.label || ': where.field ''' || json_extract_string(j.where_json, '$.field') || ''' is not in ' || j.own_rel || '''s `fields`'
    END AS detail
  FROM joins j
  WHERE j.where_json IS NOT NULL AND json_type(j.where_json) <> 'NULL'
    AND (
      json_type(j.where_json) IS DISTINCT FROM 'OBJECT'
      OR json_type(json_extract(j.where_json, '$.field')) IS DISTINCT FROM 'VARCHAR'
      OR json_extract_string(j.where_json, '$.field') = ''
      OR NOT EXISTS (
        SELECT 1 FROM own_field_keys k
        WHERE k.rel_path = j.own_rel AND k.col = json_extract_string(j.where_json, '$.field')
      )
    )
),
bad_package_link AS (
  SELECT
    label AS subject,
    label || ': package ' || coalesce('''' || package_url || '''', 'NULL') || ' is not a site descriptor address' AS detail
  FROM joins
  WHERE package_url IS NULL
     OR NOT regexp_matches(package_url, '^https://meridian\.online/datasets/([a-z][a-z0-9_]*)/([a-z][a-z0-9_]*)/datapackage\.json$')
),
linked_joins AS (
  SELECT
    j.own_rel,
    j.join_idx,
    j.label,
    p.local_cols,
    j.ref_resource,
    j.ref_fields_json,
    regexp_extract(j.package_url, '^https://meridian\.online/datasets/([a-z][a-z0-9_]*)/([a-z][a-z0-9_]*)/datapackage\.json$', 1) AS target_ns,
    regexp_extract(j.package_url, '^https://meridian\.online/datasets/([a-z][a-z0-9_]*)/([a-z][a-z0-9_]*)/datapackage\.json$', 2) AS target_name,
    regexp_extract(j.package_url, '^https://meridian\.online/datasets/([a-z][a-z0-9_]*)/([a-z][a-z0-9_]*)/datapackage\.json$', 1)
      || '.'
      || regexp_extract(j.package_url, '^https://meridian\.online/datasets/([a-z][a-z0-9_]*)/([a-z][a-z0-9_]*)/datapackage\.json$', 2) AS target_table
  FROM joins j
  JOIN local_cols_parsed p ON p.own_rel = j.own_rel AND p.join_idx = j.join_idx
  WHERE j.package_url IS NOT NULL
    AND regexp_matches(j.package_url, '^https://meridian\.online/datasets/([a-z][a-z0-9_]*)/([a-z][a-z0-9_]*)/datapackage\.json$')
),
unpublished_target AS (
  SELECT
    lj.label AS subject,
    lj.label || ': no Protocol publishes ' || lj.target_table AS detail
  FROM linked_joins lj
  WHERE NOT EXISTS (SELECT 1 FROM table_owners o WHERE o.table_name = lj.target_table)
),
owned_links AS (
  SELECT
    lj.*,
    o.folder AS target_folder,
    o.is_multi AS target_is_multi,
    CASE WHEN o.is_multi THEN lj.target_name ELSE o.folder END AS expected_resource,
    'datasets/' || o.folder || '/' || CASE WHEN o.is_multi THEN lj.target_name || '.overrides.json' ELSE 'descriptor.overrides.json' END AS target_rel
  FROM linked_joins lj
  JOIN table_owners o ON o.table_name = lj.target_table
),
bad_resource AS (
  SELECT
    label AS subject,
    label || ': links ' || target_table || ' but references resource ' || coalesce('''' || ref_resource || '''', 'NULL') AS detail
  FROM owned_links
  WHERE ref_resource IS DISTINCT FROM expected_resource
),
ref_cols_parsed AS (
  SELECT
    ol.*,
    CASE
      WHEN json_type(ol.ref_fields_json) = 'VARCHAR'
        AND json_extract_string(ol.ref_fields_json, '$') <> ''
        THEN [json_extract_string(ol.ref_fields_json, '$')]
      WHEN json_type(ol.ref_fields_json) = 'ARRAY'
        AND json_array_length(ol.ref_fields_json) > 0
        AND NOT EXISTS (
          SELECT 1
          FROM unnest(from_json(ol.ref_fields_json, '["JSON"]')) AS x(el)
          WHERE json_type(el) IS DISTINCT FROM 'VARCHAR' OR json_extract_string(el, '$') = ''
        )
        THEN from_json(ol.ref_fields_json, '["VARCHAR"]')
      ELSE NULL
    END AS ref_cols
  FROM owned_links ol
  WHERE ol.ref_resource = ol.expected_resource
),
bad_ref_fields_shape AS (
  SELECT label AS subject, label || ': `reference` declares no `fields`' AS detail
  FROM ref_cols_parsed
  WHERE ref_cols IS NULL
),
mismatched_arity AS (
  SELECT
    label AS subject,
    label || ': maps ' || len(local_cols) || ' field(s) onto ' || len(ref_cols) AS detail
  FROM ref_cols_parsed
  WHERE local_cols IS NOT NULL AND ref_cols IS NOT NULL
    AND len(local_cols) <> len(ref_cols)
),
missing_target_overrides AS (
  SELECT
    r.label AS subject,
    r.label || ': linked table ' || r.target_table || ' has no ' || r.target_rel AS detail
  FROM ref_cols_parsed r
  WHERE r.ref_cols IS NOT NULL
    AND NOT EXISTS (SELECT 1 FROM dataset_overrides o WHERE o.rel_path = r.target_rel)
),
missing_ref_cols AS (
  SELECT
    r.label AS subject,
    r.label || ': reference.fields ''' || c.col || ''' is not in ' || r.target_rel || '''s `fields`' AS detail
  FROM ref_cols_parsed r,
       unnest(r.ref_cols) AS c(col)
  WHERE r.ref_cols IS NOT NULL
    AND EXISTS (SELECT 1 FROM dataset_overrides o WHERE o.rel_path = r.target_rel)
    AND NOT EXISTS (
      SELECT 1 FROM own_field_keys k WHERE k.rel_path = r.target_rel AND k.col = c.col
    )
)
SELECT subject, detail FROM bad_override_json
UNION ALL SELECT subject, detail FROM bad_x_joins_shape
UNION ALL SELECT subject, detail FROM no_joins_err
UNION ALL SELECT subject, detail FROM bad_local_fields_shape
UNION ALL SELECT subject, detail FROM missing_local_cols
UNION ALL SELECT subject, detail FROM where_errs
UNION ALL SELECT subject, detail FROM bad_package_link
UNION ALL SELECT subject, detail FROM unpublished_target
UNION ALL SELECT subject, detail FROM bad_resource
UNION ALL SELECT subject, detail FROM bad_ref_fields_shape
UNION ALL SELECT subject, detail FROM mismatched_arity
UNION ALL SELECT subject, detail FROM missing_target_overrides
UNION ALL SELECT subject, detail FROM missing_ref_cols
ORDER BY subject, detail;
