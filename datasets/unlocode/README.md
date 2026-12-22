# `unece/unlocode` — UN/LOCODE trade and transport location codes

UNECE's UN/LOCODE, the United Nations Code for Trade and Transport Locations (UN/CEFACT Recommendation 16): one row per country and per location code, the five-character codes (`USNYC`, `NLRTM`, `SGSIN`) that shipping, customs, trade and logistics data use for ports, airports, rail and road terminals, inland clearance depots, border crossings and other places goods move through. Each location carries UNECE's name, with and without diacritics, any other names UNECE lists the code under, the subdivision it is in, its functions, its status, the date of its entry, its coordinates and UNECE's remarks. Each snapshot records the UN/LOCODE release it was built from. This directory holds the dataset's three orthogonal facets:

| File | Facet | Answers |
|---|---|---|
| `arcform.yaml` (+ `models/`) | **Protocol** — how it's made | run `arc run` → produces the Dataset |
| `build/datapackage.json` | **Descriptor** — what it is (built by `arc run`, not committed: the open lake holds the published copy) | schema, finetype labels, the code-list declaration, the licence notice |
| `../registry.json` (this dataset's entry) | **Address** — how it's found | stable `uid`, `unece/unlocode`, catalogue pointer |

## The Protocol

`arc run` (arcform) executes `arcform.yaml`. One **Run** → one Dataset version. The step DAG:

1. **fetch** — UNECE's release ZIP, the official release linked from <https://unlocode.unece.org/publications>.
2. **extract** — the code list's CSV files (`UNLOCODE CodeListPart1.csv` to `Part3.csv`) and `SubdivisionCodes.csv` from the ZIP's `release/csv/` folder.
3. **load** (`models/load.sql`) — read every line, check its shape, keep one row per code, and build one row per country and per location (see below). Reads `release` from the fetched URL.
4. **package** (`models/package.sql`) — add the search `corpus`, hand off the terminal table.
5. **export** — write the zstd Parquet to `build/stage/`, ordered by `code`.
6. **describe** — emit the descriptor from the Parquet, typed by finetype with `nominations.finetype.json` and `descriptor.overrides.json` applied.
7. **stamp_descriptor** — write the published `build/unlocode.parquet` with the finished descriptor in its footer, and `build/datapackage.json` beside it.
8. **check_code_list_*** — hold the published Parquet to the shared code-list contract (`../../contracts/code_list/*.sql`, see `docs/code-lists.md`).
9. **validate** — gate the published Parquet against `schema.finetype.json`.
10. **check before publishing** — `emit_descriptors` (arc's `lake_descriptor@1`) reads the open lake: every published table's descriptor to `build/lake_descriptors.json`, and this Protocol's own to `build/published/`, which the stamp reads to keep the lake's `created` when it writes the object the lake already serves. `validate_descriptor` (`frictionless_validate@1`) validates the built descriptor through the Frictionless reference implementation, and shared `check:` steps under `contracts/licence/` and `contracts/label_agreement/` enforce the licence and licence-notice rules and strict label agreement against the lake bundle. A failing check stops the run before publish.
11. **publish** — upsert `unece.unlocode` into the open lake on `code`, with its descriptor in the lake's `meta` schema and the readable copy at `unece/unlocode.parquet` (see *Publish*).

Produces `build/unlocode.parquet`.

<!-- protocol-steps: generated from arcform.yaml by scripts/check_protocol_readme.py — do not edit this block by hand -->

All 33 steps are `sql:` models, `check:` or `measure:` steps, or typed `op:` operators from the arcform catalog. This Protocol runs no opaque `command:`/shell step.

| # | Step | How it runs |
|---|---|---|
| 1 | `fetch_unlocode` | `op: http_fetch@1` |
| 2 | `extract_unlocode` | `op: archive_extract@1` |
| 3 | `load` | `sql: models/load.sql` |
| 4 | `package` | `sql: models/package.sql` |
| 5 | `export_unlocode` | `op: parquet_export@1` |
| 6 | `describe` | `op: datapackage_describe@1` |
| 7 | `emit_descriptors` | `op: lake_descriptor@1` |
| 8 | `stamp_descriptor` | `op: parquet_export@1` |
| 9 | `check_inputs_code_list` | `sql: models/check_inputs_code_list.sql` |
| 10 | `check_code_list_core_columns` | `check: ../../contracts/code_list/core_columns.sql` |
| 11 | `check_code_list_non_empty` | `check: ../../contracts/code_list/non_empty.sql` |
| 12 | `check_code_list_code_unique` | `check: ../../contracts/code_list/code_unique.sql` |
| 13 | `check_code_list_required_not_null` | `check: ../../contracts/code_list/required_not_null.sql` |
| 14 | `check_code_list_parent_present` | `check: ../../contracts/code_list/parent_present.sql` |
| 15 | `check_code_list_parent_null_below_top` | `check: ../../contracts/code_list/parent_null_below_top.sql` |
| 16 | `check_code_list_depth_step` | `check: ../../contracts/code_list/depth_step.sql` |
| 17 | `check_code_list_level_set` | `check: ../../contracts/code_list/level_set.sql` |
| 18 | `check_code_list_level_depth` | `check: ../../contracts/code_list/level_depth.sql` |
| 19 | `check_code_list_single_release` | `check: ../../contracts/code_list/single_release.sql` |
| 20 | `validate` | `op: finetype_validate@1` |
| 21 | `validate_descriptor` | `op: frictionless_validate@1` |
| 22 | `check_inputs_licence` | `sql: models/check_inputs_licence.sql` |
| 23 | `check_licence_identifier` | `check: ../../contracts/licence/identifier.sql` |
| 24 | `check_licence_noncommercial_restriction` | `check: ../../contracts/licence/noncommercial_restriction.sql` |
| 25 | `check_licence_notices_table` | `check: ../../contracts/licence/notices_table.sql` |
| 26 | `check_licence_notice` | `check: ../../contracts/licence/notice.sql` |
| 27 | `check_inputs_label_agreement` | `sql: models/check_inputs_label_agreement.sql` |
| 28 | `prepare_label_agreement` | `sql: ../../contracts/label_agreement/prepare.sql` |
| 29 | `check_label_agreement_inputs_valid` | `check: ../../contracts/label_agreement/inputs_valid.sql` |
| 30 | `check_label_agreement_open_differences` | `check: ../../contracts/label_agreement/open_differences.sql` |
| 31 | `check_label_agreement_stale_reasons` | `check: ../../contracts/label_agreement/stale_reasons.sql` |
| 32 | `check_label_agreement_corrections` | `check: ../../contracts/label_agreement/corrections.sql` |
| 33 | `publish` | `op: ducklake_write@1` |

<!-- /protocol-steps -->

## The source and the release

UNECE publishes UN/LOCODE twice a year as an official release, named for its year and its number in the year (`2025-1`), and between releases as a pre-release that changes as codes are approved. The table is built from the official release. UNECE's publications page links each release's ZIP as a job artifact of the release's tag on UN/CEFACT's GitLab (`opensource.unicc.org/un/unece/uncefact/vocab-locode/-/jobs/artifacts/2025-1/download?job=package-release`), so the address names the release and the files inside do not. `load` reads `release` from the `url:` line of the `.arcmeta` sidecar the fetch writes, and refuses a release whose year is not the year of the latest entry date in the files, so a URL moved to another release while the files are an older one's is refused rather than published under the wrong name. The pre-release (`/downloads/unlocode-latest.zip`) has no release name and may change before the release, so it is not used, and `load` refuses its URL.

A new release changes the fetch's URL in `arcform.yaml`, the ZIP's source in `descriptor.overrides.json`, the release in the licence entry's attribution line and the description that repeats it, and the counts the field descriptions quote. 2025-1 was still the latest official release on 2026-12-09; GitLab answered 404 for `2025-2`, `2026-1` and `2026-2`.

## What a row is

Each country UNECE heads in the code list is a row at depth 0, its code the two-letter country code (`US`) and its name as UNECE prints the heading (`UNITED STATES OF AMERICA (THE)`), without the heading's leading full stop. Each location is a row at depth 1 under its country, its `code` the five characters as data carries them (`USNYC`) and its `code_display` as UNECE prints them (`US NYC`).

**Reference entries are left out.** A line marked `=` (`Vienna = Wien`) points one name at another and carries no code; 52 in 2025-1.

**One row per code.** UNECE lists 139 codes in 2025-1 on more than one line, one per name: a place named in two languages (`Bruxelles (Brussel)`, and `Brussel (Bruxelles)` marked `#` as a name change), or an airport named for each city it serves in turn (`US TRI`, four lines). The row takes one line's values: the line marked `¦` (changed in this release) if there is one, then an unmarked line, then a `#` line; among those, the latest entry date, then the first name. The other lines' names go into `alternative_names`, and into `corpus` so the search finds a place under any of them. The run fails if the lines tied for first differ in anything but their names, since no rule then says which to publish; in 2025-1 only `US TRI` has a tie, three `¦` lines alike but for their names.

**The functions.** UNECE's function classifier is eight positions, each its digit or `-` (`1234----`): port, rail terminal, road terminal, airport, postal exchange office, multimodal function, fixed transport, border crossing; a `0` in the first position means the function is not known. `function_code` keeps it as printed and the eight `function_*` columns read one position each, so an analyst can select every port with `WHERE function_port`.

**Dates and coordinates.** `entry_date` is UNECE's YYMM date as a year and month (`2501` is `2025-01`; a two-digit year of 50 or more is in the 1900s). `coordinates` keeps UNECE's degrees and minutes as printed (`4042N 07400W`), and `latitude` and `longitude` give them in decimal degrees. Of the 93,067 coordinates in the 2025-1 table, 278 are kept in `coordinates` and given no latitude or longitude: 277 print 60 minutes or more (`3360S`), and one (`SA SAL`) has no hemisphere letter on its longitude.

**What is read only to be checked.** UNECE's IATA column is read to check its shape and is not in the table: IATA's code list is proprietary, so it is not republished, as for `library/ourairports`. A location code UNECE adopted from IATA (status `AI`) is UNECE's own code, published under UNECE's licence, and is kept.

**Subdivisions.** `subdivision_code` is UNECE's, the part of the ISO 3166-2 code after the country, and `subdivision_name` is joined from UNECE's subdivision list in the same release. In 2025-1, 3,238 locations carry a subdivision code the list does not name (1,001 in the Czech Republic, 789 in Norway), and their `subdivision_name` is NULL. Four lines print a subdivision that is not one to three letters or digits (`-`, `:05`), read as no subdivision.

**What fails the run.** A release that does not parse from the URL or disagrees with the files' dates; a line whose country is not two letters; a line with no location code that is neither a country heading nor a reference entry; a location code that is not three letters or digits (UNECE assigns some with a 0 or 1, such as `DE 9B0`, so digits are not limited to 2 to 9); a change mark, status or function position UNECE does not define; a date that is not YYMM; a location with no name; a location whose country has no heading, or a country with two; lines of one code that cannot be told apart; and more than 1% of the subdivisions, IATA codes or coordinates present being of the wrong shape, so a change of format is refused rather than published as gaps.

## Licence

UNECE's UN/LOCODE site states that all UN/CEFACT standards are free to use under CC BY 4.0. The descriptor's `licenses` entry is `CC-BY-4.0`, with the attribution line and the statement of Meridian's changes as `x-attribution` and `x-changes`, and the package description repeats the attribution line (see [`docs/licence-notices.md`](../../docs/licence-notices.md)). The table uses no UN emblem and does not suggest UNECE endorses it.

## Tests

`tests.yaml` holds the Protocol's tests, which `arc test` runs from this folder with the fixtures in `testdata/` (see `testdata/README.md`): a pass case over a cut-down copy of the 2025-1 ZIP, and eight refusals, each a ZIP or a sidecar with one change.

## Publish

The last step, `publish` (arc's `ducklake_write@1`), writes `unece.unlocode` into the open lake as one snapshot. With `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY` and `R2_ACCOUNT_ID` set, every `arc run` publishes live; otherwise into `build/lake/`, and `arc run --publish` fails instead. Build and check on a branch with `arc run --force` and no credential; publish from `main` after the merge with `arc run --publish` and the credential exported for that command only (see [`docs/publishing.md`](../../docs/publishing.md)).
