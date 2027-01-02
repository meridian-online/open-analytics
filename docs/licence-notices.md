# How a hosted dataset carries its licence's notice

Most hosted datasets are CC0 or public domain and ask nothing of a copy. Thirteen licences in `datasets/licence-notices.json` do ask for attribution, a statement of changes, or the licence's full text to travel with every copy: four on single-source datasets (`OGL-UK-3.0`, `Unicode-3.0`, `Apache-2.0`, and `CC-BY-4.0`, covering UK government tables, CLDR codes, libphonenumber calling codes, UN/LOCODE, and ABS postal areas) and nine more brought in by `geoboundaries/adm2_simplified` and `geoboundaries/adm3_simplified` (`CC-BY-2.5`, `CC-BY-3.0`, `CC-BY-3.0-IGO`, `DL-DE-BY-2.0`, `etalab-2.0`, `OGL-Canada-2.0`, `swisstopo-OGD`, `INE-ES`, and `KOGL-BY`).

A hosted dataset reaches readers through three routes: the Parquet file footer, the open lake's `meta.descriptors` table, and the dataset page on meridian.online. This reference documents what each licence requires, how descriptors store it so all three routes carry it, and the exact wording each source uses.

## Inspect licence notices in DuckDB

Query `meta.descriptors` in DuckDB 2.0 or later to read the licence identifier and attribution line stored for any hosted table:

```sql
INSTALL ducklake;
INSTALL httpfs;
ATTACH 'ducklake:https://openlake.meridian.online/catalog/open.ducklake' AS meridian (READ_ONLY);

SELECT
  table_name,
  json_extract_string(descriptor, '$.licenses[0].name') AS licence,
  json_extract_string(descriptor, '$.licenses[0]."x-attribution"') AS attribution
FROM meridian.meta.descriptors
WHERE table_name IN ('ons.soc_2020', 'unece.unlocode', 'abs.poa_2021')
ORDER BY table_name;
```

## What each licence asks of a copy

Each row below is read directly from the licence text.

