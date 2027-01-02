-- Each registry entry's `dependents` list matches the other Protocols in this repository
-- that read its published dataset (by URL or attached catalogue table) or declare a join
-- to it in `*.overrides.json`.
WITH valid_doc AS (
  SELECT raw::JSON AS doc
  FROM repo_registry
  WHERE json_valid(raw) AND json_type(raw::JSON) = 'OBJECT'
),
registry_entries AS (
  SELECT
    e.entry,
    CASE
      WHEN json_exists(e.entry, '$.moves_to') THEN json_extract_string(e.entry, '$.moves_to')
      WHEN json_type(json_extract(e.entry, '$.schema')) = 'VARCHAR'
        AND json_extract_string(e.entry, '$.schema') <> ''
        AND json_type(json_extract(e.entry, '$.name')) = 'VARCHAR'
        AND json_extract_string(e.entry, '$.name') <> ''
        THEN json_extract_string(e.entry, '$.schema') || '/' || json_extract_string(e.entry, '$.name')
      ELSE NULL
    END AS address,
    json_extract_string(e.entry, '$.protocol') AS own_protocol
  FROM valid_doc,
       unnest(from_json(json_extract(doc, '$.datasets'), '["JSON"]')) AS e(entry)
  WHERE json_type(json_extract(doc, '$.datasets')) = 'ARRAY'
),
-- Strip full-line `#` and `--` comments per file, matching `reads_of()` line-by-line.
stripped_lines AS (
  SELECT
    f.protocol_manifest,
    f.rel_path,
    l.idx,
    l.line
  FROM repo_protocol_files f
  JOIN repo_protocol_manifests m ON m.rel_path = f.protocol_manifest,
       unnest(string_split(replace(f.content, chr(13), ''), chr(10))) WITH ORDINALITY AS l(line, idx)
  WHERE NOT (
    starts_with(ltrim(l.line, ' ' || chr(9)), '#')
    OR starts_with(ltrim(l.line, ' ' || chr(9)), '--')
  )
),
protocol_text AS (
  SELECT
    protocol_manifest,
    string_agg(line, chr(10) ORDER BY rel_path, idx) AS text
  FROM stripped_lines
  GROUP BY protocol_manifest
),
file_url_reads AS (
  SELECT DISTINCT
    pt.protocol_manifest,
    addr AS address
  FROM protocol_text pt,
       unnest(regexp_extract_all(pt.text, 'openlake\.meridian\.online/([a-z][a-z0-9_]*/[a-z][a-z0-9_]*)[./]', 1)) AS u(addr)
),
attached_aliases AS (
  SELECT DISTINCT protocol_manifest, 'meridian' AS alias FROM protocol_text
  UNION
  SELECT DISTINCT
    pt.protocol_manifest,
    a AS alias
  FROM protocol_text pt,
       unnest(regexp_extract_all(pt.text, '(?i)openlake\.meridian\.online/catalog/open\.ducklake[''"]\s+AS\s+(\w+)', 1)) AS u(a)
),
table_reads AS (
  SELECT DISTINCT
    pt.protocol_manifest,
    replace(tbl, '.', '/') AS address
  FROM protocol_text pt
  JOIN attached_aliases aa ON aa.protocol_manifest = pt.protocol_manifest,
       unnest(regexp_extract_all(pt.text, '\b' || aa.alias || '\.([a-z][a-z0-9_]*\.[a-z][a-z0-9_]*)\b', 1)) AS u(tbl)
),
parsed_overrides AS (
  SELECT
    o.rel_path,
    o.protocol_manifest,
    json_valid(o.raw) AS is_valid,
    CASE WHEN json_valid(o.raw) THEN o.raw::JSON ELSE NULL END AS doc
  FROM repo_overrides o
  JOIN repo_protocol_manifests m ON m.rel_path = o.protocol_manifest
),
bad_overrides AS (
  SELECT
    rel_path AS subject,
    rel_path || ': overrides file is not a valid JSON object or has malformed `x-joins`' AS detail
  FROM parsed_overrides
  WHERE NOT is_valid
     OR json_type(doc) IS DISTINCT FROM 'OBJECT'
     OR (
       json_exists(doc, '$."x-joins"')
       AND json_type(json_extract(doc, '$."x-joins"')) <> 'NULL'
       AND (
         json_type(json_extract(doc, '$."x-joins"')) IS DISTINCT FROM 'OBJECT'
         OR NOT json_exists(doc, '$."x-joins".joins')
         OR json_type(json_extract(doc, '$."x-joins".joins')) IS DISTINCT FROM 'ARRAY'
       )
     )
),
join_reads AS (
  SELECT DISTINCT
    o.protocol_manifest,
    regexp_extract(
      json_extract_string(j.item, '$.package'),
      'meridian\.online/datasets/([a-z][a-z0-9_]*/[a-z][a-z0-9_]*)/datapackage\.json$',
      1
    ) AS address
  FROM parsed_overrides o,
       unnest(from_json(json_extract(o.doc, '$."x-joins".joins'), '["JSON"]')) AS j(item)
  WHERE o.is_valid
    AND json_type(o.doc) = 'OBJECT'
    AND json_type(json_extract(o.doc, '$."x-joins".joins')) = 'ARRAY'
    AND json_extract_string(j.item, '$.package') IS NOT NULL
    AND regexp_matches(
      json_extract_string(j.item, '$.package'),
      'meridian\.online/datasets/([a-z][a-z0-9_]*/[a-z][a-z0-9_]*)/datapackage\.json$'
    )
),
all_reads AS (
  SELECT protocol_manifest, address FROM file_url_reads
  UNION
  SELECT protocol_manifest, address FROM table_reads
  UNION
  SELECT protocol_manifest, address FROM join_reads
),
wanted AS (
  SELECT DISTINCT
    re.address,
    ar.protocol_manifest AS dependent
  FROM registry_entries re
  JOIN all_reads ar ON ar.address = re.address
  WHERE re.address IS NOT NULL
    AND ar.protocol_manifest IS DISTINCT FROM re.own_protocol
),
bad_dependents_shape AS (
  SELECT
    coalesce(address, '(entry)') AS subject,
    coalesce(address, '(entry)') || ': `dependents` must be a JSON array' AS detail
  FROM registry_entries
  WHERE json_exists(entry, '$.dependents')
    AND json_type(json_extract(entry, '$.dependents')) NOT IN ('ARRAY', 'NULL')
),
listed AS (
  SELECT DISTINCT
    re.address,
    json_extract_string(d.item, '$') AS dependent
  FROM registry_entries re,
       unnest(from_json(json_extract(re.entry, '$.dependents'), '["JSON"]')) AS d(item)
  WHERE re.address IS NOT NULL
    AND json_type(json_extract(re.entry, '$.dependents')) = 'ARRAY'
),
missing_dependents AS (
  SELECT
    w.address AS subject,
    w.address || ': `dependents` leaves out ' || w.dependent AS detail
  FROM wanted w
  WHERE NOT EXISTS (
    SELECT 1 FROM listed l WHERE l.address = w.address AND l.dependent = w.dependent
  )
),
extra_dependents AS (
  SELECT
    l.address AS subject,
    l.address || ': `dependents` lists ' || l.dependent || ', which neither reads nor joins it' AS detail
  FROM listed l
  WHERE NOT EXISTS (
    SELECT 1 FROM wanted w WHERE w.address = l.address AND w.dependent = l.dependent
  )
)
SELECT subject, detail FROM bad_overrides
UNION ALL
SELECT subject, detail FROM bad_dependents_shape
UNION ALL
SELECT subject, detail FROM missing_dependents
UNION ALL
SELECT subject, detail FROM extra_dependents
ORDER BY subject, detail;
