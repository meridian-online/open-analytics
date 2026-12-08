# SOC 2020 test fixtures

Cut copies of three workbooks the UK Office for National Statistics publishes for the Standard Occupational Classification 2020, downloaded on 2026-11-03. They keep the issued file names, which carry the release the models read.

Source: Office for National Statistics licensed under the Open Government Licence v3.0 (https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/). The rows are committed as ONS gives them.

- `soc2020volume1structureanddescriptionofunitgroupsexcel20260827.xlsx`: the sheet `SOC2020 descriptions` of Volume 1, structure and description of unit groups, issued 27 August 2026.
- `soc2020volume2thecodingindexexcel20260827v3.xlsx`: the sheets `INFO`, `FILE SPEC` and `SOC2020 coding index` of Volume 2, the coding index (version 14), issued 27 August 2026 and reissued as v3. The rows were cut from v2 (`…20260827v2.xlsx`); on 2026-11-15 every one of them, and the `INFO` and `FILE SPEC` sheets, read the same in v3, whose ten corrected entries are none of these rows.
- `soc2010soc2020relationshiptablesjuly2021.xlsx`: the sheet `soc2010-soc2020-map_Unit` of the relationship between SOC 2010 and SOC 2020, July 2021.

Each copy keeps the header row exactly as ONS prints it (and in the coding index, the `INFO` and `FILE SPEC` sheets whole), then only these rows:

- Volume 1: major groups 1 and 9 and every sub-major, minor and unit group beneath them (103 groups).
- Coding index: for each of those 76 unit groups, its first two entries and its first entry that carries an additional or industry qualifier; the two pairs of entries that repeat a title and both qualifiers (`President, vice` and `Operative, cleaning`, each a coded entry beside a cross-reference); and two further cross-references (`a1pc`, `a2cj`). That is 192 rows, 188 of them coded.
- Relationship tables: the first 12 blocks (a 2010 unit group's `Total sample` row and its 2020 pairings) whose every 2020 group is a unit group in the Volume 1 copy, so the contract check holds against a correct model. They include 2010 groups whose jobs went to two, three and four 2020 groups (`1116`, `1134`, `1162`), and a pairing with a share of 0 (`1116` to `1111`, men, Labour Force Survey).

The test writes the `.arcmeta` sidecar `http_fetch@1` writes beside each copy, naming the real ONS URL, since the models read each release from it.

- `published/<schema.table>.datapackage.json`: stand in for the lake steps' `out` files, the finished descriptors the stamp steps carry `created` from. Each is a placeholder naming its one resource with no `hash` or `created`: `parquet_export` needs a descriptor with a resource there, and one without either carries nothing, so each stamp keeps the `created` that `describe` wrote.
- `lake_descriptors.json`: stands in for `emit_descriptors`' `all`, the bundle of every table the lake holds, table name to descriptor, which the label check before publish compares this build against. It is the same bundle as `../../ourairports/testdata/lake_descriptors.json`. None of its tables can go: `datasets/label-agreement.json` pins values from every one of them, and a pinned value that goes missing is a stale reason, which fails the check.
- `soc_2020.described.json`, `soc_2020_titles.described.json`, `soc_2010_to_2020.described.json`: stand in for each `stamp_<table>` step's outputs (its descriptor and, as a placeholder, its Parquet) in the tests that build the tables, so each `describe_<table>` runs for real, and for each `describe_<table>`'s output in the test that the check before publish passes, so each stamp runs for real. `describe_soc_2020` is fixtured in every test instead, and its stamp runs for real: describe refuses the fixture's few rows, on which finetype types `code` as an integer the text column cannot hold. Each is the lake's descriptor of its table, as it is in `lake_descriptors.json`. finetype infers a descriptor from the rows it reads, and on the fixture's few rows it types and labels some columns differently from the full table, which the label check would refuse for a reason that is not a defect.
