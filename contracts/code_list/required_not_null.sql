-- code, description and release are required on every row.
SELECT code, description, release
FROM contract_code_list
WHERE code IS NULL
   OR description IS NULL
   OR release IS NULL;
