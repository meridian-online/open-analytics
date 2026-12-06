-- Label agreement (strict, scoped to `contract_label_involving`):
-- Every concept or field-name difference involving a package in `contract_label_involving`
-- must be closed by an exact or awaiting pinned reason in `contract_label_reasons`.
-- A correction never closes a difference.
SELECT
  d.kind,
  d.diff_key AS key,
  d.prop AS property,
  d.values_json AS values
FROM contract_label_differences d
WHERE EXISTS (
    SELECT 1 FROM contract_label_involving i WHERE list_contains(d.pkgs, i.package)
  )
  AND NOT EXISTS (
    SELECT 1
    FROM contract_label_reasons r
    WHERE r.kind = d.kind
      AND r.r_key = d.diff_key
      AND r.prop = d.prop
      AND (
        r.full_sig = d.sig
        OR (r.has_absent_pkg AND r.present_sig = d.sig)
      )
  )
ORDER BY d.kind, d.diff_key, d.prop;
