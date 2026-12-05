# Natural Earth test fixtures

Synthetic ESRI Shapefile zips built with DuckDB's `spatial` extension for `arc test`:

- `ne_110m_admin_0_countries.zip`: 11 countries at 1:110m (`FRA`, `NCL`, `AGO`, `AUT`, `CIV`, `GBR`, `KOS`, `CYN`, plus `USA`, `ZAF`, `IRL` referenced by `aliases.csv`), release `5.1.1`.
- `ne_50m_admin_0_countries.zip`: the 11 countries above plus `AUS`, `IOA` and `ATC` at 1:50m (14 rows), release `5.1.1`.
- `ne_110m_bad_version.zip`, `ne_50m_bad_version.zip`: release `5.2.0` refusal fixtures.
- `ne_110m_repeated_key.zip`, `ne_50m_repeated_key.zip`: duplicate `FRA` key refusal fixtures.
- `ne_110m_no_key.zip`: country with `-99` across all code columns.
- `ne_110m_missing_usa.zip`: omits `USA` so shipped `aliases.csv` triggers the unknown-country alias refusal.
- `lake_descriptors.json`, `check_before_publish.json`: lake bundle and pre-publish stand-in fixtures.

- `published/<schema.table>.datapackage.json`: stand in for the lake steps' `out` files, the finished descriptors the stamp steps carry `created` from. `lake_descriptors.json` predates these tables, so each is a placeholder naming its one resource with no `hash` or `created`: `parquet_export` needs a descriptor with a resource there, and one without either carries nothing, so each stamp keeps the `created` that `describe` wrote.
