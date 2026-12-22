# `poa_2021`: Australian Postal Areas, 2021, and their SEIFA indexes

The Australian Bureau of Statistics' 2021 Postal Areas, the ABS's approximation of postcodes, as two tables built in one Run that an analyst joins a postcode column to:

| Table | Address | Job | Rows (2026-12-22) |
|---|---|---|---|
| `poa_2021` | `abs/poa_2021` | one row per Postal Area: its area, the number of Mesh Blocks it is built from, the state or territory it lies in and whether it crosses a state border | 2,641 |
| `seifa_poa_2021` | `abs/seifa_poa_2021` | one row per Postal Area: its usual resident population and ABS's four SEIFA 2021 indexes, each with its score, rank, decile and percentile within Australia and within the state | 2,641 |

Both are keyed on `poa_code`, four digits as text, and hold the same 2,641 codes. Both are registered in [`../registry.json`](../registry.json) under `abs`, a namespace held for the Australian Bureau of Statistics. Neither is published: a publish is asked for separately, table by table.

| File | Facet | Answers |
|---|---|---|
| `arcform.yaml` (+ `models/`, `checks/`) | **Protocol**: how they're made | run `arc run` → produces the two tables |
| `build/<table>.datapackage.json` | **Descriptor**: what each is (built by `arc run`, not committed: the open lake holds the published copies) | schema, finetype labels |
| `<table>.overrides.json`, `<table>.nominations.finetype.json`, `<table>.schema.finetype.json` | the descriptor's inputs | the curated half, the declared finetype labels, the drift contract |

## The Protocol

`arc run` (arcform) executes `arcform.yaml`. One **Run** → one version of each table. The step DAG:

1. **fetch**: ABS's `POA_2021_AUST.xlsx` (17.7 MB) and `Postal Area, Indexes, SEIFA 2021.xlsx` (1.3 MB). ABS answers 403 to a request with no `User-Agent`, so each fetch sends one, and now and then 502, which the retry covers.
2. **load** (`models/load.sql`): read both workbooks with DuckDB's excel extension, every cell as text so a code keeps its leading zero, and stage one row per Mesh Block, one per Postal Area and index, and one per area ABS left out of an index (see "What fails the run").
3. **poa**, **seifa** (`models/`): build each table. `poa` groups the Mesh Blocks by Postal Area; `seifa` sets the four index tables side by side and adds the unscored areas.
4. **check the tables against each other** (`checks/`): the two hold the same codes; for a Postal Area in one state, SEIFA's state is the one its Mesh Blocks give; and SEIFA's cross-border flag agrees with the Mesh Blocks.
5. **export**: write each table's zstd Parquet to `build/stage/`, ordered by `poa_code`.
6. **describe**: emit each descriptor from its Parquet, typed by finetype with the table's nominations and overrides applied.
7. **stamp**: write each published `build/<table>.parquet` with its finished descriptor in the footer, and `build/<table>.datapackage.json` beside it.
8. **validate**: gate each published Parquet against its `<table>.schema.finetype.json`.
9. **check before publishing**: `emit_descriptors` and `emit_seifa_poa_2021` read each table's published descriptor from the open lake to `build/published/` (the lake holds neither yet, so nothing is written and each stamp keeps its own `created`), each `validate_descriptor_*` step (`frictionless_validate@1`) validates its built descriptor through the Frictionless reference implementation, and the shared `check:` steps under `contracts/licence/` enforce the licence rules. `check_inputs_label_agreement`, `prepare_label_agreement` and the four `check_label_agreement_*` steps under `contracts/label_agreement/` hold each built descriptor, as a package named by its table, to strict label agreement against the lake's descriptors and `datasets/label-agreement.json`. `measure_published_rows` and `check_row_count_bound` hold each table's row count to within 10% of the last successful run's.
10. **publish** (`ducklake_write`): write the two tables into the open lake as one snapshot, each upserted on its key, with each descriptor in the lake's `meta` schema and a readable Parquet copy per table at `abs/<table>.parquet`.

Produces `build/poa_2021.parquet` (about 42 KB) and `build/seifa_poa_2021.parquet` (about 376 KB).

## The source and the release

Both workbooks are fixed releases at fixed addresses on abs.gov.au.

