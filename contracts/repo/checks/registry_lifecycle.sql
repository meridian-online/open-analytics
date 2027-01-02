-- Registry entry fields, lifecycle statuses, required dates, notice/snapshot windows,
-- and successor addresses.
WITH valid_doc AS (
  SELECT raw::JSON AS doc
  FROM repo_registry
  WHERE json_valid(raw) AND json_type(raw::JSON) = 'OBJECT'
),
entries AS (
  SELECT
    e.idx AS idx,
    e.entry AS entry,
    coalesce(json_extract_string(e.entry, '$.schema'), 'None') || '.' || coalesce(json_extract_string(e.entry, '$.name'), 'None') AS label,
    CASE
      WHEN json_exists(e.entry, '$.moves_to') THEN json_extract_string(e.entry, '$.moves_to')
      WHEN json_type(json_extract(e.entry, '$.schema')) = 'VARCHAR'
        AND json_extract_string(e.entry, '$.schema') <> ''
        AND json_type(json_extract(e.entry, '$.name')) = 'VARCHAR'
        AND json_extract_string(e.entry, '$.name') <> ''
        THEN json_extract_string(e.entry, '$.schema') || '/' || json_extract_string(e.entry, '$.name')
      ELSE NULL
    END AS address,
    CASE
      WHEN json_exists(e.entry, '$.status') THEN json_extract_string(e.entry, '$.status')
      ELSE 'active'
    END AS status
  FROM valid_doc,
       unnest(from_json(json_extract(doc, '$.datasets'), '["JSON"]')) WITH ORDINALITY AS e(entry, idx)
  WHERE json_type(json_extract(doc, '$.datasets')) = 'ARRAY'
),
known_fields(field) AS (
  VALUES
    ('uid'), ('schema'), ('name'), ('title'), ('aliases'), ('catalog'), ('doi'),
    ('protocol'), ('moves_to'), ('dependents'), ('status'), ('successor'),
    ('deprecated_at'), ('delists_at'), ('delisting_reason'), ('delisting_issue'),
    ('delisted_at'), ('snapshots_expire_at'), ('withdrawn_at')
),
status_required(status, field) AS (
  VALUES
    ('deprecated', 'deprecated_at'),
    ('deprecated', 'delists_at'),
    ('deprecated', 'delisting_reason'),
    ('deprecated', 'delisting_issue'),
    ('delisted', 'deprecated_at'),
    ('delisted', 'delists_at'),
    ('delisted', 'delisting_reason'),
    ('delisted', 'delisting_issue'),
    ('delisted', 'delisted_at'),
    ('delisted', 'snapshots_expire_at'),
    ('withdrawn', 'withdrawn_at')
),
lifecycle_fields(field) AS (
  SELECT DISTINCT field FROM status_required
),
entry_keys AS (
  SELECT e.idx, e.label, k AS field
  FROM entries e,
       unnest(json_keys(e.entry)) AS t(k)
  WHERE json_type(e.entry) = 'OBJECT'
),
unknown_field_errs AS (
  SELECT
    ek.label AS subject,
    ek.label || ': field ''' || ek.field || ''' is not one the registry knows' AS detail
  FROM entry_keys ek
  WHERE NOT EXISTS (SELECT 1 FROM known_fields kf WHERE kf.field = ek.field)
),
bad_successor AS (
  SELECT
    e.label AS subject,
    e.label || ': successor ''' || coalesce(json_extract_string(e.entry, '$.successor'), '') || ''' is not another entry''s address' AS detail
  FROM entries e
  WHERE json_exists(e.entry, '$.successor')
    AND (
      json_extract_string(e.entry, '$.successor') IS NULL
      OR json_extract_string(e.entry, '$.successor') = e.address
      OR NOT EXISTS (
        SELECT 1 FROM entries other WHERE other.address = json_extract_string(e.entry, '$.successor')
      )
    )
),
bad_status AS (
  SELECT
    label AS subject,
    label || ': status ''' || coalesce(status, 'NULL') || ''' is not one of active, frozen, deprecated, delisted, withdrawn' AS detail
  FROM entries
  WHERE status IS NULL OR status NOT IN ('active', 'frozen', 'deprecated', 'delisted', 'withdrawn')
),
valid_status_entries AS (
  SELECT * FROM entries
  WHERE status IN ('active', 'frozen', 'deprecated', 'delisted', 'withdrawn')
),
missing_required AS (
  SELECT
    e.label AS subject,
    e.label || ': status ''' || e.status || ''' needs `' || sr.field || '`' AS detail
  FROM valid_status_entries e
  JOIN status_required sr ON sr.status = e.status
  WHERE NOT json_exists(e.entry, '$."' || sr.field || '"')
     OR json_type(json_extract(e.entry, '$."' || sr.field || '"')) IS DISTINCT FROM 'VARCHAR'
     OR trim(json_extract_string(e.entry, '$."' || sr.field || '"')) = ''
),
disallowed_lifecycle AS (
  SELECT
    e.label AS subject,
    e.label || ': `' || lf.field || '` does not belong to status ''' || e.status || '''' AS detail
  FROM valid_status_entries e
  CROSS JOIN lifecycle_fields lf
  WHERE json_exists(e.entry, '$."' || lf.field || '"')
    AND NOT EXISTS (
      SELECT 1 FROM status_required sr WHERE sr.status = e.status AND sr.field = lf.field
    )
),
required_dates AS (
  SELECT
    e.idx,
    e.label,
    sr.field,
    json_extract_string(e.entry, '$."' || sr.field || '"') AS raw_val,
    CASE
      WHEN json_type(json_extract(e.entry, '$."' || sr.field || '"')) = 'VARCHAR'
        AND regexp_matches(json_extract_string(e.entry, '$."' || sr.field || '"'), '^\d{4}-\d{2}-\d{2}$')
        THEN try_cast(json_extract_string(e.entry, '$."' || sr.field || '"') AS DATE)
      ELSE NULL
    END AS parsed_date
  FROM valid_status_entries e
  JOIN status_required sr ON sr.status = e.status
  WHERE sr.field LIKE '%_at'
    AND json_exists(e.entry, '$."' || sr.field || '"')
    AND coalesce(json_extract_string(e.entry, '$."' || sr.field || '"'), '') <> ''
),
bad_dates AS (
  SELECT
    label AS subject,
    label || ': `' || field || '` ''' || coalesce(raw_val, '') || ''' is not a date written YYYY-MM-DD' AS detail
  FROM required_dates
  WHERE parsed_date IS NULL
),
date_pivot AS (
  SELECT
    idx,
    any_value(label) AS label,
    max(CASE WHEN field = 'deprecated_at' THEN parsed_date END) AS deprecated_at,
    max(CASE WHEN field = 'delists_at' THEN parsed_date END) AS delists_at,
    max(CASE WHEN field = 'delisted_at' THEN parsed_date END) AS delisted_at,
    max(CASE WHEN field = 'snapshots_expire_at' THEN parsed_date END) AS snapshots_expire_at
  FROM required_dates
  GROUP BY idx
),
window_errs AS (
  SELECT
    label AS subject,
    label || ': `delists_at` gives fewer than 90 days'' notice' AS detail
  FROM date_pivot
  WHERE deprecated_at IS NOT NULL AND delists_at IS NOT NULL
    AND (delists_at - deprecated_at) < 90
  UNION ALL
  SELECT
    label AS subject,
    label || ': `delisted_at` is before `delists_at`, inside the notice' AS detail
  FROM date_pivot
  WHERE delists_at IS NOT NULL AND delisted_at IS NOT NULL
    AND delisted_at < delists_at
  UNION ALL
  SELECT
    label AS subject,
    label || ': `snapshots_expire_at` keeps snapshots fewer than 365 days' AS detail
  FROM date_pivot
  WHERE delisted_at IS NOT NULL AND snapshots_expire_at IS NOT NULL
    AND (snapshots_expire_at - delisted_at) < 365
)
SELECT subject, detail FROM unknown_field_errs
UNION ALL SELECT subject, detail FROM bad_successor
UNION ALL SELECT subject, detail FROM bad_status
UNION ALL SELECT subject, detail FROM missing_required
UNION ALL SELECT subject, detail FROM disallowed_lifecycle
UNION ALL SELECT subject, detail FROM bad_dates
UNION ALL SELECT subject, detail FROM window_errs
ORDER BY subject, detail;
