Match company names by text alone and you lose either way: a strict rule misses most companies, and a loose one stops telling you which company you have. We looked up 7,944 companies from the US SEC's ticker list in GLEIF's register of 3,526,561 legal entity identifiers (LEIs), by name only, under four rules from strict to loose. We then set the answers against Meridian's EDGAR to LEI crosswalk, which links 4,931 of those companies to an LEI.

**A strict match misses most of them.** Comparing the exact text returns the crosswalk's LEI for 1,049 of the 4,931, about one in five. The SEC writes "KROGER CO" and GLEIF writes "THE KROGER CO.", and a computer sees two different names.

**A loose match gives several answers.** Ignoring case, accents and punctuation raises that to 3,122. Ignoring endings such as "Inc", "Ltd" and "SA" as well finds 407 more, and makes 439 more ambiguous, with two or more LEI records fitting one name. "Orion S.A." fits 29 records, "ABB LTD" 18 and "AbbVie Inc." 10. Leaving out retired, duplicate and annulled records does not cure it: 460 of the 557 ambiguous companies on the whole ticker list stay ambiguous.

**Sometimes the one answer is the wrong company.** Under the loosest rule, 16 companies get a single match that is not the crosswalk's LEI. Nothing in the result warns you:

| Company looked up | The only name match | Country |
|---|---|---|
| KROGER CO | Kröger AG | Germany |
| ELI LILLY & Co | Eli Lilly SA | Switzerland |
| BRISTOL MYERS SQUIBB CO | BRISTOL MYERS SQUIBB S.A. | Spain |
| KOREA FUND INC | Korea Fund | Luxembourg |

**When a name gives a single answer, it is usually right.** For 422 companies the LEI is known from an official registration and not from a name. The loosest rule gives one answer for 327 of them, and 324 are right. It gives several answers for 39 and none for 56. So the trap is less a flood of wrong answers than the gaps, the ties, and a few errors that look like every other row.

### What this does not show

- **How often name matching is wrong in general.** Only the 422 registered companies allow a match to be marked right or wrong, and 413 of them are funds, whose long and distinctive names are easier to match than an operating company's.
- **That the crosswalk is always right.** For the other 4,509 companies the crosswalk's own link is an exact match on a more carefully cleaned name, so agreeing with it is not independent proof. It has errors: it links ESG Inc. to a Korean investment fund with "ESG" in its name, one of the 16 differences counted above.
- **That a company with no match was missed.** The crosswalk has no link for 3,013 of the 7,944 companies. Some have no LEI, and some have one the crosswalk has not found. They are left out of the main chart.
- **Every listed company.** The SEC's list covers ticker symbols it associates with its filers, and the SEC does not guarantee its accuracy or scope.
- **What a better matcher could do.** The four rules are the simple ones people reach for first. They use no address, country, former name or fuzzy score.
- **Today's registers.** The LEI register was published to Meridian's open lake on 13 December 2026, and the ticker list and the crosswalk on 16 December 2026. The figures were read from lake snapshot 39 on 21 December 2026 (UTC) and do not move when those tables refresh.

Next, the same comparison with country added to the name would show how much of the ambiguity one more field removes.

Hugh Cameron is responsible for this analysis. An AI agent (Claude) built the Protocol and drafted this report.

## How this was derived

