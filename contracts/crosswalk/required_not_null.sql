-- from_code, to_code, from_edition, to_edition and release are required on every row.
SELECT from_code, to_code, from_edition, to_edition, release
FROM contract_crosswalk
WHERE from_code IS NULL
   OR to_code IS NULL
   OR from_edition IS NULL
   OR to_edition IS NULL
   OR release IS NULL;
