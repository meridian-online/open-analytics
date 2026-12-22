# Test fixtures for `sec/company_tickers_exchange`

A cut-down copy of the file the Protocol fetches, downloaded on 2026-12-16, for the tests in `../tests.yaml`. It keeps the SEC's JSON shape (`data`, then `fields`), its compact serialisation and its row order; only rows were removed. arc places it at the path the fetch writes.

| Fixture | Stands in for | Kept |
|---|---|---|
| `edgar.json` | `fetch_edgar`, the SEC's `company_tickers_exchange.json` | 13 rows, listed below |
| `edgar_cik_text.json` | `fetch_edgar`, in the test that a CIK which is not a number is refused | `edgar.json` with Apple's CIK written as the string `"CIK0000320193"` |

The rows, by ticker:

| Ticker | Company | Why |
|---|---|---|
| AAPL | Apple Inc. | A Nasdaq listing |
| BRK-B, BRK-A | BERKSHIRE HATHAWAY INC | One CIK under two tickers, not next to each other in the file |
| BA, BA-PA | BOEING CO | One CIK under two tickers |
| KO, DIS | COCA COLA CO, Walt Disney Co | NYSE listings the crosswalk's fixture also holds |
| PCCYF | PETROCHINA CO LTD | An OTC listing |
| CBOE | Cboe Global Markets, Inc. | A CBOE listing |
| CFR | CULLEN/FROST BANKERS, INC. | A TXSE listing, with a slash in the name |
| BJ | BJ's Wholesale Club Holdings, Inc. | An apostrophe in the name |
| AIR | AAR CORP | The lowest CIK in the file, 1750 |
| CORE | Core Specialty Insurance Holdings, Inc. | No exchange: the SEC writes `null` |

The lake fixtures need regenerating when a table they hold is republished with different declarations:

| Fixture | Stands in for | Kept |
|---|---|---|
| `lake_descriptors.json` | `emit_descriptors`, the bundle of every published table's descriptor | The shared copy of `scripts/testdata/lake_descriptors.json`, which `scripts/test_emit_descriptor.py` holds every Protocol's copy to. None of its tables can go: `datasets/label-agreement.json` pins values from every one of them, and a pinned value that goes missing is a stale reason |
| `published/sec.company_tickers_exchange.datapackage.json` | `emit_descriptors`' `out`, the table's finished descriptor as the lake holds it, which the stamp step carries `created` from | That table's entry in `lake_descriptors.json`, copied out. Its `hash` is the published file's, which a build of the fixture's rows never matches, so the stamp keeps the `created` that `describe` wrote |
| `described.json` | `describe`, in the test that runs the check before publish for real | The descriptor of `sec.company_tickers_exchange`, as it is in `lake_descriptors.json`. finetype infers a descriptor from the rows it reads, so on the fixture's rows it can label columns differently from the full table, and the label check would refuse that descriptor for a reason that is not a defect |
| `lake_descriptors_none.json` | `emit_descriptors`' `all`, in the tests that let `describe` run on the fixture's rows | An empty object: a lake holding no other table, so label agreement compares the build with nothing but itself |
