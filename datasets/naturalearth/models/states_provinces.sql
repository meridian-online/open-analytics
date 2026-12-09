-- The states and provinces table at 1:10m: one row per first-level division Natural
-- Earth draws, keyed on adm1_code, with its ISO 3166-2 code, the iso_a3 of its country in
-- countries_10m (see load.sql for both), its names in every language Natural Earth
-- carries, and its shape as GeoJSON text, so a reader needs neither the spatial extension
-- nor the network to draw it.
CREATE OR REPLACE TABLE states_provinces_10m_out AS
SELECT
  adm1_code,
  iso_3166_2,
  country_iso_a3 AS iso_a3,
  name,
  name_alt,
  name_local,
  type,
  type_en,
  name_ar,
  name_bn,
  name_de,
  name_el,
  name_en,
  name_es,
  name_fa,
  name_fr,
  name_he,
  name_hi,
  name_hu,
  name_id,
  name_it,
  name_ja,
  name_ko,
  name_nl,
  name_pl,
  name_pt,
  name_ru,
  name_sv,
  name_tr,
  name_uk,
  name_ur,
  name_vi,
  name_zh,
  name_zht,
  ST_AsGeoJSON(geom) AS geom
FROM ne_states_provinces_10m;
