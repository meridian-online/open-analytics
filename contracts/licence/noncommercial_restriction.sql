-- Rule 9b (licence.restriction):
-- When any licence identifier carries a NonCommercial clause (NC, NonCommercial,
-- Non-Commercial, non commercial), at least one sentence of package `description` must
-- pair a word about commercial use with a word of restriction. Naming the licence alone
-- is not stating its restriction.
WITH parsed AS (
  SELECT
    package,
    raw::JSON AS doc
  FROM contract_licence_descriptors
  WHERE json_valid(raw) AND json_type(raw::JSON) = 'OBJECT'
    AND json_type(json_extract(raw::JSON, '$.licenses')) = 'ARRAY'
),
noncommercial AS (
  SELECT
    p.package,
    CASE
      WHEN json_type(json_extract(p.doc, '$.description')) = 'VARCHAR'
        THEN json_extract_string(p.doc, '$.description')
      ELSE ''
    END AS description,
    trim(json_extract_string(e.entry, '$.name'), ' ' || chr(9) || chr(10) || chr(13)) AS identifier
  FROM parsed p,
       unnest(from_json(json_extract(p.doc, '$.licenses'), '["JSON"]')) AS e(entry)
  WHERE json_type(e.entry) = 'OBJECT'
    AND json_type(json_extract(e.entry, '$.name')) = 'VARCHAR'
    AND regexp_matches(
      lower(trim(json_extract_string(e.entry, '$.name'), ' ' || chr(9) || chr(10) || chr(13))),
      '(^|[^a-z0-9])(nc|noncommercial|non[^a-z0-9]+commercial)($|[^a-z0-9])'
    )
),
first_nc AS (
  SELECT package, any_value(description) AS description, min(identifier) AS identifier
  FROM noncommercial
  GROUP BY package
),
sentences AS (
  SELECT
    package,
    identifier,
    s.sentence
  FROM first_nc,
       unnest(
         regexp_split_to_array(
           regexp_replace(description, '([.!?])\s+', '\1' || chr(10), 'g'),
           chr(10) || '+'
         )
       ) AS s(sentence)
),
passing AS (
  SELECT DISTINCT package
  FROM sentences
  WHERE regexp_matches(sentence, '(?i)commercial')
    AND regexp_matches(
      sentence,
      '(?i)restrict|prohibit|forbid|\b(?:may|must|shall|should|can|will) not\b|\bcannot\b|\bnot (?:be )?(?:permitted|allowed|used|for)\b'
    )
)
SELECT
  n.package,
  'description' AS field,
  'licence identifier ''' || n.identifier || ''' carries a NonCommercial clause, but no sentence of description states what it restricts' AS detail
FROM first_nc n
WHERE NOT EXISTS (SELECT 1 FROM passing p WHERE p.package = n.package)
ORDER BY n.package;