1. `read_lake`: Read the SEC ticker list, GLEIF's LEI register and the crosswalk's company links from the open lake at snapshot 39 (reaches the network, about 100 MB) (success), made `build/crosswalk.parquet`, `build/lei.parquet`, `build/listed.parquet`, `build/sources.parquet`
2. `sources`: One row per source: its rows, the lake snapshot read, the date that table was last published, and the date it was read (success), made `sources` (3 rows)
3. `listed_companies`: One row per company in the SEC ticker list, since a company with several listed securities has several rows (success), made `listed_companies` (7944 rows)
4. `name_keys`: Write each name the four ways the rules compare it, from the exact text to the name without its legal suffix, keeping the LEI records that share a name with a listed company (success), made `name_keys` (13019 rows)
5. `name_matches`: Every pair of a listed company and an LEI record whose names are equal under a rule (success), made `name_matches` (12152 rows)
6. `crosswalk_links`: The LEIs the crosswalk asserts for each listed company, and those among them that rest on an official registration instead of a name (success), made `crosswalk_links` (4931 rows)
7. `company_outcomes`: What each rule returns for each company (one match, several or none), and whether the crosswalk agrees (success), made `company_outcomes` (31776 rows)
8. `check_every_company_once`: Each company has exactly one outcome under each rule (success)
9. `outcomes_by_rule`: Companies counted by rule and outcome, apart for those the crosswalk links to an LEI and those it does not (success), made `outcomes_by_rule` (28 rows)
10. `linked_outcomes`: The count the main chart draws: only the companies the crosswalk links, so a company with no LEI is not counted as a miss (success), made `linked_outcomes` (16 rows)
11. `registered_outcomes`: The same count for the companies whose LEI is known from an official registration, the only ones where a name match can be marked right or wrong (success), made `registered_outcomes` (14 rows)
12. `mismatches`: The companies whose only match under the loosest rule is a different LEI from the crosswalk's, with both names (success), made `mismatches` (16 rows)
13. `shared_names`: The listed companies whose name fits the most LEI records once the legal suffix is ignored (success), made `shared_names` (15 rows)
14. `headline_figures`: Every figure the report quotes, one row each (success), made `headline_figures` (50 rows)
15. `check_headline_figures`: Each figure is the one committed in figures.csv, which the report was written from (success)

## Charts

Findings are checked against the Protocol's current database, not the run's.

- `charts/match_outcomes.yaml`: Ignoring "Inc" and "Ltd" finds 407 more companies and makes 439 more ambiguous
- `charts/registered_outcomes.yaml`: Name matches checked against 422 official registrations, nearly all of them funds
- `charts/shared_names.yaml`: LEI records that fit one company's name once the legal suffix is ignored
- `dashboards/naive_match_trap.yaml`: The naive-match trap

## Run

- Run: `20261221-221149-34f75380`
- Finished: 2026-12-21T22:12:24Z
- Outcome: success
- Assets, by content hash:
  - `file:build/crosswalk.parquet`: 9eb1cffbd76c9bd7d864acbb95610ef308940bd29dbe3c7e04e0087733976671
  - `file:build/lei.parquet`: 9b18116c1b74c4b767950712c9c2ccec8d07c341d5e8bc3dc27f09a4c4cc15c4
  - `file:build/listed.parquet`: 16e29173a7e70f85902f96622eb1cf3f39a36c098698a1fcc80513d67709d76d
  - `file:build/sources.parquet`: 0e4645a3b0305125dfda55e4e14cf79e500ed44d6375d7b94c72a053f427d208
  - `table:company_outcomes`: c48bf25b3329bacea865309033785c5aab5e703afe2ca937ae8b756b366d85ef
  - `source:company_tickers_exchange`: not measured
  - `table:crosswalk_links`: 504789f1dd60c499c00509c232270e1da4c319d1bd81b15d9ca6356349da9e84
  - `source:edgar_lei`: not measured
  - `file:figures.csv`: 5f477a077b5377aaa2a14c5cdec4701281eb71b454067ae1075f6311a1eabc7f
  - `table:headline_figures`: 1d35b5bcfaadee343408349a78483c59e74f44ff5e3c80b0dfef6300c29cc773
  - `source:lei`: not measured
  - `table:linked_outcomes`: 0914ab28edd60013bedabf3d3c1e7b129c9da4b7e2030101b024593ec3a9d313
  - `table:listed_companies`: 3552b8971a7c172999782893b8a2560aa44eac5b3724cc4a6582ce103007f930
  - `table:mismatches`: 1d96adbb705b1cc0be84c1d3a96696e12aeff198b90488272eed2df5079bfbfa
  - `table:name_keys`: 4b6bc7a6bc661b24210f2248633f126e53a1fd9d18fb44e17d7c0bad24d29ad5
  - `table:name_matches`: ad1481be2415dd2eedfcf5ffab96bd548d938579d68c1d31164f20c7af40b1e2
  - `table:outcomes_by_rule`: dd7018a580d55afdc1a9b125f7db9454417ee18754673b849c5194928df124d2
  - `table:registered_outcomes`: 96038beddf2761e6a5787b01a172b154580e20e5eebe2705d7494e4ade21078f
  - `table:shared_names`: 883825b676eaed8fcc5388adec90c7067737d0104566f153a113c1fa54ca27a3
  - `table:sources`: c26225859f8ee29af5566da5f544d4922d466c297597b17cb7d60381f20d143d
