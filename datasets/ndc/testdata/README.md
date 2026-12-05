# NDC test fixtures

Fixtures for `arc test`:

- `ndc.zip`: zip carrying openFDA's cut-down `drug-ndc-0001-of-0001.json` (7 finished listings, 1 unfinished listing with an unparseable date).
- `same_generic.json`, `blank_brand.json`: passing variants exercising generic-name deduplication and blank-brand fallback.
- `count_mismatch.json`, `bad_last_updated.json`, `bad_product_ndc.json`, `missing_pkg_ndc.json`, `missing_prod_ndc.json`, `pkg_wrong_prod.json`, `twin_labeler.json`, `blank_labeler.json`, `bad_start_date.json`, `unfinished_true.json`: refusal variants proving each `load.sql` guard fires.
- `lake_descriptors.json`, `described.json`, `check_before_publish.json`: lake bundle and pre-publish stand-in fixtures.

- `published/<schema.table>.datapackage.json`: stands in for `emit_descriptors`' `out`, the table's finished descriptor as the lake holds it, which the stamp step carries `created` from. It is that table's entry in `lake_descriptors.json`, copied out. Its `hash` is the published file's, which a build of the fixture's rows never matches, so the stamp keeps the `created` that `describe` wrote.