- **Postal Areas** are part of the Australian Statistical Geography Standard (ASGS) Edition 3, in effect from July 2021 to June 2026. ABS publishes them as an allocation file: one row per Mesh Block, the smallest area it defines, with the Postal Area each is allocated to. The file has 368,286 Mesh Blocks and 2,644 Postal Area codes. `release` is `ASGS Edition 3 (2021)`.
- **SEIFA 2021**, the Socio-Economic Indexes for Areas, was built from the 2021 Census and released on 27 April 2023. Its Postal Area workbook has one table per index. `release` is `SEIFA 2021`.

The Postal Areas are the 2021 ones and not the 2026 ones ABS has since published under ASGS Edition 4, because SEIFA 2021 and the 2021 Census are published on the 2021 areas. Taking the 2026 areas would be a new pair of tables, not a refresh of these: a Postal Area's code can mean a different area in another edition.

The Protocol uses no Australia Post data. The areas' outlines and centroids are in a table of their own, [`abs/poa_2021_outlines`](../poa_2021_outlines), built from ABS's boundary file.

## What a row is

**`abs/poa_2021`.** A Postal Area is the ABS's approximation of a postcode, built from whole Mesh Blocks, each allocated to the postcode that most of its population has. Its four digits are the postcode it stands for, so a postcode column joins to `poa_code`. It is not an Australia Post postcode: its outline does not match one exactly, postcodes with no street delivery (post office boxes, large volume receivers) have no Postal Area, and neither does a postcode whose Mesh Blocks were all allocated elsewhere.

- `area_sq_km` is the Mesh Blocks' areas summed and rounded to the four decimal places ABS prints. Measured on 2026-12-22, it equals the area in ABS's own boundary file for every one of the 2,641.
- `state` is the state or territory holding most of the area's Mesh Blocks, as ABS abbreviates it (`NSW`, `VIC`, `QLD`, `SA`, `WA`, `TAS`, `NT`, `ACT`, and `OT` for the Other Territories). A Mesh Block's state is the first digit of its code, 1 to 9 in that order. `states` lists every state the area lies in, the one with most Mesh Blocks first, so `state` is its first entry, and `crosses_state_border` is true for the 15 that lie in more than one, the same 15 ABS lists. A tie goes to the larger area, then the lower digit; the real file has none.
- Mesh Blocks are counted, not land, because ABS draws Mesh Blocks around dwellings, so the count follows where people live more closely than land does. Measured on 2026-12-22, counting puts every one of the 15 cross-border areas in the state its postcode belongs to. By land area four of them (`2611`, `2618`, `4377`, `4383`) would be `NSW`, where they have fewer Mesh Blocks over more land: `2611` has 510 Mesh Blocks in the ACT and 14 in New South Wales, and `4377` has 6 in Queensland and 4 in New South Wales. So `state` does not say where most of the land is.
- `uri` is ABS's linked-data identifier for the Postal Area. The allocation file prints each Mesh Block's identifier, not the Postal Area's, so `uri` is written by the same pattern (`.../asgsed3/POA/<code>`), which is the one ABS's boundary file prints for all 2,644 codes.
- ABS's three special purpose codes are not places and are left out: `9494` (no usual address), `9797` (migratory, offshore and shipping) and `ZZZZ` (outside Australia).

**`abs/seifa_poa_2021`.** One row per Postal Area with the four indexes side by side: the Index of Relative Socio-economic Disadvantage (`irsd_`), of Relative Socio-economic Advantage and Disadvantage (`irsad_`), of Economic Resources (`ier_`) and of Education and Occupation (`ieo_`). Each has ten columns: `_score`, `_rank`, `_decile` and `_percentile` within Australia, `_state_rank`, `_state_decile` and `_state_percentile` within the state, `_min_sa1_score` and `_max_sa1_score`, the range of scores among the Statistical Areas Level 1 the area is built from, and `_population_share_unscored`, the share of its population living in an SA1 with no score. Low is the disadvantaged end on every index: decile 1 is the most disadvantaged tenth of areas.

