# Demo Protocols - third-party data, referenced by URL, published nowhere

**Nothing in this directory is a Meridian dataset, and nothing here is a candidate to become one.**

Each subdirectory is an [arcform](https://github.com/meridian-online/arcform) Protocol that fetches a third-party file from its canonical URL, transforms it in DuckDB, exports a Parquet to the machine that ran it, and emits a Frictionless [Data Package](https://datapackage.org/) descriptor for what it built. They exist so that the analysis surface has real data to be demonstrated against, with a reproducible recipe behind it instead of a binary somebody made by hand.

**The distinction from `../datasets/` is the whole point of keeping them apart.** A Protocol under `datasets/` terminates in an object Meridian serves at `openlake.meridian.online`, and everything about the licensing of that act applies to it. A Protocol under `examples/` terminates on your disk. Meridian hosts none of this data, redistributes none of it, and adds no second URL for anything that already has one. Running one of these is the same act as running a shell script that curls a file: the licence question attaches to whoever runs it and what they do with the bytes, not to the recipe.

## The eleven

| Protocol | Source | Licence at source | Rows | Map |
|---|---|---|---|---|
| `movies` | vega-datasets 3.2.1 | **not asserted** - none declared at source | 3,201 | - |
| `census-income` | UCI Machine Learning Repository, `adult.data` | CC BY 4.0 - **credit the authors** | 32,561 | - |
| `california-housing` | StatLib, `houses.zip` | **not asserted** - none declared at source | 20,640 | - |
| `scienceqa` | `lupantech/ScienceQA` @ `2cbf8318`, `problems.json` (test split) | CC BY-NC-SA 4.0 - **NonCommercial** | 4,241 | - |
| `medmcqa` | `openlifescienceai/medmcqa` @ `91c6572c` (train split) | **not asserted** - three surfaces disagree | 182,822 | `question` |
| `supergpqa` | `m-a-p/SuperGPQA` @ `4430d445` | ODC-BY - **fifteen upstreams to credit** | 26,529 | `question` |
| `palmer-penguins` | palmerpenguins package @ `8957207b`, `penguins.csv` | CC0 1.0 | 344 | - |
| `usgs-earthquakes-2025` | USGS FDSN event service, 2025, magnitude 4.5 and up | public domain - **credit the USGS** | 8,502 on 2026-10-26, **live** | - |
| `nyc-yellow-taxi` | NYC TLC, `yellow_tripdata_2026-01.parquet` | **not asserted** - none declared at source | 3,724,882 | - |
| `online-retail-ii` | UCI Machine Learning Repository, `online+retail+ii.zip` | CC BY 4.0 - **credit the author** | 40,076 orders | - |
| `epoch-ai-models` | Epoch AI, `notable_ai_models.csv` | CC BY 4.0 - **credit Epoch AI** | 1,082 on 2026-10-26, **live** | - |

**The last five back Brightfield's getting-started gallery.** Brightfield's `examples/starts/` copies these recipes so the gallery and this directory stay in sync, keeping the gallery's table and column names. Palmer Penguins and USGS earthquakes run offline in Brightfield from shipped files while the recipes here fetch from the issuer (the USGS recipe makes the same `net = 'us'` and `type = 'earthquake'` cut). `online-retail-ii` reads Customer ID only to derive each customer's first month and order numbers, and writes no ID column.

**`medmcqa` and `supergpqa` compute projection coordinates; the other nine embed nothing.** Both embed the column named in the *Map* column with arc's `embed-text` catalogue operation (backed by the vetted `subtoken` DuckDB extension, installed and hash-checked by `arc` from `extensions:`) and reduce the vectors to `projection_x` and `projection_y` with UMAP. **Read those coordinates as regions and not as distances**, with no `neighbors` column recoverable from two coordinates. See [`medmcqa/README.md`](medmcqa/README.md) and [`supergpqa/README.md`](supergpqa/README.md) for details.

**Every licence was verified at its issuer and is recorded inside each Protocol's folder** (`arcform.yaml`, `datapackage.json`, and the READMEs for `medmcqa` and `supergpqa`). Mirror tags and repository code licences are never treated as grants over data. Two obligations carry automated checks: `scripts/test_example_licences.py` holds every example descriptor with a NonCommercial clause (such as `scienceqa`) to stating the restriction in its `description`, and `supergpqa/models/corpus.sql` checks that all fifteen ODC-BY upstreams are listed in `supergpqa/descriptor.overrides.json` (whose `sources` entries are copied into `datapackage.json`), stopping the run if any goes missing.

**Two recipes carry no `sha256:` pin because their issuers update bytes at a fixed URL.** `epoch-ai-models` and `usgs-earthquakes-2025` fetch live data and revalidate cached copies against the origin on each run, recording their 2026-10-26 snapshot figures in `arcform.yaml` and validating shape and bounds in SQL instead. Every other recipe pins its fetched bytes by `sha256:` (and 40-character commit revision where hosted in git or Hugging Face).

## Running one

```sh
cd examples/movies && arc run
```

You need `arc` on `PATH` and a DuckDB the manifest's `engine_version` accepts. Each run writes into that Protocol's `build/`, which is git-ignored.

## Three things worth knowing before you rely on a run

**The exports are byte-reproducible for a given `arc` and DuckDB, and `ORDER BY ALL` is why.** On `medmcqa` and `supergpqa`, `ORDER BY ALL` is a total order (`id` and `uuid` are unique, checked by `models/load.sql`), and UMAP reproducibility is held by a frozen seed in `umap_project`, single-threaded numpy and numba, and single-threaded Parquet reads with insertion order preserved. On the tabular Protocols, duplicate rows (`census-income` has 24, `scienceqa` has 64) are identical across every column and cannot change the output bytes. Committed descriptors were built across different `arc` and DuckDB releases (`medmcqa` and `supergpqa` on DuckDB 2.0.1; `census-income`, `california-housing` and the five gallery recipes earlier on DuckDB 1.5.5; `movies` and `scienceqa` earlier still), so export digests are only comparable within the same engine version (and for the two live recipes, on the same day's source).

**A `sha256:` pin is an integrity gate.** `arc` checks it on a transfer and, from 0.3.0, on a hit in its shared fetch cache as well: bytes that do not match stop the run, naming both hashes.

**Rebuild cleanly by removing `build/`** (`rm -rf build && arc run`), or delete the exported Parquet alone on a current `arc` to re-run export and describe.
