# The prose a descriptor carries

Every published dataset carries its human-readable prose inside its Data Package descriptor so the Parquet footer, the open lake's `meta.descriptors` table, and [meridian.online/datasets](https://meridian.online/datasets) all give the same account. Each Protocol stores that prose in `descriptor.overrides.json` (or `<table>.overrides.json` in multi-table Protocols), and the next publish writes it into the lake.

Website-only copy stays in the website repository: gallery taglines, shortened titles for result lists, hosted-feed pitches, starter queries, and researched background entries.

## Read descriptor prose in DuckDB

Attach the open lake in DuckDB 2.0 or later to inspect any published table's title, keywords, and reading notes:

```sql
INSTALL ducklake;
INSTALL httpfs;
ATTACH 'ducklake:https://openlake.meridian.online/catalog/open.ducklake' AS meridian (READ_ONLY);

SELECT
  table_name,
  json_extract_string(descriptor, '$.title') AS title,
  json_extract(descriptor, '$.keywords') AS keywords,
  json_array_length(json_extract(descriptor, '$."x-meridian-notes"')) AS note_count
FROM meridian.meta.descriptors
WHERE table_name = 'census.naics_2022';
```

See [`docs/publishing.md`](publishing.md#where-a-descriptor-lives) for the other ways to read a descriptor (Parquet footer, `arc lake descriptor`, and `meridian.online`).

## Where each piece lives

| What a reader sees | Descriptor key | Rules and usage |
|---|---|---|
| Dataset title | `title` | Standard Data Package property. |
| Long description | `description` | Standard. States what one row represents, where the data comes from, and its scope. Licence terms sit in `licenses`, but `description` must repeat any `x-attribution` line verbatim ([`licence-notices.md`](licence-notices.md)) and state the commercial-use restriction for any NonCommercial licence ([`contracts/README.md`](../contracts/README.md#licence-descriptor-licence-and-notice-policy-rules-9-and-10)). May note how public-domain or CC0 sources release the data, including non-endorsement or trademark caveats. |
| Topic tags | `keywords` | Standard. Short list of lowercase topics, plus a country code (`US`, `UK`) when the dataset covers one country. |
| Reading notes under the page header | `x-meridian-notes` | Meridian extension: an ordered list of standalone paragraphs covering how to read the data and whom it credits. Names columns and tables by their SQL identifiers and never refers to website UI elements. |
| Join edge explanation | `x-joins.joins[].evidence` | One sentence explaining how the join edge was established. When `evidence` is an object of match weights (as on `library/edgar_lei`'s GLEIF edge), its `summary` field holds that sentence. |
| Source author | `contributors` | The contributor carrying the `author` role. Meridian is listed as `author` only for datasets it builds itself (`library/edgar_lei`); for curated third-party datasets such as `library/ourairports`, the upstream project is `author` and Meridian is `publisher` and `wrangler`. |

## Why reading notes use an extension

The Data Package specification has no standard property for a list of reading notes. Folding them into `description` would produce one long paragraph that a web page cannot render as separate callouts and a reader cannot separate from the core summary.

`x-meridian-notes` follows the package-level `x-meridian-code-list`, `x-meridian-title-index`, and `x-meridian-crosswalk` extensions that code-list Protocols already carry. `datapackage_describe@1` copies package-level keys from the overrides file into the built descriptor, and Frictionless accepts `x-` extension properties without schema changes.

## How the wording was aligned

In December 2026 we compared every published dataset's title, description, notes, and join evidence on meridian.online against its overrides file. Where the descriptor was already more exact, we kept it; where the website added useful detail, that wording moved into the overrides:

- **Notes:** datasets with notes on their website pages adopted them under `x-meridian-notes`. Two notes that referred to page controls were reworded: NAICS now names the `corpus` column rather than the search box, and NDC's freshness note no longer refers to the page summary.
- **Descriptions:** HTS added the roll-up sentence and named `release` as USITC's revision; HCPCS noted that `release` holds CMS's quarter and file date; `library/edgar_lei` added the account of `key_type` and its four tiers without the hosted-feed pitch.
- **Titles:** `census/fips` and `library/ourairports` adopted the website titles that state what their rows represent. `census/naics_2022` kept `(2022)`.
- **Join evidence:** `library/edgar_lei`'s GLEIF edge adopted the website sentence as `evidence.summary`; its other edges kept the descriptor's fuller sentences.

Tables without dedicated website pages currently carry neither `keywords` nor `x-meridian-notes`: the SOC job-title indexes and edition crosswalks (`bls/soc_2018_titles`, `bls/soc_2010_to_2018`, `ons/soc_2020_titles`, `ons/soc_2010_to_2020`), `census/schedule_b_2021_to_2022`, the six Natural Earth tables, and the two geoBoundaries tables. Three tables (`sec/company_tickers_exchange`, `gleif/lei`, and `library/edgar_lei`) carry `keywords` and no `x-meridian-notes`.
