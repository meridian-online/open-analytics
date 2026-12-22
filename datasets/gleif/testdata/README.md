# Test fixtures for `gleif/lei`

Cut-down copies of the file the Protocol fetches, for the tests in `../tests.yaml`. GLEIF publishes the golden copy under CC0 1.0. Each zip holds a CSV under the member name GLEIF gives it, with GLEIF's own header (338 columns), quoting, line endings and row order; only rows were removed. arc places it at the path the fetch writes, so `extract_gleif` runs on it.

| Fixture | Stands in for | Kept |
|---|---|---|
| `gleif.csv.zip` | `fetch_gleif`, the golden copy published at 16:00 UTC on 21 December 2026 | 14 rows, listed below |
| `gleif_two_days.csv.zip` | `fetch_gleif`, in the test that only the newest CSV is read | The same CSV, and beside it the same 14 entities from the golden copy of 30 October 2026. GLEIF's zip holds one CSV; the folder it is unzipped into can hold several days' |
| `gleif_unknown_status.csv.zip` | `fetch_gleif`, in the test that an unknown status is refused | `gleif.csv.zip`'s CSV with SRC HOLDING's `PENDING_TRANSFER` written as `SUSPENDED`, which the register does not define |
| `gleif_repeated_lei.csv.zip` | `fetch_gleif`, in the test that an LEI on two rows is refused | `gleif.csv.zip`'s CSV with Apple's row repeated at the end |

The rows, by LEI:

| LEI | Entity | Why |
|---|---|---|
| `004L5FPTUREIWK9T2N63` | Hutchin Hill Capital, LP | A lapsed registration, and a comma in the name |
| `01ERPZV3DOLNXY2MLB90` | Libertyville Bank & Trust Company, National Association | A word in both the name and the city, and a one-character word |
| `04JRHFZC35VTDROHZ755` | GE Financing (Luxembourg) S.à r.l. | An inactive entity with a retired registration |
| `097900BEMB0000006078` | Maltech Hungária | Accents in the name and the city |
| `097900BEMJ0000006171` | МАТАДОР Аутомотив Рус | A name and city in Cyrillic, with quotes in the name |
| `097900BFHV0000029836` | UAB "ŽEMĖS VYSTYMO FONDAS 8" | Accents and quotes in the name |
| `15959RAOLM6KJE7LMY31` | SRC HOLDING ApS | A registration pending transfer in December and lapsed in October |
| `2138002PSGGX4ASGWE37` | BEVIKON | A registration pending archival, and a name in Greek |
| `22210050HO1XCNHKZO42` | P | A one-character name |
| `2549000SDEBJ3CIMSK85` | BlueDot 2032 Fixed Maturity Bond Fund | An issued registration whose entity status is the string `NULL` |
| `9598003HPMBB3EZBB420` | LASFORMAÇÃO | A duplicate registration with no jurisdiction |
| `9598003ZY2UWLVYL0Q81` | ARIDOS MENGIBAR UK LIMITED | An annulled registration with no jurisdiction |
| `HWUPKR0MPOU8FGXBT394` | Apple Inc. | A jurisdiction with a subdivision, `US-CA` |
| `O2RNE8IBXP4R0TD8PU41` | SOCIETE GENERALE | First registered at midnight at +02:00, which is the day before in UTC; its renewal date moved between the two golden copies |

The lake fixtures need regenerating when a table they hold is republished with different declarations:

| Fixture | Stands in for | Kept |
|---|---|---|
| `lake_descriptors.json` | `emit_descriptors`, the bundle of every published table's descriptor | The shared copy of `scripts/testdata/lake_descriptors.json`, which `scripts/test_emit_descriptor.py` holds every Protocol's copy to |
| `published/gleif.lei.datapackage.json` | `emit_descriptors`' `out`, the table's finished descriptor as the lake holds it, which the stamp step carries `created` from | That table's entry in `lake_descriptors.json`, copied out. Its `hash` is the published file's, which a build of the fixture's rows never matches, so the stamp keeps the `created` that `describe` wrote |
| `described.json` | `describe`, in the test that runs the check before publish for real | The descriptor of `gleif.lei`, as it is in `lake_descriptors.json`. finetype infers a descriptor from the rows it reads, so on the fixture's rows it can label columns differently from the full table, and the label check would refuse that descriptor for a reason that is not a defect |
| `lake_descriptors_none.json` | `emit_descriptors`' `all`, in the tests that let `describe` run on the fixture's rows | An empty object: a lake holding no other table, so label agreement compares the build with nothing but itself |
