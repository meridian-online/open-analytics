-- Registry top-level structure, UID uniqueness, reserved-name rules, namespace rules,
-- and public-repository hygiene over `datasets/registry.json`.
WITH raw_row AS (
  SELECT raw FROM repo_registry
),
row_count_err AS (
  SELECT '(registry)' AS subject, 'expected exactly one registry document' AS detail
  WHERE (SELECT count(*) FROM raw_row) <> 1
),
parsed AS (
  SELECT
    raw,
    json_valid(raw) AS is_valid,
    CASE WHEN json_valid(raw) THEN raw::JSON ELSE NULL END AS doc
  FROM raw_row
  WHERE (SELECT count(*) FROM raw_row) = 1
),
parse_err AS (
  SELECT '(registry)' AS subject, 'registry is not a valid JSON object' AS detail
  FROM parsed
  WHERE NOT is_valid OR json_type(doc) IS DISTINCT FROM 'OBJECT'
),
valid_doc AS (
  SELECT raw, doc FROM parsed WHERE is_valid AND json_type(doc) = 'OBJECT'
),
missing_sections AS (
  SELECT 'namespaces' AS subject, '`namespaces` is missing or empty' AS detail
  FROM valid_doc
  WHERE json_type(json_extract(doc, '$.namespaces')) IS DISTINCT FROM 'OBJECT'
     OR len(json_keys(json_extract(doc, '$.namespaces'))) = 0
  UNION ALL
  SELECT 'reserved' AS subject, '`reserved` is missing or empty' AS detail
  FROM valid_doc
  WHERE json_type(json_extract(doc, '$.reserved')) IS DISTINCT FROM 'ARRAY'
     OR json_array_length(json_extract(doc, '$.reserved')) = 0
  UNION ALL
  SELECT 'datasets' AS subject, '`datasets` is missing or empty' AS detail
  FROM valid_doc
  WHERE json_type(json_extract(doc, '$.datasets')) IS DISTINCT FROM 'ARRAY'
     OR json_array_length(json_extract(doc, '$.datasets')) = 0
),
reserved_items AS (
  SELECT json_extract_string(item, '$') AS name
  FROM valid_doc,
       unnest(from_json(json_extract(doc, '$.reserved'), '["JSON"]')) AS t(item)
  WHERE json_type(json_extract(doc, '$.reserved')) = 'ARRAY'
),
dup_reserved AS (
  SELECT
    'reserved' AS subject,
    'reserved lists ''' || name || ''' more than once' AS detail
  FROM reserved_items
  WHERE name IS NOT NULL
  GROUP BY name
  HAVING count(*) > 1
),
schema_keys AS (
  SELECT k AS name
  FROM valid_doc,
       unnest(json_keys(json_extract(doc, '$.schemas'))) AS t(k)
  WHERE json_type(json_extract(doc, '$.schemas')) = 'OBJECT'
),
unreserved_schemas AS (
  SELECT
    'schemas.' || s.name AS subject,
    'schema ''' || s.name || ''' is not in `reserved`' AS detail
  FROM schema_keys s
  WHERE NOT EXISTS (SELECT 1 FROM reserved_items r WHERE r.name = s.name)
),
namespace_entries AS (
  SELECT
    k AS name,
    json_extract(json_extract(doc, '$.namespaces'), '$."' || k || '"') AS space
  FROM valid_doc,
       unnest(json_keys(json_extract(doc, '$.namespaces'))) AS t(k)
  WHERE json_type(json_extract(doc, '$.namespaces')) = 'OBJECT'
),
namespace_errs AS (
  SELECT
    'namespaces.' || n.name AS subject,
    'namespace ''' || n.name || ''' is not in `reserved`' AS detail
  FROM namespace_entries n
  WHERE NOT EXISTS (SELECT 1 FROM reserved_items r WHERE r.name = n.name)
  UNION ALL
  SELECT
    'namespaces.' || n.name AS subject,
    'namespace ''' || n.name || ''': kind ' || coalesce(json_extract_string(n.space, '$.kind'), 'NULL') || ' is not one of held, registered, library' AS detail
  FROM namespace_entries n
  WHERE json_type(n.space) IS DISTINCT FROM 'OBJECT'
     OR coalesce(json_extract_string(n.space, '$.kind'), '') NOT IN ('held', 'registered', 'library')
  UNION ALL
  SELECT
    'namespaces.' || n.name AS subject,
    'namespace ''' || n.name || ''': a held namespace carries `claimed`, true or false' AS detail
  FROM namespace_entries n
  WHERE json_type(n.space) = 'OBJECT'
    AND json_extract_string(n.space, '$.kind') = 'held'
    AND json_type(json_extract(n.space, '$.claimed')) IS DISTINCT FROM 'BOOLEAN'
  UNION ALL
  SELECT
    'namespaces.' || n.name AS subject,
    'namespace ''' || n.name || ''': a held namespace names its `issuer`' AS detail
  FROM namespace_entries n
  WHERE json_type(n.space) = 'OBJECT'
    AND json_extract_string(n.space, '$.kind') = 'held'
    AND (
      json_type(json_extract(n.space, '$.issuer')) IS DISTINCT FROM 'VARCHAR'
      OR trim(json_extract_string(n.space, '$.issuer')) = ''
    )
),
dataset_uids AS (
  SELECT json_extract_string(entry, '$.uid') AS uid
  FROM valid_doc,
       unnest(from_json(json_extract(doc, '$.datasets'), '["JSON"]')) AS t(entry)
  WHERE json_type(json_extract(doc, '$.datasets')) = 'ARRAY'
),
dup_uids AS (
  SELECT
    'uid:' || coalesce(uid, 'NULL') AS subject,
    'uid ' || coalesce(uid, 'NULL') || ' belongs to more than one entry' AS detail
  FROM dataset_uids
  GROUP BY uid
  HAVING count(*) > 1
),
-- Character classes keep private names and local paths out of this file as well.
leak_errs AS (
  SELECT
    '(registry)' AS subject,
    'the registry is public and names a private reference or local path' AS detail
  FROM valid_doc
  WHERE regexp_matches(raw, '(?i)bearin[g]|j6d[m]|kat[a]|/Volume[s]/|/User[s]/')
)
SELECT subject, detail FROM row_count_err
UNION ALL SELECT subject, detail FROM parse_err
UNION ALL SELECT subject, detail FROM missing_sections
UNION ALL SELECT subject, detail FROM dup_reserved
UNION ALL SELECT subject, detail FROM unreserved_schemas
UNION ALL SELECT subject, detail FROM namespace_errs
UNION ALL SELECT subject, detail FROM dup_uids
UNION ALL SELECT subject, detail FROM leak_errs
ORDER BY subject, detail;
