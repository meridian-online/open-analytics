# The naive-match trap

What goes wrong when company names are matched by text alone: every company in `sec/company_tickers_exchange` looked up by name in `gleif/lei`, and the answers set against the `library/edgar_lei` crosswalk.

The findings, and what they do not show, are in [report.md](report.md). The charts are in `charts/`, arranged in `dashboards/naive_match_trap.yaml`.

## Run it

```sh
arc run     # reads the open lake, about 100 MB; no account or credential
arc test    # the same steps on testdata/, no network
```

You need `arc` on `PATH` and DuckDB 2.0 or later. Then open this folder in Brightfield 0.1.10 or later to see the charts and the steps behind them. A run writes only to `build/`, which is git-ignored, and publishes nothing.

## What holds the figures

- **`figures.csv`** holds each count `report.md` and the chart titles quote. `check_headline_figures` stops a run whose `headline_figures` table differs from it in any row.
- **`arc test`** runs the same check on real rows cut from the sources, so CI holds the figures without the network. It cannot see a rule changed to match LEI records the cut leaves out; `arc run` can.
- **The input is pinned.** `models/read_lake.sql` reads the open lake at snapshot 39. The `sources` table records the snapshot, the date each table was published and the date it was read.

## How the names are compared

Each rule ignores more than the one before it, so it can only add matches: the exact text; then case; then accents and punctuation; then legal suffixes at the end of the name. Letters of every script are kept. Dropping all but ASCII letters would turn 北京ABB开关有限公司 into "abb" and overstate the ambiguity.

The crosswalk's `authoritative` links come from official registrations. Its `confirmed` links are themselves name matches, so only the `authoritative` ones are used to call a match right or wrong. `candidate` and `ambiguous` rows are not counted as links.

## Moving to a newer snapshot

1. Change the snapshot number everywhere `models/read_lake.sql` names it, and in `arcform.yaml` and this file, and run `arc run`. `check_headline_figures` fails and lists what moved.
2. Copy the `headline_figures` table to `figures.csv`, then run `testdata/cut_fixtures.sql` to cut new fixtures.
3. Rewrite the findings with `arc report write`, the titles of `charts/match_outcomes.yaml` and `charts/registered_outcomes.yaml`, and the dates and names in `tests.yaml`.

## Licences

The SEC's ticker list is a US government work in the public domain. GLEIF's register and the crosswalk are CC0 1.0. The files in `testdata/` are cut from those three.

## The step list

<!-- protocol-steps: generated from arcform.yaml by scripts/check_protocol_readme.py — do not edit this block by hand -->

All 15 steps are `sql:` models, `check:` or `measure:` steps, or typed `op:` operators from the arcform catalog. This Protocol runs no opaque `command:`/shell step.

| # | Step | How it runs |
|---|---|---|
| 1 | `read_lake` | `sql: models/read_lake.sql` |
| 2 | `sources` | `sql: models/sources.sql` |
| 3 | `listed_companies` | `sql: models/listed_companies.sql` |
| 4 | `name_keys` | `sql: models/name_keys.sql` |
| 5 | `name_matches` | `sql: models/name_matches.sql` |
| 6 | `crosswalk_links` | `sql: models/crosswalk_links.sql` |
| 7 | `company_outcomes` | `sql: models/company_outcomes.sql` |
| 8 | `check_every_company_once` | `check: checks/every_company_once.sql` |
| 9 | `outcomes_by_rule` | `sql: models/outcomes_by_rule.sql` |
| 10 | `linked_outcomes` | `sql: models/linked_outcomes.sql` |
| 11 | `registered_outcomes` | `sql: models/registered_outcomes.sql` |
| 12 | `mismatches` | `sql: models/mismatches.sql` |
| 13 | `shared_names` | `sql: models/shared_names.sql` |
| 14 | `headline_figures` | `sql: models/headline_figures.sql` |
| 15 | `check_headline_figures` | `check: checks/headline_figures.sql` |

<!-- /protocol-steps -->
