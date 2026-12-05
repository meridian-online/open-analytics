-- Rule 10 (licence.notice):
-- Each licence entry in `licenses[]` must name an identifier listed in
-- `licence-notices.json` and carry every notice its entry requires (`path`,
-- `x-attribution` with optional `names_licence` / `copyright` and verbatim repetition in
-- package `description`, `x-changes`, and `x-licence-text` containing `text_marker`).
-- Keys at package level do not count; each notice rides on its own licence entry.
WITH notice_doc AS (
  SELECT raw::JSON AS doc
  FROM contract_licence_notices
  WHERE json_valid(raw) AND json_type(raw::JSON) = 'OBJECT'
),
notice_table AS (
  SELECT
    k.ident AS identifier,
    json_extract(n.doc, '$."' || replace(replace(k.ident, '\', '\\'), '"', '\"') || '"') AS req
  FROM notice_doc n,
       unnest(json_keys(n.doc)) AS k(ident)
  WHERE json_type(json_extract(n.doc, '$."' || replace(replace(k.ident, '\', '\\'), '"', '\"') || '"')) = 'OBJECT'
),
parsed AS (
  SELECT
    package,
    raw::JSON AS doc,
    CASE
      WHEN json_type(json_extract(raw::JSON, '$.description')) = 'VARCHAR'
        THEN json_extract_string(raw::JSON, '$.description')
      ELSE ''
    END AS description
  FROM contract_licence_descriptors
  WHERE json_valid(raw) AND json_type(raw::JSON) = 'OBJECT'
    AND json_type(json_extract(raw::JSON, '$.licenses')) = 'ARRAY'
),
entries AS (
  SELECT
    p.package,
    p.description,
    e.idx - 1 AS idx,
    trim(json_extract_string(e.entry, '$.name'), ' ' || chr(9) || chr(10) || chr(13)) AS identifier,
    e.entry
  FROM parsed p,
       unnest(from_json(json_extract(p.doc, '$.licenses'), '["JSON"]')) WITH ORDINALITY AS e(entry, idx)
  WHERE json_type(e.entry) = 'OBJECT'
    AND json_type(json_extract(e.entry, '$.name')) = 'VARCHAR'
    AND trim(json_extract_string(e.entry, '$.name'), ' ' || chr(9) || chr(10) || chr(13)) <> ''
),
joined AS (
  SELECT
    e.package,
    e.description,
    'licenses[' || e.idx || '] (' || e.identifier || ')' AS loc,
    e.identifier,
    e.entry,
    t.req,
    json_extract_string(t.req, '$.path') AS req_path,
    coalesce(json_extract(t.req, '$.attribution')::BOOLEAN, false) AS req_attribution,
    json_extract_string(t.req, '$.names_licence') AS req_names_licence,
    coalesce(json_extract(t.req, '$.copyright')::BOOLEAN, false) AS req_copyright,
    coalesce(json_extract(t.req, '$.changes')::BOOLEAN, false) AS req_changes,
    json_extract_string(t.req, '$.text_marker') AS req_text_marker,
    json_extract(e.entry, '$.path') AS val_path,
    json_extract(e.entry, '$."x-attribution"') AS val_attr,
    json_extract(e.entry, '$."x-changes"') AS val_changes,
    json_extract(e.entry, '$."x-licence-text"') AS val_text
  FROM entries e
  LEFT JOIN notice_table t ON t.identifier = e.identifier
),
attrs AS (
  SELECT
    *,
    CASE WHEN json_type(val_path) = 'VARCHAR'
      THEN trim(json_extract_string(val_path, '$'), ' ' || chr(9) || chr(10) || chr(13))
      ELSE '' END AS str_path,
    CASE WHEN json_type(val_attr) = 'VARCHAR'
      THEN trim(json_extract_string(val_attr, '$'), ' ' || chr(9) || chr(10) || chr(13))
      ELSE '' END AS str_attr,
    CASE WHEN json_type(val_changes) = 'VARCHAR'
      THEN trim(json_extract_string(val_changes, '$'), ' ' || chr(9) || chr(10) || chr(13))
      ELSE '' END AS str_changes,
    CASE WHEN json_type(val_text) = 'VARCHAR'
      THEN trim(json_extract_string(val_text, '$'), ' ' || chr(9) || chr(10) || chr(13))
      ELSE '' END AS str_text
  FROM joined
)
-- Unknown licence identifier
SELECT package, loc || '.name' AS field,
       'licence identifier ''' || identifier || ''' is not listed in licence-notices.json' AS detail
FROM attrs
WHERE req IS NULL

UNION ALL
-- Required licence path
SELECT package, loc || '.path',
       'must be ''' || req_path || ''' so a reader can reach what the licence asks'
FROM attrs
WHERE req IS NOT NULL AND req_path IS NOT NULL AND str_path <> req_path

UNION ALL
-- Required x-attribution: wrong type or missing/blank
SELECT package, loc || '.x-attribution',
       CASE WHEN val_attr IS NOT NULL AND json_type(val_attr) IS DISTINCT FROM 'VARCHAR'
         THEN 'is not a string: the licence asks for an attribution line'
         ELSE 'is missing or blank: the licence asks for an attribution line'
       END
FROM attrs
WHERE req IS NOT NULL AND req_attribution AND str_attr = ''

UNION ALL
-- x-attribution must name the licence
SELECT package, loc || '.x-attribution',
       'must name the licence as ''' || req_names_licence || ''''
FROM attrs
WHERE req IS NOT NULL AND req_attribution AND str_attr <> ''
  AND req_names_licence IS NOT NULL
  AND NOT contains(str_attr, req_names_licence)

UNION ALL
-- x-attribution must carry copyright mark or word Copyright
SELECT package, loc || '.x-attribution',
       'must carry a copyright mark (© or the word Copyright)'
FROM attrs
WHERE req IS NOT NULL AND req_attribution AND str_attr <> ''
  AND req_copyright
  AND NOT (contains(str_attr, '©') OR contains(lower(str_attr), 'copyright'))

UNION ALL
-- Package description must repeat x-attribution verbatim
SELECT package, loc || '.description',
       'must repeat the entry''s x-attribution verbatim: ' || str_attr
FROM attrs
WHERE req IS NOT NULL AND req_attribution AND str_attr <> ''
  AND NOT contains(description, str_attr)

UNION ALL
-- Required x-changes: wrong type or missing/blank
SELECT package, loc || '.x-changes',
       CASE WHEN val_changes IS NOT NULL AND json_type(val_changes) IS DISTINCT FROM 'VARCHAR'
         THEN 'is not a string: the licence asks that a change to the work be stated'
         ELSE 'is missing or blank: the licence asks that a change to the work be stated'
       END
FROM attrs
WHERE req IS NOT NULL AND req_changes AND str_changes = ''

UNION ALL
-- Required x-licence-text: wrong type, missing/blank, or lacking marker
SELECT package, loc || '.x-licence-text',
       CASE
         WHEN val_text IS NOT NULL AND json_type(val_text) IS DISTINCT FROM 'VARCHAR'
           THEN 'is not a string: the licence asks for its own text to travel'
         WHEN str_text = ''
           THEN 'is missing or blank: the licence asks for its own text to travel'
         ELSE 'does not hold the licence''s text: it lacks ''' || req_text_marker || ''''
       END
FROM attrs
WHERE req IS NOT NULL AND req_text_marker IS NOT NULL
  AND (str_text = '' OR NOT contains(str_text, req_text_marker))

ORDER BY package, field;
