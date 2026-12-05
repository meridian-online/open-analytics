-- Label agreement stale-reason check (scoped to `contract_label_involving`):
-- Any non-awaiting reason in `contract_label_reasons` naming a package in
-- `contract_label_involving` must match a current difference at its exact pinned values,
-- with each difference consuming at most one reason (duplicates are stale too).
WITH matched AS (
  SELECT
    r.*,
    (d.diff_key IS NOT NULL) AS has_diff,
    row_number() OVER (
      PARTITION BY r.kind, r.r_key, r.prop, r.full_sig
      ORDER BY r.reason_idx
    ) AS dup_rank
  FROM contract_label_reasons r
  LEFT JOIN contract_label_differences d
    ON d.kind = r.kind
   AND d.diff_key = r.r_key
   AND d.prop = r.prop
   AND d.sig = r.full_sig
)
SELECT
  reason_idx,
  kind,
  r_key AS key,
  prop AS property,
  values_json AS pinned_values
FROM matched
WHERE NOT has_absent_pkg
  AND EXISTS (
    SELECT 1 FROM contract_label_involving i WHERE list_contains(pkgs, i.package)
  )
  AND (NOT has_diff OR dup_rank > 1)
ORDER BY reason_idx;
