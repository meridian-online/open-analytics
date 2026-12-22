# Test fixtures for `abs/poa_2021_outlines`

Shapefile zips cut from ABS's `POA_2021_AUST_GDA2020_SHP.zip`, with its member names and most of its columns. Based on Australian Bureau of Statistics data, © Commonwealth of Australia, licensed under CC BY 4.0.

- `outlines.zip`: four Postal Areas, 0800 (Darwin), 2000 (Sydney), 3000 (Melbourne) and 5371 (South Australia, whose centroid falls outside it), and the special purpose codes 9494, 9797 and ZZZZ, which have no shape.
- `outlines_bad_datum.zip`: its `.prj` names GDA94.
- `outlines_bad_code.zip`: 0800's code is `800`.
- `outlines_repeated_code.zip`: 2000 twice.
- `outlines_ids_disagree.zip`: 2000's identifier is 2001's.
- `outlines_no_outline.zip`: 3000 has no shape.
- `outlines_special_place.zip`: 9494 has a shape.
- `outlines_no_places.zip`: the special purpose codes only.
- `published/abs.poa_2021_outlines.datapackage.json`: the lake's copy of the descriptor, as `scripts/emit_descriptor.py abs.poa_2021_outlines` emitted it after the first publish on 2026-12-22, which the stamp step carries `created` from. Its `hash` is the full table's, which no fixture build matches, so the stamp keeps the `created` that `describe` wrote.
- `lake_descriptors.json`: stands in for the bundle of every table the lake holds, which the label check before publish compares this build against. It is the same bundle as `../../ourairports/testdata/lake_descriptors.json`.
- `lake_descriptors_none.json`: a lake holding no other table, for the tests that let `describe` run on the fixture's few rows.
- `described.json`: `describe`'s output from the full build of 2026-12-22, for the test that holds the full table's descriptor to every check before publish.
