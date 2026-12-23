# Test fixtures for `cdc/icd_10_cm`

Cut from NCHS's fiscal year 2027 files, under NCHS's member names. Source: CDC, National Center for Health Statistics. The code lines are NCHS's in every field but the order number, which is renumbered from 1 so that a gap is a fault and not a mark of the cut.

- `codes.zip`: 21 rows of `icd10cm-order-2027.txt`, and the 13 of them that are billable from `icd10cm-codes-2027.txt`. They are cholera (`A00`), a billable category (`B20`), a category with a letter second (`QA0`) down to seven characters, a scalp injury whose codes carry one X before the seventh character (`S00`) and one with three (`T07`). Both files are dated 2026-06-03, as NCHS's zip dates them.
- `tabular.zip`: the parts of `icd10cm-tabular_-2027.xml` that place those five categories: three chapters, their blocks, one nested code and one heading that groups blocks and holds no category (`T07-T88`).
- `icd10cm-order-2027.txt`, `icd10cm-codes-2027.txt` and `nchs_dates_null.json`: the first zip's two files, and the dates file with no date in it, for the test that refuses one.
- `published/cdc.icd_10_cm.datapackage.json`: stands in for the lake's copy of the descriptor, which the stamp carries `created` from. The table has not been published, so it is a placeholder naming the resource and nothing more.
- `lake_descriptors.json`: stands in for the bundle of every table the lake holds, which the label check before publish compares this build against. It is the same bundle as `../../fips/testdata/lake_descriptors.json`.
- `lake_descriptors_none.json`: a lake holding no other table, for the tests that let `describe` run on the fixture's few rows.
- `described.json`: `describe`'s output from the full build of 2026-12-23, for the test that holds the full table's descriptor to every check before publish.

Each of these has one change from `codes.zip`:

- `codes_bad_line.zip`: `A000` is printed `A00.0`.
- `codes_gap.zip`: `A001`'s line is missing and nothing is renumbered.
- `codes_cut_off.zip`: the order file lacks its last line, `T07XXXS`; the codes file has it.
- `codes_repeated.zip`: `A001` reads `A000`.
- `codes_header_alone.zip`: both files stop at `T07`, a header.
- `codes_billable_parent.zip`: `A00` is marked billable, in both files.
- `codes_no_category.zip`: `A00`'s line is missing and the rest renumbered. Its test reads `tabular_no_a00.zip`, which lacks `A00` too.

And each of these from `tabular.zip`:

- `tabular_no_a00.zip`: block `A00-A09` holds no category.
- `tabular_other_year.zip`: its version is 2026.
- `tabular_no_t07.zip`: block `T07` is missing.
- `tabular_two_blocks.zip`: `B20` is in block `A00-A09` as well as its own.
- `tabular_entity.zip`: the title of block `S00-S09` holds `&amp;`.
