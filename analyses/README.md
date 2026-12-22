# Analyses

Meridian's own analyses of public sources, one [arcform](https://github.com/meridian-online/arcform) Protocol folder each, with its charts and its report inside. `../datasets/` holds the Protocols that publish a dataset, and `../examples/` the demonstrations on third-party files.

| Analysis | Question | Data read |
|---|---|---|
| [`naive_match_trap`](naive_match_trap/README.md) | What goes wrong when company names are matched by text alone? | `sec/company_tickers_exchange`, `gleif/lei`, `library/edgar_lei` |

Each analysis here:

- reads company or other non-personal data that anyone can fetch, with no private credential and no local file over 10 MB;
- takes each headline figure from a named table, holds it with the Protocol's own checks and tests, and gives the run date and each source's date;
- says in a "What this does not show" section what its data and method leave out.

A folder is named with lowercase letters, digits and underscores.