| Licence | Asks for | Does not ask for |
|---|---|---|
| OGL v3.0 (`OGL-UK-3.0`) | The attribution statement the provider specifies (for ONS: "Source: Office for National Statistics licensed under the Open Government Licence v3.0.") and, where possible, a link to the licence. | A copy of the licence; a statement of changes (it does forbid implying official status or endorsement). |
| Unicode License v3 (`Unicode-3.0`) | The copyright and permission notice to appear "with all copies of the Data Files or Software, or in associated Documentation": the licence's full text, which opens with Unicode's copyright line. | A statement of changes. |
| Apache 2.0 (`Apache-2.0`) | Section 4: a copy of the licence to every recipient; prominent notice that modified files were changed; the source's copyright and attribution notices retained (libphonenumber's is "Copyright (C) 2009 The Libphonenumber Authors"; it has no NOTICE file). | None of the above omitted. |
| CC BY 4.0 (`CC-BY-4.0`) | Section 3(a)(1)(A), where supplied by the licensor: creator identification, copyright notice, licence notice, disclaimer-of-warranties notice, and a URI to the material; an indication of changes (3(a)(1)(B)); and CC BY 4.0 with the licence's text or URI (3(a)(1)(C)). | A copy of the licence (a URI is enough). |
| CC BY 2.5, 3.0 and 3.0 IGO (`CC-BY-2.5`, `CC-BY-3.0`, `CC-BY-3.0-IGO`) | Section 4(b): copyright notices kept intact, original author's name, work's title and URI where supplied, and for an adaptation a credit identifying the work's use in it; section 4(a): a copy of the licence or its URI with every copy. | A statement of what changed beyond that credit. |
| DL-DE-BY 2.0 (`DL-DE-BY-2.0`) | The provider's designation, the annotation `dl-de/by-2-0` with a link to the licence, and a reference to the dataset; changes marked as such. | A copy of the licence. |
| Licence Ouverte 2.0 (`etalab-2.0`) | The source (at least the producer's name) and the date of its last update, which a link may give. | A statement of changes. |
| OGL Canada 2.0 (`OGL-Canada-2.0`) | The provider's attribution statement, or where none is given "Contains information licensed under the Open Government Licence – Canada", and where possible a link to the licence. | A statement of changes. |
| swisstopo Terms of Use for Free Geodata (`swisstopo-OGD`) | One of swisstopo's specified source references (including "Federal Office of Topography swisstopo" or `©swisstopo`) attached to any digital or analogue representation, publication, or dissemination. | A copy of the licence; a statement of changes. |
| Spain INE Legal Notice (`INE-ES`) | CC BY 4.0 plus INE's general reuse conditions: source citation naming `www.ine.es` ("Prepared by the author using data extracted from the INE website: www.ine.es" when processed), date of last update where included in the original, indication of changes, and no suggestion of INE sponsorship or support. | A copy of the licence. |
| Korea Open Government License Type 1 (`KOGL-BY`) | Source or copyright indication (institution, year, work, and KOGL Type 1) and a hyperlink to the source website where possible online; no suggestion of sponsorship or a special relationship with the institution. | A copy of the licence; a statement of changes. |

`CC0-1.0`, `PDDL-1.0`, `other-pd`, and `notspecified` ask nothing of a copy, and their descriptors carry no notice keys.

## How a descriptor carries it

The notice sits on the `licenses[]` entry it answers to, using three extension keys:

- **`x-attribution`:** the line the source asks for (creator, copyright, source, and licence name).
- **`x-changes`:** what Meridian changed in preparing the table.
- **`x-licence-text`:** the licence's full text, when the licence requires a copy.

Placing the keys on the `licenses[]` entry allows a multi-source package under several licences to carry each notice beside its licence without a separate structure. A package-level notice does not satisfy the check.

The package `description` must also repeat each `x-attribution` line verbatim so a reader of the description, or the lake's table comment, sees the notice without inspecting `licenses[]`.

`datasets/licence-notices.json` declares what every known licence identifier requires, along with a `clause` summarising the licence text. Its per-licence keys are:

| Key | Type | Meaning |
|---|---|---|
| `path` | string | Required canonical licence URL on the entry's `path` (set only for licences requiring a notice; public-domain and CC0 entries link to their issuers' own terms pages). |
| `attribution` | boolean | Requires `x-attribution` on the entry and verbatim inside package `description`. |
| `copyright` | boolean | Requires `©` or `Copyright` in `x-attribution`. |
| `names_licence` | string | Substring that `x-attribution` must contain (for example, `Open Government Licence v3.0`). |
| `changes` | boolean | Requires `x-changes`. |
| `text_marker` | string | Requires `x-licence-text` containing this marker string. |

Every publishing Protocol runs `contracts/licence/notice.sql` before publishing. Any descriptor missing a required notice, or naming a licence identifier absent from `datasets/licence-notices.json`, fails the run before anything is written. A missing, unparseable, or unknown-key `datasets/licence-notices.json` also fails. Demo descriptors under `examples/` are excluded from this check because their Parquet files are not published.

## Where it travels

- **Parquet download:** the Parquet footer stores the full descriptor, and the weekly lake check verifies that the footer matches the descriptor stored in the lake.
- **Open lake:** `ducklake_write@1` writes the full descriptor to `meta.descriptors` and the package `description` as the table comment. The SOC 2020 tables were verified against the live catalogue at their first publish on 2026-11-14 (see [`docs/publishing.md`](publishing.md)). Pull-request CI does not read the live lake.
- **Dataset page:** meridian.online renders each licence entry's `x-attribution` and `x-changes` alongside its `path` link. The website repository holds its own parity tests against the published descriptors.

## Each source's lines

Each source's lines live in its Protocol's overrides file on the `licenses[]` entry, and the package `description` repeats the attribution line verbatim.

### SOC 2020

`x-attribution` is identical across all three descriptors:

> Source: Office for National Statistics licensed under the Open Government Licence v3.0.

