# `library.edgar_lei` — the EDGAR ↔ GLEIF crosswalk

The resolved link between SEC EDGAR registrants (CIK / ticker / fund series) and
their GLEIF Legal Entity Identifier (LEI). This directory holds the dataset's four
orthogonal facets:

| File | Facet | Answers |
|---|---|---|
| `arcform.yaml` (+ `models/`, `checks/`, `measures/`, `descriptor.overrides.json`, `tests.yaml`) | **Protocol** — how it's made | run `arc run` → produces the Dataset **and** its descriptor; `arc test` runs the Protocol on real rows cut down in `testdata/` and holds both the LEI each filer gets and what the LEI gate refuses |
| `build/datapackage.json` | **Descriptor** — what it is (built by `arc run`, not committed: the open lake holds the published copy) | schema, finetype labels, `x-joins`/evidence — **emitted** by the `describe` step (staged) and published by the stamp step, no longer hand-authored |
| `measures/`, `checks/` (`measure_joins`, `check_join_edgar`, `check_join_gleif`) | **Proof**: that the join runs | joins the built crosswalk to the published `edgar` and `gleif` in every Run, and again on the served tables in the weekly lake check |
| `../registry.json` (this dataset's entry) | **Address** — how it's found | stable `uid`, `library.edgar_lei` (alias `crosswalk.edgar_gleif`), catalogue pointer |

## The Protocol

`arc run` (arcform) executes `arcform.yaml`. One **Run** → one Dataset version — the
freshness lever.

The step list below is **generated from `arcform.yaml`** by
`scripts/check_protocol_readme.py`, and the job `protocol-readme` in
`.github/workflows/descriptors.yml` reddens when this copy is not the manifest's. That
includes the sentence about shell steps: it is derived from the parsed step list rather
than written, so it cannot be true when typed and false a commit later — which is what
happened to the sentence it replaces, and for months.

<!-- protocol-steps: generated from arcform.yaml by scripts/check_protocol_readme.py — do not edit this block by hand -->

All 44 steps are `sql:` models, `check:` or `measure:` steps, or typed `op:` operators from the arcform catalog. This Protocol runs no opaque `command:`/shell step.

| # | Step | How it runs |
|---|---|---|
| 1 | `fetch_edgar` | `op: http_fetch@1` |
| 2 | `fetch_gleif` | `op: http_fetch@1` |
| 3 | `fetch_cik_lookup` | `op: http_fetch@1` |
| 4 | `build_sec_entities` | `sql: models/sec_entities.sql` |
| 5 | `export_sec_entities` | `op: parquet_export@1` |
| 6 | `fetch_gleif_sec_registrations` | `op: dlt@1` |
| 7 | `fetch_ncen_2026q3` | `op: http_fetch@1` |
| 8 | `extract_ncen_2026q3` | `op: archive_extract@1` |
| 9 | `fetch_ncen_2026q2` | `op: http_fetch@1` |
| 10 | `extract_ncen_2026q2` | `op: archive_extract@1` |
| 11 | `fetch_ncen_2026q1` | `op: http_fetch@1` |
| 12 | `extract_ncen_2026q1` | `op: archive_extract@1` |
| 13 | `fetch_ncen_2025q4` | `op: http_fetch@1` |
| 14 | `extract_ncen_2025q4` | `op: archive_extract@1` |
| 15 | `load` | `sql: models/load.sql` |
| 16 | `splink_inputs` | `sql: models/splink_inputs.sql` |
| 17 | `score_pairs` | `op: splink@1` |
| 18 | `resolved` | `sql: models/resolved.sql` |
| 19 | `tier` | `sql: models/tier.sql` |
| 20 | `package` | `sql: models/package.sql` |
| 21 | `check_lei_mod97` | `check: checks/lei_mod97.sql` |
| 22 | `export_edgar_gleif` | `op: parquet_export@1` |
| 23 | `describe` | `op: datapackage_describe@1` |
| 24 | `emit_descriptors` | `op: lake_descriptor@1` |
| 25 | `stamp_descriptor` | `op: parquet_export@1` |
| 26 | `measure_joins` | `measure: measures/joins.sql` |
| 27 | `check_join_edgar` | `check: checks/join_edgar.sql` |
| 28 | `check_join_gleif` | `check: checks/join_gleif.sql` |
| 29 | `validate` | `op: finetype_validate@1` |
| 30 | `validate_descriptor` | `op: frictionless_validate@1` |
| 31 | `check_inputs_licence` | `sql: models/check_inputs_licence.sql` |
| 32 | `check_licence_identifier` | `check: ../../contracts/licence/identifier.sql` |
| 33 | `check_licence_noncommercial_restriction` | `check: ../../contracts/licence/noncommercial_restriction.sql` |
| 34 | `check_licence_notices_table` | `check: ../../contracts/licence/notices_table.sql` |
| 35 | `check_licence_notice` | `check: ../../contracts/licence/notice.sql` |
| 36 | `check_inputs_label_agreement` | `sql: models/check_inputs_label_agreement.sql` |
| 37 | `prepare_label_agreement` | `sql: ../../contracts/label_agreement/prepare.sql` |
| 38 | `check_label_agreement_inputs_valid` | `check: ../../contracts/label_agreement/inputs_valid.sql` |
| 39 | `check_label_agreement_open_differences` | `check: ../../contracts/label_agreement/open_differences.sql` |
| 40 | `check_label_agreement_stale_reasons` | `check: ../../contracts/label_agreement/stale_reasons.sql` |
| 41 | `check_label_agreement_corrections` | `check: ../../contracts/label_agreement/corrections.sql` |
| 42 | `measure_published_rows` | `measure: measures/published_rows.sql` |
| 43 | `check_row_count_bound` | `check: ../../contracts/row_count/within_bound.sql` |
| 44 | `publish` | `op: ducklake_write@1` |

<!-- /protocol-steps -->

What those steps do, in phases:

1. **fetch** the source Datasets (`sec.company_tickers_exchange`, `gleif.lei`) from the openlake.
2. **fetch** the deterministic backbone (no guessing) — **official sources only
   (SEC + GLEIF)**: GLEIF SEC registrations (RA000665 → `CIK/series ↔ LEI` +
   `entity.category`) and **SEC Form N-CEN** (the annual fund filing → registrant
   `CIK ↔ LEI` and series `SERIES_ID ↔ LEI`). No crowd-sourced data
   enters the published dataset; Wikidata is an out-of-band validation cross-check only.
   The N-CEN LEI column is filer-typed free text, so **how full it is says nothing
   about how much of it is usable**: a filer with no LEI to report may leave the field
   empty, and may instead write a row of zeroes, which counts as filled. See *The
   identifier* below.
3. **load / normalise** — type the tables, normalise CIK representation, derive the
   `key_type` (cik | series | class) from the SEC identifier scheme, and drop an N-CEN
   LEI when the check-digit arithmetic rejects it **and** GLEIF does not publish it.
   Both arms, not the arithmetic alone — see *The identifier*.
4. **resolve** — probabilistic name match for the operating-company tail, precision-first,
   in three steps: `splink_inputs` normalises both names and derives the blocking keys,
   `score_pairs` (arc's general `splink@1` operator) scores the blocked pairs with the
   frozen Fellegi-Sunter model in `models/edgar_gleif_model.json`, Splink's own settings
   JSON, and `resolved` picks one LEI per EDGAR row and sets its status. The model and
   both SQL halves live here, in the Protocol, not in the operator.

   The name key is the only signal the model compares, and an exact-name confirmation
   rests on it alone, so `models/splink_inputs.sql` writes it as DuckDB macros
   (`name_key`, and `form_key` for the tie-break) with one comment per rule: a leading
   THE is dropped (GLEIF writes THE BOEING COMPANY where EDGAR writes BOEING CO), as are
   EDGAR's `/DE/`-style tags, every trailing legal form of a stack (CO LTD), and 株式会社;
   accents and full-width letters fold; a name with words in another script has no key,
   unless they are a Chinese translation after the Latin legal form (AMTD Digital Inc.
   尚乘數字科技集團), a Korean legal form, or a Korean company's name before its Latin spelling
   in brackets, since otherwise the Latin letters left are not the name (a Korean fund with
   ESG in its name is not ESG INC.); LP and LLC are kept, because a same-named LP or
   LLC is usually a different entity from the listed corporation. A tie between GLEIF
   entities sharing a name key goes first to the one with the same legal form, so WD 40
   CO takes WD-40 Company over WD-40 COMPANY LIMITED, then to the better registration,
   a US jurisdiction and the lower LEI. On the corpus of November 2026 the rules raised
   confirmed edges for filers with a ticker from 5,077 to 5,701. Of the 228 confirmed
   edges they changed, 100 moved to another confirmed LEI (THE MOSAIC COMPANY in place of
   an entity named Mosaic), 113 fell to candidate, most with an LLC or LP on one side and
   a corporation on the other, 8 became ambiguous and 7 left the crosswalk.
   Those figures are from before the rule on words in another script. On inputs of the
   same month, that rule took 5 published confirmed links from filers with a ticker and
   gave them 3 others; over all filers it took 70 and gave 35.
   `scripts/measure_precision.sql` holds the matcher to GLEIF's own SEC registrations on
   the filers they name: 98% of exact-name confirmations and 20% of fuzzy candidates are
   the registered LEI. The crosswalk replaces those filers' name matches with the
   registration, so the figure is the matcher's precision where the answer is known, not
   a measurement of the published name-matched rows.
5. **tier** — combine `authoritative` ∪ `confirmed` ∪ `candidate` ∪ `ambiguous`; a deterministic
   edge always wins over a name match for the same key.
6. **package** — enrich from the sources, stamp `as_of`, and materialise the terminal edge
   table. An edge's `legal_name`, `jurisdiction` and `reg_status` come from the lake's
   copy of GLEIF, or, for an LEI that copy does not hold yet, from GLEIF's SEC
   registration record of it. The RA000665 list is fetched live in the run and the
   lake's copy earlier, so a fund series GLEIF registered in between arrives as an
   authoritative edge whose LEI the copy lacks; the registration record is GLEIF's own
   entry for that LEI, in the same vocabulary, so the edge is kept and named rather than
   dropped or published blank. The copy wins wherever it holds the LEI, whole row for
   whole row; `check_lei_mod97` (`checks/lei_mod97.sql`) gates it on the identifier (see *The
   identifier*); the `parquet_export` operator writes it to
   `build/stage/edgar_gleif.parquet` (a first-class produced asset, not an unparseable
   `COPY` graph-island; the published `build/edgar_gleif.parquet` is the stamped copy,
   written last). A **total** `order_by` (`company_name` is not unique — 6,906 ties) makes
   the bytes reproducible.
7. **describe and stamp** - `describe` emits `build/stage/described.json` from the staged Parquet with `nominations.finetype.json` and `descriptor.overrides.json`; `emit_descriptors` (`lake_descriptor@1`) fetches the lake's descriptors; and `stamp_descriptor` writes the published `build/edgar_gleif.parquet` (embedding the finished descriptor in its footer) and `build/datapackage.json`. See [`docs/publishing.md`](../../docs/publishing.md#where-a-descriptor-lives) for the one-writer-per-file invariant, `created` semantics, nominations and curated overrides.
8. **measure and check joins** - `measure_joins` (`measures/joins.sql`) records the row and matched counts for both declared `x-joins` (`edgar` CIKs and `gleif` LEIs) in the Run record alongside the input asset hashes, and `check_join_edgar` / `check_join_gleif` (`checks/join_edgar.sql`, `checks/join_gleif.sql`) fail the Run if either join stops matching rows.
9. **validate, check and publish** - `validate` gates the published Parquet against `schema.finetype.json`, `validate_descriptor` runs Frictionless, shared `contracts/licence/` and `contracts/label_agreement/` checks enforce licence notices and label agreement against the lake bundle, `check_row_count_bound` checks the row-count bound, and `publish` upserts `library.edgar_lei` into the open lake on (`key_type`, `key`, `lei`). See [`docs/publishing.md`](../../docs/publishing.md#before-the-publish) for the shared pre-publish checks.

## The identifier

An edge asserts that an SEC filer **is** a given legal entity. An LEI that names no
entity cannot carry that assertion, and no `tier` value repairs one that does not — so
the Protocol refuses it rather than publishing it under a softer label.

An LEI is admitted when **either** test passes:

- **ISO 7064 MOD 97-10.** The last two of the twenty characters are check digits over
  the other eighteen. `models/load.sql` declares `lei_mod97`, which expands each
  character to its base-36 value and folds left, so no fixed-width integer overflows;
  the identifier is well formed when the remainder is 1.
- **GLEIF publishes it.** The register holds entries whose check digits do not satisfy
  the standard, and an entity GLEIF publishes is a real one whatever the arithmetic
  says of its digits. This arm is a forward guard rather than a path anything travels
  today: measured against the published snapshot it changes no row. It is here so that
  the first filing to report such a register entry is not dropped for carrying the
  digits the register gave it.

The shape cannot do this job. `00000000000000000000` satisfies ISO 17442's
eighteen-alphanumeric-plus-two-digit pattern, which is what the descriptor and
`schema.finetype.json` declare — a `pattern` does not evaluate a checksum. That is why
the test is arithmetic, and why it runs in the Protocol, where a rejected value can be
kept out of the bytes rather than reported after they are published.

Where each half applies:

| Source | Treatment | Why |
|---|---|---|
| N-CEN (`sec-ncen`) | **filtered** in `models/load.sql` | filer-typed free text; placeholders and transcriptions are expected of it |
| RA000665 (`sec-registration`), resolver (`exact_name`, `jaro_winkler`) | **gated** in `checks/lei_mod97.sql` — the Run fails | the LEI is the register's own key; a value failing both tests means something upstream is broken, and a broken Run must not publish |

`tests.yaml` proves both halves offline via `arc test`: `lei_mod97` arithmetic, N-CEN
placeholder filtering, GLEIF-published legacy LEIs surviving on both routes, and
`check_lei_mod97` halting the run on invented, malformed or multiple invalid LEIs.

## What is not in it

A filer whose sole reported LEI fails both admission tests above is absent from this crosswalk. Read an absent filer as *"no identity edge we are willing to publish"*, not *"no such filer"*. The size of the excluded set moves with each Run, so derive it by joining N-CEN on the **SEC identifier** (`REGISTRANT.CIK` and `FUND_REPORTED_INFO.SERIES_ID`, which match `key`), not on the N-CEN LEI column:

```sql
-- N-CEN filers this crosswalk carries no row for.
-- Fetch the quarters arcform.yaml pins; run from the directory holding them.
WITH ncen AS (
  SELECT 'cik' AS key_type, CAST(CIK AS BIGINT)::VARCHAR AS key
  FROM read_csv('ncen/*/REGISTRANT.tsv', delim='\t', header=true, all_varchar=true, union_by_name=true)
  WHERE CIK IS NOT NULL
  UNION
  SELECT 'series', trim(SERIES_ID)
  FROM read_csv('ncen/*/FUND_REPORTED_INFO.tsv', delim='\t', header=true, all_varchar=true, union_by_name=true)
  WHERE SERIES_ID IS NOT NULL AND trim(SERIES_ID) <> ''
)
SELECT n.key_type, n.key
FROM ncen n
WHERE NOT EXISTS (
  SELECT 1 FROM read_parquet('https://openlake.meridian.online/library/edgar_lei.parquet') x
  WHERE x.key_type = n.key_type AND x.key = n.key
);
```

Read the result in one direction: a returned filer reported no usable LEI, whereas a filer that reported an unresolvable LEI can still appear in the crosswalk via a registration-sourced or resolver-sourced edge.

## Publish

`publish` upserts `library.edgar_lei` into the open lake on (`key_type`, `key`, `lei`) and writes `https://openlake.meridian.online/library/edgar_lei.parquet`; the catalogue views `crosswalk.edgar_gleif` and `main.edgar_gleif` read through to it. Publish the crosswalk after `edgar` and `gleif`, since it fetches their published copies.

Because every run takes a new `--param as_of=YYYY-MM-DD`, `check_row_count_bound` has no same-parameter history to compare against ([`contracts/README.md`](../../contracts/README.md)). Before a live publish, compare the built row count with the live table from the repository root and stop on an unexplained move over 10%:

```sh
duckdb -c "INSTALL ducklake; LOAD ducklake; INSTALL httpfs; LOAD httpfs; ATTACH 'ducklake:https://openlake.meridian.online/catalog/open.ducklake' AS lake (READ_ONLY); SELECT (SELECT count(*) FROM lake.library.edgar_lei) AS live, (SELECT count(*) FROM 'datasets/edgar_gleif/build/edgar_gleif.parquet') AS built"
```

See [`docs/publishing.md`](../../docs/publishing.md) for R2 credentials, the local fallback, descriptor construction, and the full publish sequence.

## The joins

This package declares no `schema.foreignKeys`. A Data Package foreign key asserts
that **every** value on the left exists on the right, and neither relationship this
crosswalk carries can promise that of every build: `edgar` is a ticker/exchange
listing rather than the CIK universe, so most SEC-side keys have no row there and it
holds CIKs the crosswalk does not; and while a build normally resolves every edge to
a row of the GLEIF object this descriptor names, an edge can carry an LEI that object
does not hold yet (a fund series GLEIF registered after the object was fetched, named
from its registration record, see step 6) or that a later GLEIF republish lacks.
Declaring either as a foreign key would advertise a guarantee the data does not keep.

What is true is stated instead, at the package root under **`x-joins`**: the
columns, the referenced package, the row subset each join applies to, and whether the
comparison needs a rendering. `edgar_gleif.key` is text
and `edgar.cik` is an integer — the two SEC identifier schemes share one column, so
no arithmetic type describes it — and the declaration says so by naming the
rendering (`compareAs: text`) rather than leaving a consumer to guess.

The descriptor states no coverage figure. `measure_joins` records the rows and matches of
each join in the Run's log, beside the hashes of the `edgar` and `gleif` copies it read,
and `check_join_edgar` and `check_join_gleif` refuse a build where a join matches nothing.
The weekly lake check runs the two checks again on the served tables. `tests.yaml` proves
each can fail.

## Scale

- **Full SEC-entity universe (wired).** `fetch_cik_lookup` (http_fetch) +
  `build_sec_entities` (`models/sec_entities.sql`) + `export_sec_entities`
  (parquet_export) build the ~1.05M-filer resolution left side (cik-lookup + former
  names), and the blocking keys `models/splink_inputs.sql` derives are
  tuned for it (compound keys, stopword handling, **country as a blocking dimension** -
  as of November 2026, ~355k of 3.36M GLEIF entities were US; GLEIF has since grown to ~3.5M). Individuals (insider Form 3/4/5 filers)
  are left in but carry no LEI, so they never match — the **output is entity-only by
  construction** (no PII published).
- **Run**: needs the `arc` binary, `uv` on `PATH` (the `splink`,
  `dlt`, `datapackage_describe` and `frictionless_validate` operators run their frozen
  scripts via `uv run`, so it needs no venv or global install), and `finetype` on `PATH` (the
  describe operator shells out to it), with `FINETYPE_DUCKDB_EXT` at its DuckDB 2.0 extension; `arc run --param as_of=YYYY-MM-DD`. At full scale the three resolve steps took 26 seconds on an M-series Mac in November 2026.
- **Tests**: `arc test` from this folder runs `tests.yaml` against the fixtures in
  `testdata/` (see `testdata/README.md`), with Splink scoring them for real: each
  company GLEIF names with a leading The confirmed to its own LEI, the legal-form and
  registration tie-breaks, an exact name GLEIF registers twice left ambiguous, a close
  name left a candidate, pairs scored with GLEIF on the left, the name key case by
  case, and the check before publish run for real. CI runs them in the
  `protocol-tests` job.
