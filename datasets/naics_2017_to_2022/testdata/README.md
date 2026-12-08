# Test fixtures for `census/naics_2017_to_2022`

Cut-down copies of the two Census workbooks the Protocol fetches, downloaded on 2026-11-17 and cut with `openpyxl`, for the tests in `../tests.yaml`. Each keeps Census's sheet name, its title and header rows and its rows exactly as Census stores them, codes as numbers and text with its spaces; only rows were removed.

| Fixture | Stands in for | Kept |
|---|---|---|
| `naics_2017_to_2022.xlsx` | `fetch_concordance`, Census's `2017_to_2022_NAICS.xlsx` | the title, note and header rows and ten pairings: 111110, 112120 (with Census's cell of whitespace in column E) and 721310 (whose titles end in spaces), one to one; 212111, 212112 and both pieces of 212113, the split that feeds the 212114 and 212115 merges; 334613 and 334614 (whose 2017 title ends in a space), the 334610 merge; and 531120, with Census's `excpet` |
| `naics_descriptions.xlsx` | `fetch_naics`, Census's `2022_NAICS_Descriptions.xlsx` | 30 rows: the seven 2022 codes those pairings name, every code above them, and the sector range 31-33 |

The lake fixtures were emitted from the open lake on 2026-11-17 with `python scripts/emit_descriptor.py --all --bundle <file>`, from the repository root, with `census.naics_2022` replaced on 2026-11-18 by the descriptor its Protocol builds on the code-list contract, which the lake has published since snapshot 19, and need regenerating when a table they hold is republished with different declarations:

| Fixture | Stands in for | Kept |
|---|---|---|
| `lake_descriptors.json` | `emit_descriptors`, the bundle of every published table's descriptor | Every table the lake holds: the twelve published with a `<slug>/datapackage.json`, and the eight published with per-table descriptors (the six SOC tables, `naturalearth.countries_110m` and `naturalearth.country_names`), which the label check before publish compares as packages named by their tables. None can go: `datasets/label-agreement.json` pins values from every one of them, and a pinned value that goes missing is a stale reason, which fails the check |
| `published/<schema.table>.datapackage.json` | `emit_descriptors`' `out`, the table's finished descriptor as the lake holds it, which the stamp step carries `created` from | That table's entry in `lake_descriptors.json`, copied out. Its `hash` is the published file's, which a build of the fixture's rows never matches, so the stamp keeps the `created` that `describe` wrote |
| `described.json` | `describe`, in the test that a repeated pairing is refused | The lake's descriptor of `census.naics_2017_to_2022`, as it is in `lake_descriptors.json`. arc's describe step refuses a descriptor that does not hold over the rows it reads, and finetype's reading of the fixture's few rows does not, so the run would stop at `describe` before the check the test is about |
