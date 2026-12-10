# Natural Earth test fixtures

Synthetic ESRI Shapefile zips built with DuckDB's `spatial` extension for `arc test`:

- `ne_110m_admin_0_countries.zip`: 11 countries at 1:110m (`FRA`, `NCL`, `AGO`, `AUT`, `CIV`, `GBR`, `KOS`, `CYN`, plus `USA`, `ZAF`, `IRL` referenced by `aliases.csv`), release `5.1.1`.
- `ne_50m_admin_0_countries.zip`: the 11 countries above plus `AUS`, `IOA` and `ATC` at 1:50m (14 rows), release `5.1.1`.
- `ne_10m_admin_0_countries.zip`: the 14 countries above plus three at 1:10m (17 rows): `CSI` and `CLP`, which carry `AUS` and `FRA` in `ISO_A3_EH`, and `BRT`, which carries `-99`, release `5.1.1`.
- `ne_50m_land.zip`: three land polygons at 1:50m, two Polygons and a MultiPolygon, with `min_zoom` 0, 1.5 and 4, release `4.1.0`.
- `ne_10m_admin_1_states_provinces.zip`: eight states and provinces at 1:10m, release `5.1.1`: New South Wales and Lord Howe Island, which share `AU-NSW`; Christmas Island (`IOA`) and Northern Cyprus (`CYN`), whose codes end `~`; California, a MultiPolygon; Wien, with its one-character Korean name; a Kosovo municipality (`XK-X01~`) with a local name; and an unnamed sliver of `GBR` carrying `GB-X00`.
- `ne_10m_admin_1_bad_version.zip`: the states fixture stating release `5.2.0`.
- `ne_10m_admin_1_repeated_key.zip`: the states fixture with a second `AUS-2654`.
- `ne_10m_admin_1_unknown_country.zip`: the states fixture with a division of `ZZZ`, which is no 1:10m country.
- `ne_10m_admin_1_malformed_iso.zip`: the states fixture with a division whose `iso_3166_2` is `au-act`, neither ISO's shape nor a placeholder.
- `ne_10m_admin_1_no_key.zip`: the states fixture with a division with no `adm1_code`.
- `ne_110m_bad_version.zip`, `ne_50m_bad_version.zip`: release `5.2.0` refusal fixtures.
- `ne_50m_land_bad_version.zip`: the land fixture stating release `5.1.1`, which land is not held to.
- `ne_50m_land_no_zoom.zip`: two land polygons, the second with no `min_zoom`.
- `ne_110m_repeated_key.zip`, `ne_50m_repeated_key.zip`: duplicate `FRA` key refusal fixtures.
- `ne_110m_no_key.zip`: country with `-99` across all code columns.
- `ne_50m_missing_usa.zip`: the 1:50m fixture without `USA` (13 rows), so shipped `aliases.csv` triggers the unknown-country alias refusal.

- `published/<schema.table>.datapackage.json`: stand in for the lake steps' `out` files, the finished descriptors the stamp steps carry `created` from. Each is a placeholder naming its one resource with no `hash` or `created`: `parquet_export` needs a descriptor with a resource there, and one without either carries nothing, so each stamp keeps the `created` that `describe` wrote.
- `lake_descriptors.json`: stands in for `emit_descriptors`' `all`, the bundle of every table the lake holds, table name to descriptor, which the label check before publish compares this build against. It is the same bundle as `../../ourairports/testdata/lake_descriptors.json`. None of its tables can go: `datasets/label-agreement.json` pins values from every one of them, and a pinned value that goes missing is a stale reason, which fails the check.
- `countries_110m.described.json`, `countries_50m.described.json`, `countries_10m.described.json`, `land_50m.described.json`, `states_provinces_10m.described.json`, `country_names.described.json`: stand in for each `stamp_<table>` step's outputs (its descriptor and, as a placeholder, its Parquet) in the tests that build the tables, so each `describe_<table>` runs for real, and for each `describe_<table>`'s output in the test that the check before publish passes, so each stamp runs for real. Each is the lake's descriptor of its table, as it is in `lake_descriptors.json`. `countries_50m` is not published yet, so its fixture is the descriptor `describe_countries_50m` wrote on 2026-12-08 in a full build from Natural Earth's own files. `countries_10m`, `land_50m` and `states_provinces_10m` are not published yet either, so theirs are the descriptors their `describe` steps wrote on 2026-12-09 in a full build from Natural Earth's own files. The `countries_50m` and `countries_10m` fixtures' descriptions have since had their sentence on `country_names` brought in step with their overrides, which now say it covers the 242 countries of `countries_50m`. finetype infers a descriptor from the rows it reads, and on the fixture's few rows it types and labels some columns differently from the full table, which the label check would refuse for a reason that is not a defect.
