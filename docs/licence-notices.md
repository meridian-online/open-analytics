# How a hosted dataset carries its licence's notice

Most hosted datasets are CC0 or public domain and ask nothing of a copy. Four licences do ask of a single-source dataset, and geoBoundaries' divisions add nine more that ask (CC BY 2.5, 3.0 and 3.0 IGO, DL-DE-BY 2.0, Licence Ouverte 2.0, OGL Canada 2.0, swisstopo OGD, Spain's INE Legal Notice and KOGL Type 1, below) and PDDL 1.0, which asks nothing. The four are the UK's Open Government Licence v3.0 (SOC 2020, from ONS), the Unicode License v3 (ISO 3166 country and subdivision codes and ISO 4217 currency codes, from Unicode CLDR), Apache License 2.0 (country calling codes, from Google's libphonenumber metadata) and CC BY 4.0 (UN/LOCODE, from UNECE). Each asks for something to travel with every copy, and a hosted dataset reaches a reader by three routes: the Parquet file, whose footer carries the descriptor; the lake's `meta.descriptors` table; and the dataset page on meridian.online. This guide says what each licence asks, how a descriptor carries it so that all three routes hold it, and the lines each source's descriptor carries.

## What each licence asks of a copy

Read from each licence's text.

| Licence | Asks for | Does not ask for |
|---|---|---|
| OGL v3.0 (`OGL-UK-3.0`) | the attribution statement the provider specifies (ONS: "Source: Office for National Statistics licensed under the Open Government Licence v3.0."), and where possible a link to the licence | a copy of the licence; a statement of changes (it does forbid implying official status or endorsement) |
| Unicode License v3 (`Unicode-3.0`) | the copyright and permission notice to appear "with all copies of the Data Files or Software, or in associated Documentation": the licence's full text, which opens with Unicode's copyright line | a statement of changes |
| Apache 2.0 (`Apache-2.0`) | section 4: a copy of the licence to every recipient; prominent notice that modified files were changed; the source's copyright and attribution notices retained (libphonenumber's is "Copyright (C) 2009 The Libphonenumber Authors"; it has no NOTICE file) | |
| CC BY 4.0 (`CC-BY-4.0`) | section 3(a)(1)(A), where supplied by the licensor: identification of the creator, a copyright notice, a notice that refers to the licence, a notice that refers to the disclaimer of warranties, and a URI to the material; and an indication of changes (3(a)(1)(B)); and that it is under CC BY 4.0 with the licence's text or URI (3(a)(1)(C)) | a copy of the licence (a URI is enough) |
| CC BY 2.5, 3.0 and 3.0 IGO (`CC-BY-2.5`, `CC-BY-3.0`, `CC-BY-3.0-IGO`) | section 4(b): the copyright notices kept intact, the original author's name, the work's title and URI where supplied, and for an adaptation a credit identifying the work's use in it; section 4(a): a copy of the licence or its URI with every copy | a statement of what changed beyond that credit |
| DL-DE-BY 2.0 (`DL-DE-BY-2.0`) | the provider's designation, the annotation `dl-de/by-2-0` with a link to the licence, and a reference to the dataset; changes marked as such | a copy of the licence |
| Licence Ouverte 2.0 (`etalab-2.0`) | the source (at least the producer's name) and the date of its last update, which a link may give | a statement of changes |
| OGL Canada 2.0 (`OGL-Canada-2.0`) | the provider's attribution statement, or where none is given "Contains information licensed under the Open Government Licence – Canada", and where possible a link to the licence | a statement of changes |
| swisstopo Terms of Use for Free Geodata (`swisstopo-OGD`) | one of swisstopo's specified source references (including "Federal Office of Topography swisstopo" or `©swisstopo`) attached to any digital or analogue representation, publication or dissemination | a copy of the licence; a statement of changes |
| Spain INE Legal Notice (`INE-ES`) | CC BY 4.0 plus INE's general reuse conditions: source citation naming `www.ine.es` ("Prepared by the author using data extracted from the INE website: www.ine.es" when processed), date of last update where included in the original, indication of changes, and no suggestion of INE sponsorship or support | a copy of the licence |
| Korea Open Government License Type 1 (`KOGL-BY`) | source or copyright indication (institution, year, work and KOGL Type 1) and a hyperlink to the source website where possible online; no suggestion of sponsorship or a special relationship with the institution | a copy of the licence; a statement of changes |

`CC0-1.0`, `PDDL-1.0`, `other-pd` and `notspecified` ask nothing, and their descriptors carry no notice.

## How a descriptor carries it

The notice rides on the `licenses[]` entry it answers to, in three extension keys:

- `x-attribution`: the line the source asks for: who, the copyright, the source, the licence's name.
- `x-changes`: what Meridian did to the source.
- `x-licence-text`: the licence's full text, where the licence asks for a copy.

It sits beside its licence so a package built from two sources under two licences carries two notices without a second structure. A notice at package level does not count, because the entry names the licence and so carries what it asks.

The package `description` must also contain the `x-attribution` line verbatim, so a reader of the description, and the lake's table comment, see it without opening the entry.

`datasets/licence-notices.json` says, per licence identifier, what that licence asks, with the `clause` it is read from. A clause is the reading of the licence, a paraphrase or excerpts stitched together, not a quotation. Its keys are `path` (the licence URL the entry's `path` must be; held only for a licence that asks for a notice, since the public-domain and CC0 descriptors point at their several issuers' terms pages), `attribution` (`x-attribution` required), `copyright` (the attribution must carry `©` or `Copyright`), `names_licence` (a string the attribution must contain; for OGL it means the attribution must name the licence, which ONS's specified statement does, and a provider whose specified statement does not would need the table entry revisited), `changes` (`x-changes` required) and `text_marker` (`x-licence-text` required and must contain it). Rule 10 of `scripts/check_descriptors.py`, `licence.notice`, holds every descriptor under `datasets/` to its licence's entry, unpublished descriptors included, so a descriptor that lacks its notice is stopped before it publishes. A licence identifier the table does not list is refused: a new licence cannot publish until someone has read it and added it. A table that is missing, unparseable or carries an unknown key is an error, not a pass. Descriptors under `examples/` are not read by this rule, since their Parquet is published nowhere.

## Where it travels

- **The download.** The Parquet footer carries the whole descriptor, and the self-described half of `check_descriptors.py` holds the footer to the repo copy, treating only `description`, `title` and `$comment` as prose. The notice keys are not prose, so a footer that lacks or differs from the repo's notice is a disagreement. Nothing new is needed.
- **The lake.** arcform's lake publish writes the whole descriptor into the lake's `meta.descriptors` table and the package description as the table comment, so the notice and the attribution line arrive there with it. The SOC 2020 tables' were read back from the live catalogue at their first publish on 2026-11-14 (see [`docs/publishing.md`](publishing.md)). This repo's CI does not read the lake and does not check this.
- **The page.** The dataset page will show each licence entry's `x-attribution` and `x-changes`, with the entry's `path` as a link to the licence. That change is still to come. The page lives in the website repo and transcribes descriptor fields by hand, held to the descriptors by that repo's parity test, so the page and its test change there.

## Each source's lines

Each source's lines go in its Protocol's overrides, on the `licenses` entry, and the description repeats the attribution.

### SOC 2020

`x-attribution` is the same on all three descriptors: "Source: Office for National Statistics licensed under the Open Government Licence v3.0." `x-changes` says what Meridian did for each table, as committed in `datasets/soc_2020/*.overrides.json`. Published through the lake publish on 2026-11-14.

### CLDR codes (country, subdivision, currency)

`x-attribution`, with `<NN>` the CLDR release and `<year>` the year of Unicode's copyright line in that release's `license.txt`:

> Codes and English names from the Unicode Common Locale Data Repository (CLDR) v<NN>, © 1991–<year> Unicode, Inc., under the Unicode License v3. Code elements are assigned by ISO 3166/MA.

For the currency codes, name SIX as the maintenance agency in place of the ISO 3166/MA sentence. `x-licence-text` is the full `license.txt` of that CLDR release. No `x-changes` is required.

### Country calling codes (libphonenumber)

`x-attribution`, with `<X.Y.Z>` the libphonenumber release:

> Country calling codes derived from libphonenumber's PhoneNumberMetadata.xml (v<X.Y.Z>), Copyright (C) 2009 The Libphonenumber Authors, licensed under the Apache License 2.0. Assignments are made by the ITU.

`x-changes`: "Meridian grouped and sorted the entries." `x-licence-text` is the full Apache License 2.0 text.

### UN/LOCODE

`x-attribution`, with `<release>` the UN/LOCODE release:

> UN/LOCODE, release <release>, © United Nations Economic Commission for Europe, from unlocode.unece.org, licensed under CC BY 4.0.

`x-changes`, as `unece/unlocode`'s descriptor carries it: "Meridian kept one row per code, taking the names of a code's other lines as its alternative names; added a row for each country; added columns derived from UNECE's (the code as data carries it, the parent code, the subdivision's name from UNECE's subdivision list, a true or false column for each function, the entry date as a year and month, and latitude and longitude in decimal degrees); left out the reference entries, which carry no code, and the IATA column; and sorted the rows by code." The licensing review's shorter line ("Meridian selected columns and sorted the entries") was written before the table was built, and would understate the changes the licence asks a copy to indicate. The licence's URI is the entry's `path`, which is enough; no licence text is carried. The descriptor was built on 2026-12-09, the first under CC BY 4.0, and was published on 2026-12-16.

### geoBoundaries divisions

`geoboundaries/adm2_simplified` and `geoboundaries/adm3_simplified` carry one `licenses[]` entry for each licence their rows are under, and each row's `licence` names its entry. `x-attribution` names geoBoundaries' release and its citation, and says that the copyright is the source each row names in `source`, so one line covers every source under that licence; `CC-BY-4.0`'s also names geoBoundaries itself, whose own work is CC BY 4.0, and is on both tables whatever their rows. OGL Canada's line opens with the statement the licence gives where a provider specifies none, DL-DE-BY's names the licence by `dl-de/by-2-0` and points at each row's `source_url` for the dataset, Etalab's points at `boundary_year` for the date, swisstopo's carries its mandatory source reference (`Federal Office of Topography swisstopo` and `©swisstopo`), INE's carries its processed-data wording (`Prepared by the author using data extracted from the INE website: www.ine.es`) with `boundary_year` and CC BY 4.0, and KOGL Type 1's points at `source`, `source_url` and `boundary_year` and names `KOGL Type 1`. `x-changes`, on the CC BY, DL-DE-BY and INE-ES entries, is the same for each: "geoBoundaries standardised the source's boundaries and simplified their outlines; Meridian combined geoBoundaries' simplified per-country files into one table per level, added to each division its country file's source, licence and year, set a shapeISO not in ISO 3166-2's shape to NULL, left out countries whose licence asks for more than attribution, and sorted the rows by shape_id." The licences' URIs are the entries' `path`; no licence text is carried. The descriptors were rebuilt on 2026-12-12 after reading swisstopo, INE, KOGL Type 1 and Singapore's Open Data Licence v1.0 (which stays out because it requires indemnifying the agency and grants no rights to downstream sub-licensees), and first published on 2026-12-16.

### SEC filers (`sec/submissions`)

Read at the issuer on 2026-12-23. [SEC's privacy and security policy](https://www.sec.gov/about/privacy-information) says information on its site is public and may be copied or distributed without its permission, and asks to be cited as the source, so the licence is `other-pd` and needs no `x-attribution`. The description cites SEC and says it does not endorse the table. SEC's seal and logo are not used, and its name appears only to say where the data comes from. The licence covers the file; leaving people's records out of the table is Meridian's own rule, set out in [`datasets/submissions/README.md`](../datasets/submissions/README.md).

### Postcode reference data (Census, ONS, MHCLG, ABS, Welsh Government)

Each licence and its notice were read at the issuer on 2026-12-22, and the Welsh Government's on 2026-12-23.

- **Census Bureau (`other-pd`)**, for `census/zcta_2020`, `census/acs_zcta` and `census/zcta_2020_outlines`. A US Government work in the public domain, which asks for no notice. The descriptions cite the Census Bureau as the source, as Census asks, and say Census does not endorse the tables.
- **ONS Postcode Directory (`OGL-UK-3.0`)**, for `ons/postcodes_gb`. ONS specifies three statements, carried verbatim as `x-attribution` and in the description:

  > Contains OS data © Crown copyright and database right 2026. Contains Royal Mail data © Royal Mail copyright and database right 2026. Source: Office for National Statistics licensed under the Open Government Licence v.3.0.

  ONS writes `v.3.0` and the notice check looks for `Open Government Licence v3.0`, so the attribution ends with one more sentence, "Licensed under the Open Government Licence v3.0." The year is the release's. `x-changes` says which rows and columns were left out and what was derived. ONS's grant excludes "Northern Ireland data (postcodes starting with BT)"; [`postcode-reference-data.md`](postcode-reference-data.md) says how the Protocol keeps those rows out. The Gridlink name and logo are not used.
- **MHCLG (`OGL-UK-3.0`)**, for `mhclg/imd_england`. MHCLG specifies no statement, so the licence's default applies after a line naming the source: "Source: Ministry of Housing, Communities and Local Government, English Indices of Deprivation 2025. Contains public sector information licensed under the Open Government Licence v3.0."
- **Welsh Government (`OGL-UK-3.0`)**, for `welsh_government/wimd`. The guidance sheet of its spreadsheet of WIMD 2025 ranks says "All content is available under the Open Government Licence v3.0, except where otherwise stated", nothing on the ranks states otherwise, and the copyright statement StatsWales links to (<https://www.gov.wales/copyright-statement>) gives the same licence for everything but logos. It specifies no attribution statement, so the licence's default applies after a line naming the source: "Source: Welsh Government, Welsh Index of Multiple Deprivation 2025. Contains public sector information licensed under the Open Government Licence v3.0." The logo is not used.
- **ABS (`CC-BY-4.0`)**, for `abs/poa_2021`, `abs/seifa_poa_2021` and `abs/poa_2021_outlines`: "Based on Australian Bureau of Statistics data: <product>, © Commonwealth of Australia, from abs.gov.au, licensed under CC BY 4.0.", with `x-changes`. "Based on" is used because the tables are derived, not copied. The ABS logo and the Commonwealth Coat of Arms are not used, and nothing suggests the ABS endorses the tables.
- **Statistics Canada: not hosted.** Its forward sortation area table is marked as holding material copied with permission from Canada Post Corporation, and its licence FAQ excludes third-party material and "postal products". [`postcode-reference-data.md`](postcode-reference-data.md) records the finding.

## Decisions

- **The notice rides on the licence entry.** The alternatives were a package-level `x-meridian-attribution` object, which mirrors `x-meridian-code-list` but separates the notice from its licence, so a two-licence package needs a list keyed back to the identifiers; and side files or a second footer key (a `NOTICE` object beside the Parquet, or the licence text under its own footer key), which miss the lake, since it keeps the descriptor and nothing else, and break the rule that a URL is the only thing a reader needs. The entry route was measured: the Frictionless reference implementation (5.19.0) loads a licence entry with an extra key. If `describe` ever drops the keys from a licence entry, the package-level object is the fallback.
- **The full licence text goes into the descriptor for Unicode and Apache**, not a link. Apache asks that every recipient get a copy and Unicode that its notice appear "with all copies", and the footer and the lake copy are copies.
- **An unread licence identifier fails the check**, so a new licence cannot publish without someone reading what it asks.
- **The rule reads unpublished descriptors too**, because its point is to stop a descriptor before it publishes.
- **The description repeats the attribution line**, so the lake's table comment and any reader of the description see it.
- **`path` is held only for licences that ask for a notice.** Public-domain and CC0 descriptors keep their issuers' terms pages.
- **No statement of changes is required for OGL or Unicode**, since their texts do not ask for one. SOC 2020 carries one anyway because its descriptions already say what Meridian did.
- **Nothing is required of public-domain sources.** Credits they ask for as courtesy (Census, CDC's reuse lines) can use the same keys later.
