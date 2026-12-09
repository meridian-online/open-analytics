-- Materialise the terminal table the export and describe steps read. GRAIN: one row per
-- country and per UN/LOCODE location code. This model only adds the search corpus, in
-- the core columns' place after text_source, and hands off a typed table.
--
-- corpus: the lowered, accent-stripped description_full, with the alternative names
-- after it, the field the in-browser search reads, so a place is found by any name UNECE
-- lists it under. Hidden from the grid; searched, not displayed.
CREATE OR REPLACE TABLE unlocode_out AS
SELECT
  code, code_display, level, depth, parent_code, description, description_full,
  release, text_source,
  lower(strip_accents(concat_ws(' › ', description_full,
                                array_to_string(alternative_names, ' › ')))) AS corpus,
  country_code, location_code, name_without_diacritics, alternative_names,
  subdivision_code, subdivision_name, function_code,
  function_port, function_rail, function_road, function_airport, function_postal,
  function_multimodal, function_fixed_transport, function_border_crossing,
  status, entry_date, coordinates, latitude, longitude, remarks, change_indicator
FROM unlocode;