`x-changes` describes what Meridian prepared for each table in `datasets/soc_2020/*.overrides.json`. Published on 2026-11-14.

### CLDR codes (country, subdivision, currency)

`x-attribution`, with `<NN>` the CLDR release and `<year>` the year in Unicode's copyright line in that release's `license.txt`:

> Codes and English names from the Unicode Common Locale Data Repository (CLDR) v<NN>, © 1991–<year> Unicode, Inc., under the Unicode License v3. Code elements are assigned by ISO 3166/MA.

For currency codes, replace the ISO 3166/MA sentence with SIX as the maintenance agency. `x-licence-text` holds the full `license.txt` of that CLDR release. No `x-changes` is required.

### Country calling codes (libphonenumber)

`x-attribution`, with `<X.Y.Z>` the libphonenumber release:

> Country calling codes derived from libphonenumber's PhoneNumberMetadata.xml (v<X.Y.Z>), Copyright (C) 2009 The Libphonenumber Authors, licensed under the Apache License 2.0. Assignments are made by the ITU.

`x-changes` is `"Meridian grouped and sorted the entries."` and `x-licence-text` holds the full Apache License 2.0 text.

### UN/LOCODE

`x-attribution`, with `<release>` the UN/LOCODE release:

> UN/LOCODE, release <release>, © United Nations Economic Commission for Europe, from unlocode.unece.org, licensed under CC BY 4.0.

`x-changes`, as carried on `unece/unlocode`: `"Meridian kept one row per code, taking the names of a code's other lines as its alternative names; added a row for each country; added columns derived from UNECE's (the code as data carries it, the parent code, the subdivision's name from UNECE's subdivision list, a true or false column for each function, the entry date as a year and month, and latitude and longitude in decimal degrees); left out the reference entries, which carry no code, and the IATA column; and sorted the rows by code."` The licence URI sits in `path`; no full licence text is carried. Built on 2026-12-09 and first published on 2026-12-16.

### geoBoundaries divisions

`geoboundaries/adm2_simplified` and `geoboundaries/adm3_simplified` carry one `licenses[]` entry for every licence represented in their rows, and each row's `licence` column names its entry.

- `x-attribution` names geoBoundaries' release and citation and points to each row's `source` column for per-country copyright. The `CC-BY-4.0` entry also credits geoBoundaries itself and appears on both tables.
- Licence-specific wording: OGL Canada uses the default statement above; DL-DE-BY includes `dl-de/by-2-0` and points to `source_url`; Etalab points to `boundary_year`; swisstopo includes `Federal Office of Topography swisstopo` and `©swisstopo`; INE includes `Prepared by the author using data extracted from the INE website: www.ine.es`, `boundary_year`, and CC BY 4.0; KOGL Type 1 points to `source`, `source_url`, and `boundary_year` and names `KOGL Type 1`.
- `x-changes` on the CC BY, DL-DE-BY, and INE-ES entries reads: `"geoBoundaries standardised the source's boundaries and simplified their outlines; Meridian combined geoBoundaries' simplified per-country files into one table per level, added to each division its country file's source, licence and year, set a shapeISO not in ISO 3166-2's shape to NULL, left out countries whose licence asks for more than attribution, and sorted the rows by shape_id."`
- Singapore's Open Data Licence v1.0 is excluded because it requires indemnifying the agency and grants no rights to downstream sub-licensees.

The licence URIs sit in `path`; no full licence text is carried. Descriptors were rebuilt on 2026-12-12 and first published on 2026-12-16.

### SEC filers (`sec/submissions`)

