-- Each Protocol manifest the registry points to exists and declares `name:` equal to
-- the name part of its dataset address (or, for a multi-table Protocol, one of its table
-- names or their shared namespace).
WITH valid_doc AS (
  SELECT raw::JSON AS doc
  FROM repo_registry
  WHERE json_valid(raw) AND json_type(raw::JSON) = 'OBJECT'
),
registry_protocols AS (
  SELECT
    json_extract_string(e.entry, '$.protocol') AS protocol,
    json_extract_string(e.entry, '$.schema') AS schema_name,
    json_extract_string(e.entry, '$.name') AS table_name
  FROM valid_doc,
       unnest(from_json(json_extract(doc, '$.datasets'), '["JSON"]')) AS e(entry)
  WHERE json_type(json_extract(doc, '$.datasets')) = 'ARRAY'
    AND json_type(json_extract(e.entry, '$.protocol')) = 'VARCHAR'
    AND json_extract_string(e.entry, '$.protocol') <> ''
),
grouped AS (
  SELECT
    protocol,
    count(*) AS table_count,
    list(DISTINCT table_name ORDER BY table_name) AS names,
    list(DISTINCT schema_name ORDER BY schema_name) AS namespaces
  FROM registry_protocols
  GROUP BY protocol
),
joined AS (
  SELECT
    g.protocol,
    g.table_count,
    g.names,
    g.namespaces,
    m.content,
    regexp_extract(m.content, '(?m)^name:[ \t]*[''"]?([^''"\s#]+)', 1) AS manifest_name
  FROM grouped g
  LEFT JOIN repo_protocol_manifests m ON m.rel_path = g.protocol
)
SELECT
  protocol AS subject,
  CASE
    WHEN content IS NULL
      THEN protocol || ': the registry points to a manifest that does not exist'
    WHEN manifest_name IS NULL OR manifest_name = ''
      THEN protocol || ': declares no `name:`'
    ELSE protocol || ': `name: ' || manifest_name || '` is not its address''s name (' || array_to_string(names, ' or ') || ')'
  END AS detail
FROM joined
WHERE content IS NULL
   OR manifest_name IS NULL
   OR manifest_name = ''
   OR NOT (
     list_contains(names, manifest_name)
     OR (table_count > 1 AND len(namespaces) = 1 AND namespaces[1] = manifest_name)
   )
ORDER BY protocol;
