-- The seven core columns must lead contract_crosswalk in order (extra columns may follow).
SELECT found,
       list_value('from_code', 'from_description', 'to_code', 'to_description', 'from_edition', 'to_edition', 'release') AS expected
FROM (
  SELECT list(column_name ORDER BY ordinal_position) AS found
  FROM information_schema.columns
  WHERE table_catalog = current_database()
    AND table_schema = current_schema()
    AND table_name = 'contract_crosswalk'
    AND ordinal_position <= 7
)
WHERE found IS DISTINCT FROM list_value(
  'from_code', 'from_description', 'to_code', 'to_description', 'from_edition', 'to_edition', 'release'
);
