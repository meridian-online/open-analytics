# SOC 2018 test fixtures

Cut copies of three workbooks the U.S. Bureau of Labor Statistics publishes at https://www.bls.gov/soc/, downloaded on 2026-11-03. BLS's files are U.S. Government works in the public domain, so the rows are committed as BLS gives them.

- `soc_2018_definitions.xlsx`: the sheet `2018 SOC`, from the 2018 SOC structure with definitions, "November 2017 (for reference year January 2018 - Updated April 15, 2020)".
- `soc_2018_direct_match_title_file.xlsx`: the sheet `Sorted by SOC`, from the direct match title file, "November 2017 (Updated April 15, 2020)".
- `soc_2010_to_2018_crosswalk.xlsx`: the sheet `Sorted by 2010`, from the 2010 to 2018 crosswalk, "November 2017".

Each copy keeps the sheet name and the title block and header rows exactly as BLS prints them (the first 8 rows, or the first 9 in the crosswalk), then only the rows for:

- major groups `11-0000` and `15-0000`;
- minor groups `11-3000`, `11-9000` and `15-1200`;
- every broad group and detailed occupation under those three minor groups.

The crosswalk keeps a row when its 2018 code is one of those occupations (its 2010 code may be any, as the earlier edition is not hosted), and the title file keeps every direct-match title of them.

- `published/<schema.table>.datapackage.json`: stand in for the lake steps' `out` files, the finished descriptors the stamp steps carry `created` from. Each is a placeholder naming its one resource with no `hash` or `created`: `parquet_export` needs a descriptor with a resource there, and one without either carries nothing, so each stamp keeps the `created` that `describe` wrote.
- `lake_descriptors.json`: stands in for `emit_descriptors`' `all`, the bundle of every table the lake holds, table name to descriptor, which the label check before publish compares this build against. It is the same bundle as `../../ourairports/testdata/lake_descriptors.json`. None of its tables can go: `datasets/label-agreement.json` pins values from every one of them, and a pinned value that goes missing is a stale reason, which fails the check.
- `soc_2018.described.json`, `soc_2018_titles.described.json`, `soc_2010_to_2018.described.json`: stand in for each `stamp_<table>` step's outputs (its descriptor and, as a placeholder, its Parquet) in the tests that build the tables, so each `describe_<table>` runs for real, and for each `describe_<table>`'s output in the test that the check before publish passes, so each stamp runs for real. Each is the lake's descriptor of its table, as it is in `lake_descriptors.json`. finetype infers a descriptor from the rows it reads, and on the fixture's few rows it types and labels some columns differently from the full table, which the label check would refuse for a reason that is not a defect.
- `lake_descriptors_disagreeing.json`: stands in for `emit_descriptors`' `all` in the test that the check before publish refuses a disagreeing label. It is `lake_descriptors.json` with `census.fips`'s `code` labelled `representation.text.word`, so the field `code` no longer carries the labels the stated reason pins.
