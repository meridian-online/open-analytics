# HCPCS test fixtures

Fixtures for `arc test`:

- `hcpcs.zip`: zip carrying `HCPC2027_JAN_ANWEB.txt` (member date `2026-11-12`, CRLF fixed width), cut from CMS's ANWEB file with synthetic CPT placeholders (`00000`, `0000T`) and dental code `D9999` (no real AMA CPT codes).
- `HCPC2027_JAN_ANWEB.txt`, `missing_first_record.txt`, `duplicate_first_record.txt`, `malformed_code.txt`: valid and broken fixed-width files for load refusal tests.
- `hcpcs_date.json`, `hcpcs_date_null.json`, `hcpcs_date_bad.json`: member-date fixtures for date refusal tests.
- `broken_cpt_text.parquet`, `broken_dental_code.parquet`, `broken_cpt_xref.parquet`: mutated exports proving the licence `check:` steps fail when cleared-only content slips into the Parquet.
- `lake_descriptors.json`, `described.json`, `check_before_publish.json`: lake bundle and pre-publish stand-in fixtures.

- `published/<schema.table>.datapackage.json`: stands in for `emit_descriptors`' `out`, the table's finished descriptor as the lake holds it, which the stamp step carries `created` from. It is that table's entry in `lake_descriptors.json`, copied out. Its `hash` is the published file's, which a build of the fixture's rows never matches, so the stamp keeps the `created` that `describe` wrote.