Checked at the issuer on 2026-12-23. [SEC's privacy and security policy](https://www.sec.gov/about/privacy-information) states that information on its site is public and may be copied or distributed without permission, requesting citation as the source. The licence is `other-pd` with no `x-attribution`; the description cites the SEC and notes non-endorsement. SEC seals and logos are not used. Excluding individuals' records is Meridian's own rule, documented in [`datasets/submissions/README.md`](../datasets/submissions/README.md).

### Postcode reference data (Census, ONS, MHCLG, ABS, Welsh Government)

Checked at each issuer on 2026-12-22 (Welsh Government on 2026-12-23):

- **U.S. Census Bureau (`other-pd`)** for `census/zcta_2020`, `census/acs_zcta`, and `census/zcta_2020_outlines`: US Government public-domain work requiring no notice keys. Descriptions cite the Census Bureau and note non-endorsement.
- **ONS Postcode Directory (`OGL-UK-3.0`)** for `ons/postcodes_gb`: ONS specifies three statements carried verbatim in `x-attribution` and `description` (with the release year):

  > Contains OS data © Crown copyright and database right 2026. Contains Royal Mail data © Royal Mail copyright and database right 2026. Source: Office for National Statistics licensed under the Open Government Licence v.3.0.

  Because ONS prints `v.3.0` while `datasets/licence-notices.json` checks for `Open Government Licence v3.0`, `x-attribution` appends `"Licensed under the Open Government Licence v3.0."`. `x-changes` records omitted rows, omitted columns, and derived fields. Northern Ireland postcodes (`BT`) are excluded as required by ONS's open grant (see [`postcode-reference-data.md`](postcode-reference-data.md)). The Gridlink name and logo are not used.
- **MHCLG (`OGL-UK-3.0`)** for `mhclg/imd_england`: uses the OGL default after naming the source: `"Source: Ministry of Housing, Communities and Local Government, English Indices of Deprivation 2025. Contains public sector information licensed under the Open Government Licence v3.0."`
- **Welsh Government (`OGL-UK-3.0`)** for `welsh_government/wimd`: the WIMD 2025 spreadsheet guidance sheet and [gov.wales/copyright-statement](https://www.gov.wales/copyright-statement) release everything except logos under OGL v3.0. Uses `"Source: Welsh Government, Welsh Index of Multiple Deprivation 2025. Contains public sector information licensed under the Open Government Licence v3.0."` The logo is not used.
- **ABS (`CC-BY-4.0`)** for `abs/poa_2021`, `abs/seifa_poa_2021`, and `abs/poa_2021_outlines`: `"Based on Australian Bureau of Statistics data: <product>, © Commonwealth of Australia, from abs.gov.au, licensed under CC BY 4.0."` with `x-changes`. "Based on" reflects that the tables are derived rather than verbatim copies. ABS logos and the Commonwealth Coat of Arms are not used, and no endorsement is implied.
- **Statistics Canada (not hosted):** table 98-10-0019-01 notes material copied with permission from Canada Post Corporation, and Statistics Canada's licence FAQ excludes third-party material and postal products. See [`postcode-reference-data.md`](postcode-reference-data.md).

## Decisions

- **Notices sit on `licenses[]` entries, not at package level or in side files.** Placing keys on each licence entry lets multi-licence packages carry distinct notices without a secondary lookup map. Side files or extra Parquet footer keys would be dropped by the open lake, which stores only the descriptor. Frictionless 5.19.0 accepts extra keys on `licenses[]` entries.
- **Full licence text is embedded for Unicode and Apache.** Both licences require the notice or licence copy to travel with every copy of the data, and both the Parquet file and lake table are copies.
- **Unlisted licences fail the build.** A new licence identifier cannot publish until someone reads its terms and adds an entry to `datasets/licence-notices.json`.
- **The check runs before publishing.** Checking built descriptors inside every Protocol Run stops missing notices before any object reaches the lake.
- **`description` repeats `x-attribution` verbatim.** Readers inspecting the package summary or DuckLake table comment see the attribution without opening `licenses[]`.
- **`path` is pinned only for licences that require a notice.** Public-domain and CC0 descriptors keep links to their issuers' own terms pages.
- **No `x-changes` is required for OGL or Unicode.** Neither licence requires a statement of changes; SOC 2020 includes one because its descriptions already document Meridian's preparation steps.
- **Public-domain sources require no notice keys.** Courtesy citations requested by US Government agencies (Census, CDC, SEC) live in `description`.
