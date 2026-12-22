# Test fixtures for `zcta_2020`

Cut-down copies of the twelve Census files the Protocol fetches, downloaded on 2026-12-22, for the tests in `../tests.yaml`. Each keeps Census's header line and its lines exactly as Census prints them (ASCII, `|`-delimited, LF line endings), in Census's order; only lines were removed.

| Fixture | Stands in for | Kept |
|---|---|---|
| `2026_Gaz_zcta_national.csv` | `extract_gazetteer`, Census's `2026_Gaz_zcta_national.txt` | 23 of the 33,791 ZCTAs: the 20 below, and three the ACS has no line for, `00802` (U.S. Virgin Islands), `11717` (New York) and `96910` (Guam, whose longitude Census prints with a plus sign). `10001`, `11717` and `14169` have no water, which Census prints as `0` square metres and `0.` square miles |
| `gazetteer.zip` | `fetch_gazetteer`, `2026_Gaz_zcta_national.zip` | `2026_Gaz_zcta_national.csv` under Census's member name, `2026_Gaz_zcta_national.txt`, so `extract_gazetteer` runs on it |
| `acsdt5y2024-<table>.csv`, eleven files | `fetch_<table>`, Census's `acsdt5y2024-<table>.dat` for B01003, B01002, B11001, B19013, B19301, C17002, B25001, B25003, B25077, B25064 and B15003 | every column of the table, for the 20 ZCTAs below where the table has a line for them, and for the first line of each of six other summary levels: the nation (`0100000US`), a state (`0400000US01`), a county (`0500000US01001`), a place part (`1550000US0100100017`), a place (`1600000US0100100`) and a school district (`9700000US0100001`), which sorts after the ZCTAs. The build must leave those six out |

The 20 ZCTAs, and what each is there for:

| ZCTA | Why |
|---|---|
| `00601` | Puerto Rico, a code with leading zeros; the row the pass case checks in full |
| `00627`, `23662` | `-555555555` as B01003's margin of error, a controlled estimate; `00627` has it in B15003's too |
| `00934` | no line in B19301; `-666666666` and `-222222222` in three medians |
| `00950` | no residents: every count is 0 and every median `-666666666` with a margin of `-222222222` |
| `01741`, `33109` | median household income at the top of Census's range, `250001`, with a margin of `-333333333`; `33109` has its home value at the top too |
| `12483` | median household income at the bottom, `2499`; no line in B19301 |
| `90210` | median home value at the top, `2000001` |
| `14169` | median home value at the bottom, `9999` |
| `02109`, `94105` | median gross rent at the top, `3501` |
| `05903` | median gross rent at the bottom, `99` |
| `26631` | a small ZCTA whose margins exceed its estimates |
| `02138`, `10001`, `60601`, `96701`, `99501`, `99929` | ordinary rows in Massachusetts, New York, Illinois, Hawaii and Alaska; `99929`'s land area does not fit in 32 bits |

So B19301's fixture has 18 ZCTA lines and every other table's 20. The four sentinels that occur in the ZCTA lines of the columns the build reads are all here; the other two, `-888888888` and `-999999999`, do not occur in them, and a test writes them in.

The fixtures are named `.csv` so `arc test` can rewrite them for a `break:`; arc places each at the path its step writes, which is where `load.sql` reads it and takes the vintage from the name. If `2026_Gaz_zcta_national.csv` changes, rebuild the zip from it: copy it to `2026_Gaz_zcta_national.txt` in an empty folder and run `zip -X gazetteer.zip 2026_Gaz_zcta_national.txt` there.

The lake fixtures:

| Fixture | Stands in for | Kept |
|---|---|---|
| `lake_descriptors.json` | `emit_descriptors`' `all`, the bundle of every table the lake holds, table name to descriptor, which the label check before publish compares this build against | The same bundle as `../../naturalearth/testdata/lake_descriptors.json`. It holds neither of this Protocol's tables, which the lake does not hold yet. None of its tables can go: `datasets/label-agreement.json` pins values from every one of them, and a pinned value that goes missing is a stale reason, which fails the check |
| `published/census.zcta_2020.datapackage.json`, `published/census.acs_zcta.datapackage.json` | `emit_descriptors`' and `emit_acs_zcta`'s `out`, each table's finished descriptor as the lake holds it, which its stamp step carries `created` from | A placeholder naming the table's one resource with no `hash` or `created`: `parquet_export` needs a descriptor with a resource there, and one without either carries nothing, so each stamp keeps the `created` that `describe` wrote |

No test fixtures a `describe` or a stamp step. Every column of both tables carries a nominated finetype label, so `describe` gives the fixture's few rows the labels it gives the full tables, and each test runs both steps for real.

`zcta_2020.described.json` and `acs_zcta.described.json` are the descriptors a full build wrote for the two tables (`build/<table>.datapackage.json`). No test here reads them: `scripts/test_check_label_agreement.py` lays them out beside the lake's descriptors, so the shipped label-agreement reasons are held to these tables before their first publish. Copy them again from a full run after a change to an overrides or nominations file.
