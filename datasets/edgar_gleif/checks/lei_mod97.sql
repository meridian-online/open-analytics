-- Refuse any edge whose LEI fails ISO 7064 MOD 97-10 and is not published by GLEIF.
-- `lei_mod97` is declared in models/load.sql; IS DISTINCT FROM 1 treats NULL
-- (malformed characters) as failing too.
SELECT o.key_type, o.key, o.lei, o.method, o.tier
FROM edgar_gleif_out o
WHERE lei_mod97(o.lei) IS DISTINCT FROM 1
  AND NOT EXISTS (SELECT 1 FROM gleif g WHERE g.lei = o.lei)
ORDER BY o.lei, o.key_type, o.key;
