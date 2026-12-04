-- The seven core columns must lead contract_titles in order (extra columns may follow).
SELECT found,
       list_value('entry_id', 'title', 'code', 'code_description', 'release', 'text_source', 'corpus') AS expected
FROM (
  SELECT list(column_name ORDER BY ordinal_position) AS found
  FROM information_schema.columns
  WHERE table_catalog = current_database()
    AND table_schema = current_schema()
    AND table_name = 'contract_titles'
    AND ordinal_position <= 7
)
WHERE found IS DISTINCT FROM list_value(
  'entry_id', 'title', 'code', 'code_description', 'release', 'text_source', 'corpus'
);