- ABS gave 14 Postal Areas no score in any index and three (`2624`, `5160`, `6106`) a score in IEO only. They are rows with their population and NULL where ABS gave no figure, so the table has the same 2,641 codes as `poa_2021`. The 14 also have NULL `state`, `crosses_state_border` and `caution`, since ABS lists them with a population only.
- `state` is ABS's, or `Cross Border` for the 15 cross-border areas, which have no within-state figures. Nor do the three Other Territories areas (`2899`, `6798`, `6799`): ABS prints `NA` for all 18, which is NULL here. ABS's explanatory notes say a cross-border area is assigned to one state for the within-state figures; the tables do not do that, and the table follows the tables.
- `_population_share_unscored` is a fraction from 0 to 1, as the workbook stores it, though ABS heads the column with a per cent sign.
- `caution` is ABS's flag that the area is not well represented by its SA1s (167 areas). The four index tables repeat an area's population, state and flags, and the Run checks that they agree before keeping one copy.
- No figure is recalculated. Scores keep the precision the workbook stores.

The descriptor of `seifa_poa_2021` declares the join to `poa_2021` under `x-joins`, the form this repository uses for a join between two hosted tables, with its cardinality (one to one) and the step that checks it. A `foreignKeys` entry would name a resource the one-table package does not hold.

## What fails the run

`load` refuses, naming the row:

- a header row of the allocation file, or a title, group heading or column heading row of SEIFA's Tables 2 to 6, that differs from the one measured;
- a Postal Area code that is neither four digits nor `ZZZZ`, or a Mesh Block with no code;
- a Mesh Block listed twice;
- a Postal Area's Mesh Block with no area, with an area that is not a number, or with a code that is not eleven digits starting 1 to 9;
- a Mesh Block identifier that is not ABS's linked-data address for that Mesh Block;
- a row below a SEIFA table's headings that is neither a Postal Area (a four-digit code) nor the copyright line, or a table that does not end in exactly one copyright line, which is how a cut-short or reworked sheet shows;
- a SEIFA figure of the wrong kind: a population or rank that is not a whole number, a score that is not a number, a decile outside 1 to 10, a percentile outside 1 to 100, a share outside 0 to 1, a state ABS does not use, a flag that is neither `Y` nor blank, a value in a spacer column, or within-state figures that are `NA` only in part;
- a Postal Area listed twice in one SEIFA table.

`poa` refuses a Postal Area whose area sums to nothing. `seifa` refuses index tables that disagree about an area's population, state or flags, an area Table 6 marks as unscored that an index table scores, and an area missing from an index table that Table 6 does not mark.

Three `check:` steps then hold the tables to each other and fail the run on any row: `check_seifa_codes_match_poa`, `check_seifa_state_matches_poa` and `check_seifa_border_matches_poa`. The second is what proves the reading of the Mesh Block code's first digit: for every Postal Area in one state that SEIFA scores, ABS's own state column agrees.

The data ranges are open at the bottom, so a row ABS adds is read, not dropped.

## Licence

ABS publishes its website material under Creative Commons Attribution 4.0 International, read at abs.gov.au on 2026-12-22. Each descriptor's `licenses` entry is `CC-BY-4.0`, with ABS's attribution line as `x-attribution` and the statement of Meridian's changes as `x-changes`, and each package description repeats its attribution line (see [`docs/licence-notices.md`](../../docs/licence-notices.md)):

- `poa_2021`: "Based on Australian Bureau of Statistics data: Australian Statistical Geography Standard (ASGS) Edition 3, Postal Areas 2021, © Commonwealth of Australia, from abs.gov.au, licensed under CC BY 4.0."
- `seifa_poa_2021`: "Based on Australian Bureau of Statistics data: Socio-Economic Indexes for Areas (SEIFA), Australia, 2021, Postal Area indexes, © Commonwealth of Australia, from abs.gov.au, licensed under CC BY 4.0."

The tables use neither the ABS logo nor the Commonwealth Coat of Arms, and nothing suggests ABS endorses them.

## Tests

`tests.yaml` holds the Protocol's tests, which `arc test` runs from this folder with the fixtures in `testdata/` (see `testdata/README.md`) and no network: a pass case over cut-down copies of the two workbooks, 28 Postal Areas chosen to cover a leading zero, cross-border areas, the Other Territories, the special purpose codes, areas with no score and with one index only, and the caution flag; a pass case for a dash in place of `NA`; nine refusals made by changing the allocation fixture in the test; ten refusals from a copy of the SEIFA fixture with one change each, since arc cannot rewrite a workbook of several sheets; and the pass case for the checks before publish.

## Publish

