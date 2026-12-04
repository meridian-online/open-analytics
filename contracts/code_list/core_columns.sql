-- The ten core columns must lead contract_code_list in order (extra columns may follow).
SELECT found,
       list_value('code', 'code_display', 'level', 'depth', 'parent_code',
                  'description', 'description_full', 'release', 'text_source', 'corpus') AS expected
FROM (
  SELECT list(column_name ORDER BY ordinal_position) AS found
  FROM information_schema.columns
  WHERE table_catalog = current_database()
    AND table_schema = current_schema()
    AND table_name = 'contract_code_list'
    AND ordinal_position <= 10
)
WHERE found IS DISTINCT FROM list_value(
  'code', 'code_display', 'level', 'depth', 'parent_code',
  'description', 'description_full', 'release', 'text_source', 'corpus'
);
