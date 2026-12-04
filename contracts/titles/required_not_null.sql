-- entry_id, title, code and release are required on every row.
SELECT entry_id, title, code, release
FROM contract_titles
WHERE entry_id IS NULL
   OR title IS NULL
   OR code IS NULL
   OR release IS NULL;
