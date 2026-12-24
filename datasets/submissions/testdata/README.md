# Test fixtures for `sec/submissions`

ZIPs in the shape of SEC's `submissions.zip`, each file dated 2026-12-23. **No fixture holds a real person's record.** The companies' records are SEC's, cut to the fields the table reads and four filings each, with no address or phone number; the other filers are invented, with CIKs from 9900000001 that SEC has not assigned.

- `submissions.zip`: eight companies (Apple, Alphabet, Chase General, Hugoton Royalty Trust, Kolasco, Nutri System, Presto Food & Beverage and Volkswagen's American depositary receipts) and fifteen invented filers the rule leaves out: two with no SIC code or `0000`; a person, an adviser and a manager that file only forms that do not show an issuer; three people with a SIC code and an issuer's form, one named in SEC's `LAST FIRST M` form, one with a full middle name and one with none; five whose names hold only one word, a word that is also a person's name (`ASPEN`, `SOLANA`), or a company word only in the surname's place (`CO`, `BANK`); and two test filers. It also has an overflow file and SEC's `placeholder.txt`, which are not read.
- `submissions_bad_cik.zip`: Apple's CIK is not a number.
- `submissions_wrong_cik.zip`: Apple's CIK is not the one its file is named for.
- `submissions_bad_sic.zip`: Apple's SIC code has three digits.
- `submissions_no_name.zip`: Apple has a ticker and no name.
- `submissions_no_filers.zip`: only the overflow file and `placeholder.txt`.
- `staged_with_person.parquet`: Apple's row and an invented person's (`BANK SAMPLE Q`, whose only company word is in the surname's place), for the check on the exported file.
- `staged_with_no_name.parquet`: Apple's row and one with no name, for the same check.
- `edgar.parquet`: the rows for Apple and Alphabet in the lake's copy of `sec/company_tickers_exchange` on 2026-12-24, for the join to it.
- `edgar_disjoint.parquet`: Microsoft's row from the same copy, a company `submissions.zip` does not hold.
- `edgar_gleif.parquet`: the rows for Apple, Alphabet and Volkswagen in the lake's copy of `library/edgar_lei` on 2026-12-24, and one fund series, for the join to it.
- `edgar_gleif_disjoint.parquet`: the same three companies' rows moved to the fund series' key type, and Microsoft's under `cik`.
- `published/sec.submissions.datapackage.json`: stands in for the lake's copy of the descriptor, which the stamp step carries `created` from. It is the lake's copy, as `scripts/emit_descriptor.py sec.submissions` emitted it after the first publish on 2026-12-24. Its `hash` is the full table's, which no fixture build matches, so the stamp keeps the `created` that `describe` wrote.
- `lake_descriptors.json`: stands in for the bundle of every table the lake holds, which the label check before publish compares this build against. It is the same bundle as `../../ourairports/testdata/lake_descriptors.json`.
- `lake_descriptors_none.json`: a lake holding no other table, for the tests that let `describe` run on the fixture's few rows.
- `described.json`: `describe`'s output from the full build of 2026-12-23, with the `x-joins` text of the current overrides, for the test that holds the full table's descriptor to every check before publish.
