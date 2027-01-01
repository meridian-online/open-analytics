# Test fixtures for `ons/postcodes_gb`

Cut-down copies of four files from the ONS Postcode Directory's ZIP for November 2026 (`ONSPD_NOV_2026.zip`), downloaded on 2026-12-22, for the tests in `../tests.yaml`.

Contains OS data © Crown copyright and database right 2026. Contains Royal Mail data © Royal Mail copyright and database right 2026. Source: Office for National Statistics licensed under the Open Government Licence v.3.0.

| Fixture | Stands in for | Kept |
|---|---|---|
| `onspd.csv` | `extract_postcodes`, ONS's `Data/ONSPD_NOV_2026_UK.csv` | ONS's header line and 281 rows: 266 of ONS's rows for England (192), Scotland (37) and Wales (37), and 15 invented rows for the areas the table leaves out (see below) |
| `onspd.zip` | `fetch_onspd`, ONS's `ONSPD_NOV_2026.zip` | Four members under ONS's names: `onspd.csv` as `Data/ONSPD_NOV_2026_UK.csv`, and the three name lookups under `Documents/`, so both extract steps run on it |
| `staged_with_bt_row.parquet` | `export_postcodes_gb`'s output, in the test of `check_no_excluded_rows` | Three rows in the table's columns: `SW1A 1AA` and `EH1 1YZ` as the Protocol builds them, and a copy of the first under the invented postcode `BT98 9ZA` |

## The national file

ONS's 266 rows were chosen from the 2,655,278 of England, Scotland and Wales so that every case the load handles is present: one row for each combination of country, region, grid quality, user type and live or terminated that ONS's file holds; two for each rural-urban class in each country; two for each shape of postcode in each country (which brings in a terminated `NPT` postcode of Newport); and thirteen named ones, among them `SW1A 1AA`, `GIR 0AA` (the old Girobank postcode, which has no position), `TR21 0AA` (a northing below 100,000, zero-padded in the source) and `ZE2 9AA` (a northing above 999,999). Fourteen of the 266 have no position. Within a group the row kept is the first in the order of a hash of the postcode.

Each kept row is ONS's line with its quoting (every field quoted but `lat`, `long`, `imd20ind` and `imd25ind`), in ONS's order, UTF-8 with CRLF line endings, with one change: the five columns the Protocol never reads, `oac01ind`, `oac11ind`, `oac21ind`, `imd20ind` and `imd25ind`, are emptied (ONS's own blank and `0`), so the fixture does not republish them. All 55 columns are still in the header.

## The invented rows

The table must hold no row for Northern Ireland, the Channel Islands or the Isle of Man, and the tests need such rows in the source to show the load leaves them out and refuses a file that mislabels one. Northern Ireland's rows are outside ONS's open licence, and ONS states nothing about the Crown Dependencies' rows, so the fixture holds none of ONS's. It holds 15 invented rows instead, under postcode districts ONS's file does not use:

- `BT98 9ZA` to `BT98 9ZF`, country code `N92000002`. Three have an invented position and invented `N`-prefixed area codes (district `N09000099`); three have no position, as ONS writes one (`lat` 99.999999, `long` 0.000000, grid quality 9).
- `GY98 9ZA` to `GY98 9ZC` and `JE98 9ZA` to `JE98 9ZC`, country code `L93000001`, and `IM98 9ZA` to `IM98 9ZC`, country code `M83000003`: no position, and ONS's pseudo codes (`L99999999`, `M99999999`, `ZZZ9`) in every area column, which is how ONS's file writes those areas.

## The name lookups

- `Documents/CTRY Country names and codes UK as at 05_25.csv` and `Documents/RGN Region names and codes EN as at 05_25.csv` are ONS's files whole, byte for byte. The country file keeps its seven blank columns and its blank lines.
- `Documents/LAD Local Authority District names and codes UK as at 04_25.csv` is ONS's header and the 143 districts the kept rows use, with ONS's byte order mark and CRLF line endings, and one invented line, `N09000099,Invented district (fixture only),`, the district of the invented BT rows. ONS's file lists Northern Ireland's districts too; none of them is kept.

If `onspd.csv` changes, rebuild `onspd.zip` so that its `Data/ONSPD_NOV_2026_UK.csv` is the same file.

## The lake fixtures

| Fixture | Stands in for | Kept |
|---|---|---|
| `lake_descriptors.json` | `emit_descriptors`, the bundle of every published table's descriptor | The same bundle every Protocol keeps (`scripts/test_lake_fixtures.py` holds the copies alike), `ons.postcodes_gb` among it |
| `published/ons.postcodes_gb.datapackage.json` | `emit_descriptors`' `out`, the table's descriptor as the lake holds it | The lake's copy of the descriptor, as `arc lake descriptor ons.postcodes_gb` emitted it after the first publish on 2026-12-22, which the stamp step carries `created` from. Its `hash` is the full table's, which no fixture build matches, so the stamp keeps the `created` that `describe` wrote |
| `lake_descriptors_none.json` | `emit_descriptors`' `all`, in the first pass case, which lets `describe` run on the fixture's rows | An empty object: a lake holding no other table, so label agreement compares the build with nothing but itself |
| `described.json` | `describe`, in the last pass case | The descriptor `describe` wrote on a full run over ONS's file (`build/stage/described.json`), copied on 2026-12-22. finetype infers a descriptor from the rows it reads, so the checks before publish read the full table's descriptor, not one inferred from 266 rows. Copy it again after a change to `descriptor.overrides.json` or `nominations.finetype.json` and a full run |
