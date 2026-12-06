-- Rule 10 table guard:
-- `licence-notices.json` must be a non-empty JSON object keyed by licence identifier,
-- each entry an object carrying only known keys (`clause`, `path`, `names_licence`,
-- `text_marker` as non-empty strings; `attribution`, `copyright`, `changes` as booleans)
-- and a non-empty `clause`. A broken table must fail, never read as a pass.
WITH rows_in AS (
  SELECT raw FROM contract_licence_notices
),
row_count_err AS (
  SELECT '(table)' AS identifier, '(root)' AS field,
         'licence-notices.json must supply exactly one document, got ' || count(*) AS detail
  FROM rows_in
  HAVING count(*) <> 1
),
parsed AS (
  SELECT
    json_valid(raw) AS is_valid,
    CASE WHEN json_valid(raw) THEN raw::JSON ELSE NULL END AS doc
  FROM rows_in
),
root_err AS (
  SELECT '(table)' AS identifier, '(root)' AS field,
         'licence-notices.json must be a non-empty JSON object keyed by licence identifier' AS detail
  FROM parsed
  WHERE NOT is_valid
     OR json_type(doc) IS DISTINCT FROM 'OBJECT'
     OR len(json_keys(doc)) = 0
),
entries AS (
  SELECT
    k.ident AS identifier,
    json_extract(p.doc, '$."' || replace(replace(k.ident, '\', '\\'), '"', '\"') || '"') AS req
  FROM parsed p,
       unnest(json_keys(p.doc)) AS k(ident)
  WHERE p.is_valid AND json_type(p.doc) = 'OBJECT'
),
not_object AS (
  SELECT identifier, '(entry)' AS field, 'must be a JSON object of requirements' AS detail
  FROM entries
  WHERE json_type(req) IS DISTINCT FROM 'OBJECT'
),
entry_keys AS (
  SELECT
    e.identifier,
    k.key_name,
    json_extract(e.req, '$."' || replace(replace(k.key_name, '\', '\\'), '"', '\"') || '"') AS val
  FROM entries e,
       unnest(json_keys(e.req)) AS k(key_name)
  WHERE json_type(e.req) = 'OBJECT'
),
unknown_keys AS (
  SELECT
    identifier,
    key_name AS field,
    'unknown requirement key this check does not read: ' || key_name AS detail
  FROM entry_keys
  WHERE key_name NOT IN ('clause', 'path', 'names_licence', 'text_marker', 'attribution', 'copyright', 'changes')
),
missing_clause AS (
  SELECT
    identifier,
    'clause' AS field,
    'must state in clause what the licence asks, as read from its text' AS detail
  FROM entries
  WHERE json_type(req) = 'OBJECT'
    AND (
      json_extract(req, '$.clause') IS NULL
      OR json_type(json_extract(req, '$.clause')) IS DISTINCT FROM 'VARCHAR'
      OR trim(json_extract_string(req, '$.clause'), ' ' || chr(9) || chr(10) || chr(13)) = ''
    )
),
bad_text_keys AS (
  SELECT
    identifier,
    key_name AS field,
    key_name || ' must be non-empty text' AS detail
  FROM entry_keys
  WHERE key_name IN ('clause', 'path', 'names_licence', 'text_marker')
    AND (
      json_type(val) IS DISTINCT FROM 'VARCHAR'
      OR trim(json_extract_string(val, '$'), ' ' || chr(9) || chr(10) || chr(13)) = ''
    )
),
bad_flag_keys AS (
  SELECT
    identifier,
    key_name AS field,
    key_name || ' must be true or false' AS detail
  FROM entry_keys
  WHERE key_name IN ('attribution', 'copyright', 'changes')
    AND json_type(val) IS DISTINCT FROM 'BOOLEAN'
)
SELECT identifier, field, detail FROM row_count_err
UNION ALL
SELECT identifier, field, detail FROM root_err
UNION ALL
SELECT identifier, field, detail FROM not_object
UNION ALL
SELECT identifier, field, detail FROM unknown_keys
UNION ALL
SELECT identifier, field, detail FROM missing_clause
UNION ALL
SELECT identifier, field, detail FROM bad_text_keys
UNION ALL
SELECT identifier, field, detail FROM bad_flag_keys
ORDER BY identifier, field;
