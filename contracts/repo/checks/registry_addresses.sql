-- Registry dataset address, namespace membership, uniqueness and alias rules.
WITH valid_doc AS (
  SELECT raw::JSON AS doc
  FROM repo_registry
  WHERE json_valid(raw) AND json_type(raw::JSON) = 'OBJECT'
),
namespaces AS (
  SELECT k AS name
  FROM valid_doc,
       unnest(json_keys(json_extract(doc, '$.namespaces'))) AS t(k)
  WHERE json_type(json_extract(doc, '$.namespaces')) = 'OBJECT'
),
schemas AS (
  SELECT k AS name
  FROM valid_doc,
       unnest(json_keys(json_extract(doc, '$.schemas'))) AS t(k)
  WHERE json_type(json_extract(doc, '$.schemas')) = 'OBJECT'
),
has_schemas AS (
  SELECT EXISTS (
    SELECT 1 FROM valid_doc WHERE json_type(json_extract(doc, '$.schemas')) = 'OBJECT'
  ) AS flag
),
reserved AS (
  SELECT json_extract_string(item, '$') AS name
  FROM valid_doc,
       unnest(from_json(json_extract(doc, '$.reserved'), '["JSON"]')) AS t(item)
  WHERE json_type(json_extract(doc, '$.reserved')) = 'ARRAY'
),
entries AS (
  SELECT
    e.idx AS idx,
    e.entry AS entry,
    coalesce(json_extract_string(e.entry, '$.schema'), 'None') || '.' || coalesce(json_extract_string(e.entry, '$.name'), 'None') AS label,
    json_exists(e.entry, '$.moves_to') AS has_moves_to,
    CASE
      WHEN json_exists(e.entry, '$.moves_to') THEN
        CASE WHEN json_type(json_extract(e.entry, '$.moves_to')) = 'VARCHAR'
          THEN json_extract_string(e.entry, '$.moves_to')
          ELSE NULL
        END
      WHEN json_type(json_extract(e.entry, '$.schema')) = 'VARCHAR'
        AND json_extract_string(e.entry, '$.schema') <> ''
        AND json_type(json_extract(e.entry, '$.name')) = 'VARCHAR'
        AND json_extract_string(e.entry, '$.name') <> ''
        THEN json_extract_string(e.entry, '$.schema') || '/' || json_extract_string(e.entry, '$.name')
      ELSE NULL
    END AS target,
    CASE
      WHEN json_exists(e.entry, '$.moves_to') THEN 'moves_to'
      ELSE 'address'
    END AS field_name
  FROM valid_doc,
       unnest(from_json(json_extract(doc, '$.datasets'), '["JSON"]')) WITH ORDINALITY AS e(entry, idx)
  WHERE json_type(json_extract(doc, '$.datasets')) = 'ARRAY'
),
missing_target AS (
  SELECT
    label AS subject,
    label || ': has no address (`moves_to`, or `schema` and `name`)' AS detail
  FROM entries
  WHERE NOT has_moves_to AND target IS NULL
),
bad_format AS (
  SELECT
    label AS subject,
    label || ': ' || field_name || ' ' || coalesce('''' || target || '''', 'NULL') || ' is not `<namespace>/<name>`' AS detail
  FROM entries
  WHERE (has_moves_to AND (target IS NULL OR NOT regexp_matches(target, '^[a-z][a-z0-9_]*/[a-z][a-z0-9_]*$')))
     OR (NOT has_moves_to AND target IS NOT NULL AND NOT regexp_matches(target, '^[a-z][a-z0-9_]*/[a-z][a-z0-9_]*$'))
),
well_formed AS (
  SELECT
    idx,
    entry,
    label,
    field_name,
    target,
    split_part(target, '/', 1) AS namespace
  FROM entries
  WHERE target IS NOT NULL
    AND regexp_matches(target, '^[a-z][a-z0-9_]*/[a-z][a-z0-9_]*$')
),
unlisted_namespace AS (
  SELECT
    w.label AS subject,
    w.label || ': ' || w.field_name || ' namespace ''' || w.namespace || ''' is not a key of `namespaces`' AS detail
  FROM well_formed w
  WHERE NOT EXISTS (SELECT 1 FROM namespaces n WHERE n.name = w.namespace)
),
dup_targets AS (
  SELECT target
  FROM well_formed
  GROUP BY target
  HAVING count(*) > 1
),
dup_target_errs AS (
  SELECT
    w.label AS subject,
    w.label || ': ' || w.field_name || ' ''' || w.target || ''' is claimed by more than one entry' AS detail
  FROM well_formed w
  JOIN dup_targets d ON d.target = w.target
),
bad_aliases_shape AS (
  SELECT
    label AS subject,
    label || ': `aliases` must be a JSON array' AS detail
  FROM well_formed
  WHERE json_exists(entry, '$.aliases')
    AND json_type(json_extract(entry, '$.aliases')) NOT IN ('ARRAY', 'NULL')
),
aliases AS (
  SELECT
    w.label,
    w.namespace,
    a.item AS alias_json,
    CASE WHEN json_type(a.item) = 'VARCHAR' THEN json_extract_string(a.item, '$') ELSE NULL END AS alias
  FROM well_formed w,
       unnest(from_json(json_extract(w.entry, '$.aliases'), '["JSON"]')) AS a(item)
  WHERE json_type(json_extract(w.entry, '$.aliases')) = 'ARRAY'
),
bad_alias_format AS (
  SELECT
    label AS subject,
    label || ': alias ' || coalesce('''' || alias || '''', CAST(alias_json AS VARCHAR)) || ' is not `<schema>.<name>`' AS detail
  FROM aliases
  WHERE alias IS NULL OR NOT regexp_matches(alias, '^[a-z][a-z0-9_]*\.[a-z][a-z0-9_]*$')
),
well_formed_aliases AS (
  SELECT
    label,
    namespace,
    alias,
    split_part(alias, '.', 1) AS old_schema,
    split_part(alias, '.', 2) AS old_name
  FROM aliases
  WHERE alias IS NOT NULL AND regexp_matches(alias, '^[a-z][a-z0-9_]*\.[a-z][a-z0-9_]*$')
),
bad_alias_schema AS (
  SELECT
    a.label AS subject,
    a.label || ': alias ''' || a.alias || ''' is in schema ''' || a.old_schema || ''', which `schemas` does not hold' AS detail
  FROM well_formed_aliases a, has_schemas h
  WHERE h.flag
    AND NOT EXISTS (SELECT 1 FROM schemas s WHERE s.name = a.old_schema)
),
unreserved_alias_name AS (
  SELECT
    a.label AS subject,
    a.label || ': alias ''' || a.alias || ''' names ''' || a.old_name || ''', which is not in `reserved`' AS detail
  FROM well_formed_aliases a
  WHERE a.old_name <> a.namespace
    AND NOT EXISTS (SELECT 1 FROM reserved r WHERE r.name = a.old_name)
)
SELECT subject, detail FROM missing_target
UNION ALL SELECT subject, detail FROM bad_format
UNION ALL SELECT subject, detail FROM unlisted_namespace
UNION ALL SELECT subject, detail FROM dup_target_errs
UNION ALL SELECT subject, detail FROM bad_aliases_shape
UNION ALL SELECT subject, detail FROM bad_alias_format
UNION ALL SELECT subject, detail FROM bad_alias_schema
UNION ALL SELECT subject, detail FROM unreserved_alias_name
ORDER BY subject, detail;
