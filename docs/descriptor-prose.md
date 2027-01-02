# The prose a descriptor carries

A dataset's descriptor carries the words that describe the data, so anyone who asks the dataset what it is gets the same account meridian.online shows: someone reading the Parquet footer, an agent reading the lake's `meta.descriptors`, or a Protocol that joins it. Each Protocol's `descriptor.overrides.json` (or `<table>.overrides.json`) holds that prose, and the next publish carries it into the lake.

Text that sells a page stays with the website: gallery taglines, page titles cut to fit a results list, the pitch for a maintained feed, starter queries, and each page's researched background entry.

## Where each piece lives

| What a reader sees | Descriptor key | Notes |
|---|---|---|
| The dataset's title | `title` | Standard Data Package property. |
| The long description | `description` | Standard. Says what one row is, where the data comes from and how far it reaches. The licence is held in `licenses`. The description must repeat a licence's `x-attribution` notice verbatim ([`licence-notices.md`](licence-notices.md)) and a NonCommercial licence's commercial-use restriction ([`contracts/README.md`](../contracts/README.md#licence-descriptor-licence-and-notice-policy-rules-9-and-10)), and may say how the source releases the data, as the public-domain and CC0 datasets do, with any caveat such as non-endorsement or trademarks. |
| Topic tags | `keywords` | Standard. A short list of lowercase topics, with a country code (`US`, `UK`) where the data covers one country. |
| Notes under the page header | `x-meridian-notes` | A Meridian extension: a list of plain paragraphs, in reading order, on how to read the data and whom it credits. Each stands alone, names columns and other tables by their SQL names, and refers to no page element. |
| How a join edge was established | `x-joins.joins[].evidence` | A sentence. Where the evidence is an object of match weights, as the EDGAR to GLEIF crosswalk's GLEIF edge is, its `summary` is that sentence. |
| Whose files a curated dataset is kept from | `contributors` | The contributor with the `author` role. Meridian is the author only of what it built itself, the EDGAR to GLEIF crosswalk; for OurAirports, OurAirports is the author and Meridian the publisher and wrangler. |

## Why notes are an extension

The Data Package standard has no property for a list of reading notes. Folding them into `description` would make one long paragraph that a page cannot set out as separate statements, and a reader cannot tell the description from the advice. `x-meridian-notes` follows the package-level `x-meridian-code-list`, `x-meridian-title-index` and `x-meridian-crosswalk` the code-list Protocols already carry. `datapackage_describe@1` copies every package-level key of the overrides into the descriptor, and Frictionless accepts an `x-` property, so no check needs a change.

## How the wording was chosen

In December 2026 each published dataset's title, description, notes and join evidence on meridian.online were compared with its overrides. Where the descriptor was already more exact, as most descriptions were, it was kept, and the site switches to reading it. Where the site said more, its wording moved here:

- **Notes.** Every dataset with notes on its page took them as `x-meridian-notes`. Two notes that pointed at the page were reworded: NAICS's note on the grid's search box now names `corpus`, and NDC's as-of note no longer points at the page's summary.
- **Descriptions.** The HTS description took the site's roll-up sentence and names `release` as USITC's revision; the HCPCS description says `release` gives CMS's quarter and file date; the EDGAR to GLEIF crosswalk's description took the site's account of `key_type` and the four tiers, without the feed pitch.
- **Titles.** FIPS and OurAirports took the site's titles, which name what the rows are. NAICS keeps "(2022)", which the site's title dropped.
- **Join evidence.** The crosswalk's GLEIF edge took the site's sentence as `summary`. The other two edges kept the descriptor's sentences, which say more.

The tables with no page of their own on meridian.online carry no `keywords` or notes yet, since the site had no wording for them to take: the SOC job titles and crosswalks, the Schedule B 2021 to 2022 obsolete-to-new table, and Natural Earth's tables.
