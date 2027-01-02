# Analyses

Reproducible analyses of public datasets, each packaged as a self-contained [arcform](https://github.com/meridian-online/arcform) Protocol folder with its SQL models, checks, charts, and written report. For the Protocols that build and publish hosted datasets, see [`datasets/`](../datasets/); for local demonstrations on third-party files, see [`examples/`](../examples/README.md).

## Run an analysis

Each analysis runs with `arc` and DuckDB 2.0 or later, writes only to its git-ignored `build/` folder, and publishes nothing. To run `naive_match_trap` against the open lake (about 100 MB, no account or credential required) or run its offline fixture test suite:

```sh
cd analyses/naive_match_trap
arc run
```

```sh
cd analyses/naive_match_trap
arc test
```

You can also inspect the open-lake tables that `naive_match_trap` reads directly in DuckDB 2.0 or later without installing `arc`:

```sql
INSTALL ducklake;
INSTALL httpfs;
ATTACH 'ducklake:https://openlake.meridian.online/catalog/open.ducklake' AS meridian (READ_ONLY);

SELECT 'sec/company_tickers_exchange' AS dataset, count(*) AS rows FROM meridian.sec.company_tickers_exchange
UNION ALL
SELECT 'gleif/lei', count(*) FROM meridian.gleif.lei
UNION ALL
SELECT 'library/edgar_lei', count(*) FROM meridian.library.edgar_lei;
```

## Published analyses

| Analysis | Question | Data read | Report |
|---|---|---|---|
| [`naive_match_trap`](naive_match_trap/README.md) | What goes wrong when company names are matched by text alone? | `sec/company_tickers_exchange`, `gleif/lei`, `library/edgar_lei` | [`report.md`](naive_match_trap/report.md) |

## Standards for analyses

Every analysis folder in this directory meets five rules:

- **Public, non-personal data:** reads company or other non-personal sources that anyone can fetch, with no private credential and no committed file over 10 MB.
- **Checked headline figures:** derives every quoted figure from a named table, holds it with the Protocol's own `check:` steps and `tests.yaml`, and records the run date alongside each source's date.
- **Stated limits:** includes a "What this does not show" section describing what the data and method leave out.
- **Folder naming:** uses lowercase letters, digits, and underscores (`[a-z0-9_]+`).
- **Issue first:** propose a new analysis on an issue before opening a pull request; see [`CONTRIBUTING.md`](../CONTRIBUTING.md).
