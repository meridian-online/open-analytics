# Test fixtures for `census/zcta_2020_outlines`

Shapefile zips cut from Census's `cb_2020_us_zcta520_500k.zip`, which is in the public domain, with its member names and columns:

- `outlines.zip`: four ZCTAs: 00601 (Puerto Rico), 02138 (Massachusetts), 10001 (New York) and 96799 (American Samoa, several islands).
- `outlines_bad_datum.zip`: its `.prj` names WGS 84.
- `outlines_bad_code.zip`: 00601's code is `601`.
- `outlines_repeated_code.zip`: 02138 twice.
- `outlines_ids_disagree.zip`: 02138's `AFFGEOID20` is 02139's.
- `outlines_no_outline.zip`: 10001 has no shape.
- `outlines_no_rows.zip`: the columns and no rows.
- `published/census.zcta_2020_outlines.datapackage.json`: the lake's copy of the descriptor, as `scripts/emit_descriptor.py census.zcta_2020_outlines` emitted it after the first publish on 2026-12-22, which the stamp step carries `created` from. Its `hash` is the full table's, which no fixture build matches, so the stamp keeps the `created` that `describe` wrote.
- `lake_descriptors.json`: stands in for the bundle of every table the lake holds, which the label check before publish compares this build against. It is the same bundle as `../../ourairports/testdata/lake_descriptors.json`.
- `lake_descriptors_none.json`: a lake holding no other table, for the tests that let `describe` run on the fixture's few rows.
- `described.json`: `describe`'s output from the full build of 2026-12-22, for the test that holds the full table's descriptor to every check before publish.
