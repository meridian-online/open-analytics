-- Rule 9a (licence.identifier) and Rule 10 licence-list shape:
-- Every built descriptor must be a JSON object carrying a non-empty `licenses` list
-- where every entry is a JSON object with a non-empty string `name`.
-- A source that asserts no licence is recorded as `notspecified`.
WITH parsed AS (
  SELECT
    package,
    json_valid(raw) AS is_valid,
    CASE WHEN json_valid(raw) THEN raw::JSON ELSE NULL END AS doc
  FROM contract_licence_descriptors
),
empty_check AS (
  SELECT '(none)' AS package, 'licenses' AS field, 'no descriptors supplied to licence check' AS detail
  WHERE NOT EXISTS (SELECT 1 FROM contract_licence_descriptors)
),
doc_errors AS (
  SELECT
    package,
    '(package)' AS field,
    'descriptor is not a valid JSON object' AS detail
  FROM parsed
  WHERE NOT is_valid OR json_type(doc) IS DISTINCT FROM 'OBJECT'
),
missing_list AS (
  SELECT
    package,
    'licenses' AS field,
    'carries no licence identifier: licenses must be a non-empty list of objects naming each licence (record notspecified if the source asserts none)' AS detail
  FROM parsed
  WHERE is_valid AND json_type(doc) = 'OBJECT'
    AND (
      json_type(json_extract(doc, '$.licenses')) IS DISTINCT FROM 'ARRAY'
      OR json_array_length(json_extract(doc, '$.licenses')) = 0
    )
),
entries AS (
  SELECT
    p.package,
    e.idx - 1 AS idx,
    e.entry
  FROM parsed p,
       unnest(from_json(json_extract(p.doc, '$.licenses'), '["JSON"]')) WITH ORDINALITY AS e(entry, idx)
  WHERE p.is_valid AND json_type(p.doc) = 'OBJECT'
    AND json_type(json_extract(p.doc, '$.licenses')) = 'ARRAY'
    AND json_array_length(json_extract(p.doc, '$.licenses')) > 0
),
bad_entries AS (
  SELECT
    package,
    'licenses[' || idx || ']' AS field,
    CASE
      WHEN json_type(entry) IS DISTINCT FROM 'OBJECT'
        THEN 'is not an object: each licence entry must be an object with a non-empty name'
      ELSE 'has no non-empty string name: each licence entry must name its licence'
    END AS detail
  FROM entries
  WHERE json_type(entry) IS DISTINCT FROM 'OBJECT'
     OR json_type(json_extract(entry, '$.name')) IS DISTINCT FROM 'VARCHAR'
     OR trim(json_extract_string(entry, '$.name'), ' ' || chr(9) || chr(10) || chr(13)) = ''
)
SELECT package, field, detail FROM empty_check
UNION ALL
SELECT package, field, detail FROM doc_errors
UNION ALL
SELECT package, field, detail FROM missing_list
UNION ALL
SELECT package, field, detail FROM bad_entries
ORDER BY package, field;