The last step, `publish` (arc's `ducklake_write@1`), writes `abs.poa_2021` and `abs.seifa_poa_2021` into the open lake (<https://openlake.meridian.online/>) as one snapshot. With all three of `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY` and `R2_ACCOUNT_ID` set, from a `.env` here (`cp .env.example .env`, fill it in; `.env` and its variants are gitignored) or from the environment, every `arc run` publishes live. `arc run --publish` only makes a missing credential fail the run instead of falling back. With any of the three unset, a plain `arc run` still succeeds: the step says it published locally, names the missing variables, and writes a lake into `build/lake/open.ducklake`. For local work, keep `.env` absent and the variables unset. Build and check on a branch with `arc run --force` and no credential; publish from `main` after the merge (see [`docs/publishing.md`](../../docs/publishing.md)). Readers need DuckDB 2.0 or later.

## Run

Needs the `arc` binary, `duckdb` with its `excel` extension (the `load` step installs it), `uv` (for the checks), and `finetype` with its DuckDB extension (`FINETYPE_DUCKDB_EXT`): `arc run`. The two downloads are about 19 MB together, and the full run takes about two minutes.

## The step list

<!-- protocol-steps: generated from arcform.yaml by scripts/check_protocol_readme.py — do not edit this block by hand -->

All 34 steps are `sql:` models, `check:` or `measure:` steps, or typed `op:` operators from the arcform catalog. This Protocol runs no opaque `command:`/shell step.

| # | Step | How it runs |
|---|---|---|
| 1 | `fetch_allocation` | `op: http_fetch@1` |
| 2 | `fetch_seifa` | `op: http_fetch@1` |
| 3 | `load` | `sql: models/load.sql` |
| 4 | `poa` | `sql: models/poa.sql` |
| 5 | `seifa` | `sql: models/seifa.sql` |
| 6 | `check_seifa_codes_match_poa` | `check: checks/seifa_codes_match_poa.sql` |
| 7 | `check_seifa_state_matches_poa` | `check: checks/seifa_state_matches_poa.sql` |
| 8 | `check_seifa_border_matches_poa` | `check: checks/seifa_border_matches_poa.sql` |
| 9 | `export_poa_2021` | `op: parquet_export@1` |
| 10 | `export_seifa_poa_2021` | `op: parquet_export@1` |
| 11 | `describe_poa_2021` | `op: datapackage_describe@1` |
| 12 | `describe_seifa_poa_2021` | `op: datapackage_describe@1` |
| 13 | `emit_descriptors` | `op: lake_descriptor@1` |
| 14 | `emit_seifa_poa_2021` | `op: lake_descriptor@1` |
| 15 | `stamp_poa_2021` | `op: parquet_export@1` |
| 16 | `stamp_seifa_poa_2021` | `op: parquet_export@1` |
| 17 | `validate_poa_2021` | `op: finetype_validate@1` |
| 18 | `validate_seifa_poa_2021` | `op: finetype_validate@1` |
| 19 | `validate_descriptor_poa_2021` | `op: frictionless_validate@1` |
| 20 | `validate_descriptor_seifa_poa_2021` | `op: frictionless_validate@1` |
| 21 | `check_inputs_licence` | `sql: models/check_inputs_licence.sql` |
| 22 | `check_licence_identifier` | `check: ../../contracts/licence/identifier.sql` |
| 23 | `check_licence_noncommercial_restriction` | `check: ../../contracts/licence/noncommercial_restriction.sql` |
| 24 | `check_licence_notices_table` | `check: ../../contracts/licence/notices_table.sql` |
| 25 | `check_licence_notice` | `check: ../../contracts/licence/notice.sql` |
| 26 | `check_inputs_label_agreement` | `sql: models/check_inputs_label_agreement.sql` |
| 27 | `prepare_label_agreement` | `sql: ../../contracts/label_agreement/prepare.sql` |
| 28 | `check_label_agreement_inputs_valid` | `check: ../../contracts/label_agreement/inputs_valid.sql` |
| 29 | `check_label_agreement_open_differences` | `check: ../../contracts/label_agreement/open_differences.sql` |
| 30 | `check_label_agreement_stale_reasons` | `check: ../../contracts/label_agreement/stale_reasons.sql` |
| 31 | `check_label_agreement_corrections` | `check: ../../contracts/label_agreement/corrections.sql` |
| 32 | `measure_published_rows` | `measure: measures/published_rows.sql` |
| 33 | `check_row_count_bound` | `check: ../../contracts/row_count/within_bound.sql` |
| 34 | `publish` | `op: ducklake_write@1` |

<!-- /protocol-steps -->
