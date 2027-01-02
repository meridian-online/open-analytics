#!/usr/bin/env python3
"""Build, verify, and publish the open lake's compact reference-dataset discovery index.

Writes `catalog/reference-index.json.gz` beside `catalog/open.ducklake` on Cloudflare R2
(`https://openlake.meridian.online/catalog/reference-index.json.gz`) in ReferenceIndex v1
format for local reference-data join suggestions.

Each dataset's metadata comes from the DuckLake catalogue (`meta.descriptors`,
`meta.fields`, and snapshot publication records via `lake_catalogue.py`), and its keys
and row count come from its readable Parquet copy:

  - Exact Bloom filters (`exact_bloom`, 10 bits/key, k = 7 via deterministic SHA-256
    double hashing) for datasets with at most 150,000 distinct canonical keys. Datasets
    that share a key domain (US ZCTAs, Australian Postal Areas) share one filter entry
    built from the canonical superset table.
  - Prefix Bloom filters (`prefix_bloom`) for multi-million-row datasets: `gb_sector`
    for `ons/postcodes_gb`, `lei_lou_mod97` for `gleif/lei`, and `ndc_labeler` for
    `fda/ndc`.
  - Deterministic dataset ordering (ascending `id`), deterministic filter ordering
    (ascending `filter_id`), deterministic `generated_at` (from the newest catalogue
    snapshot), multi-key entries (`iso_a3` and `iso_a2` for Natural Earth country
    tables), and deterministic gzip framing (`mtime=0`).

Subcommands:

  build             build and validate a local `reference-index.json.gz`
  publish           build, validate, and upload `catalog/reference-index.json.gz` to R2
  verify            compare a served or local `reference-index.json.gz` with the catalogue
  publish-protocol  run `arc run --publish` in a Protocol folder, then publish the index

Exit codes:
  0  succeeded (for `verify`, the index matches the catalogue)
  1  disagreement, validation failure, or failed publish
  2  could not complete (missing credential, unreachable catalogue or endpoint, bad args)
"""

from __future__ import annotations

import argparse
import base64
import gzip
import hashlib
import hmac
import http.client
import json
import os
import re
import secrets
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

import duckdb
import yaml

from lake_catalogue import LakeError, PUBLIC_CATALOG, iso_second, read_lake
from protocol_steps import every_step

EXIT_OK = 0
EXIT_FAILED = 1
EXIT_ERROR = 2

INDEX_SCHEMA_VERSION = 1
INDEX_KEY = "catalog/reference-index.json.gz"
DEFAULT_PUBLIC_BASE = "https://openlake.meridian.online/"
DEFAULT_BUCKET = "meridian-open"
DEFAULT_REGION = "auto"
CACHE_CONTROL = "public, max-age=60"
MAX_AGE_LIMIT = 60
CONTENT_TYPE = "application/gzip"
USER_AGENT = "meridian-open-analytics reference-index (+https://github.com/meridian-online/open-analytics)"

BLOOM_BITS_PER_KEY = 10
BLOOM_HASHES = 7
MIN_BLOOM_BITS = 256
EXACT_BLOOM_MAX_KEYS = 150_000
MAX_INDEX_GZ_BYTES = 1_500_000
MAX_DECOMPRESSED_INDEX_BYTES = 32 * 1024 * 1024

HEX64 = re.compile(r"^[0-9a-f]{64}$")
MAX_AGE_RE = re.compile(r"(?:^|[,\s])max-age=(\d+)")

# Tables in open.ducklake that are auxiliary crosswalks, land masks, or search-title
# indices rather than reference lookup tables.
EXCLUDED_TABLES = frozenset(
    {
        "naturalearth.land_50m",
        "library.edgar_lei",
        "bls.soc_2010_to_2018",
        "bls.soc_2018_titles",
        "census.naics_2017_to_2022",
        "census.naics_2022_titles",
        "census.schedule_b_2021_to_2022",
        "ons.soc_2010_to_2020",
        "ons.soc_2020_titles",
    }
)

BUNDLED_TABLES = frozenset(
    {
        "naturalearth.countries_110m",
        "naturalearth.country_names",
    }
)

# Shared filter IDs for datasets that share an identical key domain.
SHARED_FILTER_IDS: dict[tuple[str, str], str] = {
    ("abs.poa_2021", "poa_code"): "au_poa_2021",
    ("abs.poa_2021_outlines", "poa_code"): "au_poa_2021",
    ("abs.seifa_poa_2021", "poa_code"): "au_poa_2021",
    ("census.zcta_2020", "zcta"): "us_zcta_2020",
    ("census.zcta_2020_outlines", "zcta"): "us_zcta_2020",
    ("census.acs_zcta", "zcta"): "us_zcta_2020",
}

# Canonical superset table for each shared filter so the full key set is indexed once
# from the compact attribute table rather than a subset or large geometry file.
SHARED_FILTER_CANONICAL: dict[str, tuple[str, str]] = {
    "au_poa_2021": ("abs.poa_2021", "poa_code"),
    "us_zcta_2020": ("census.zcta_2020", "zcta"),
}

# Multi-million-row datasets use a compact prefix Bloom filter rather than a full-key filter.
PREFIX_FILTER_RULES: dict[tuple[str, str], str] = {
    ("ons.postcodes_gb", "postcode"): "gb_sector",
    ("gleif.lei", "lei"): "lei_lou_mod97",
    ("fda.ndc", "code"): "ndc_labeler",
}

VALID_PREFIX_RULES = frozenset({"gb_sector", "lei_lou_mod97", "ndc_labeler"})

# Per-(table, column) normalisation rule overrides.
NORMALISATION_OVERRIDES: dict[tuple[str, str], str] = {
    ("ons.postcodes_gb", "postcode"): "gb_postcode",
    ("census.zcta_2020", "zcta"): "us_zip5",
    ("census.zcta_2020_outlines", "zcta"): "us_zip5",
    ("census.acs_zcta", "zcta"): "us_zip5",
    ("abs.poa_2021", "poa_code"): "au_postcode4",
    ("abs.poa_2021_outlines", "poa_code"): "au_postcode4",
    ("abs.seifa_poa_2021", "poa_code"): "au_postcode4",
    ("census.fips", "code"): "fips_code",
    ("ons.soc_2020", "code"): "fixed_width_4",
    ("naturalearth.country_names", "name_key"): "country_name_fold",
    ("fda.ndc", "code"): "plain_trim",
}

VALID_NORMALISATIONS = frozenset(
    {
        "gb_postcode",
        "us_zip5",
        "au_postcode4",
        "fips_code",
        "fixed_width_4",
        "upper_trim",
        "country_name_fold",
        "plain_trim",
    }
)

# Column-name hints used for guarded generic recall and postcode fallback when
# spreadsheets drop leading zeros.
NAME_HINTS: dict[tuple[str, str], list[str]] = {
    ("ons.postcodes_gb", "postcode"): [
        "postcode",
        "post_code",
        "postal_code",
        "postal",
        "uk_postcode",
        "gb_postcode",
    ],
    ("census.zcta_2020", "zcta"): ["zip", "zipcode", "zip_code", "zcta", "postal_code", "postcode"],
    ("census.zcta_2020_outlines", "zcta"): ["zip", "zipcode", "zip_code", "zcta", "postal_code"],
    ("census.acs_zcta", "zcta"): ["zip", "zipcode", "zip_code", "zcta", "postal_code"],
    ("abs.poa_2021", "poa_code"): [
        "postcode",
        "post_code",
        "postal_code",
        "poa",
        "poa_code",
        "au_postcode",
    ],
    ("abs.poa_2021_outlines", "poa_code"): ["postcode", "post_code", "postal_code", "poa", "poa_code"],
    ("abs.seifa_poa_2021", "poa_code"): ["postcode", "post_code", "postal_code", "poa", "poa_code"],
    ("census.fips", "code"): ["fips", "fips_code", "county_fips", "state_fips", "geoid"],
    ("bls.soc_2018", "code"): ["soc", "soc_code", "soc_2018", "occupation_code"],
    ("ons.soc_2020", "code"): ["soc", "soc_code", "soc_2020", "uk_soc", "occupation_code"],
    ("mhclg.imd_england", "lsoa_code"): ["lsoa", "lsoa_code", "lsoa21cd", "lsoa11cd"],
    ("welsh_government.wimd", "lsoa_code"): ["lsoa", "lsoa_code", "lsoa21cd", "lsoa11cd"],
    ("sec.company_tickers_exchange", "cik"): ["cik", "sec_cik"],
    ("sec.submissions", "cik"): ["cik", "sec_cik"],
    ("naturalearth.states_provinces_10m", "adm1_code"): [
        "adm1",
        "adm1_code",
        "state_code",
        "province_code",
    ],
    ("geoboundaries.adm2_simplified", "shape_id"): ["shape_id", "shapeid", "adm2_id"],
    ("geoboundaries.adm3_simplified", "shape_id"): ["shape_id", "shapeid", "adm3_id"],
}

# Natural Earth country tables expose both iso_a3 and iso_a2 as joinable keys.
COUNTRY_TABLES = frozenset(
    {
        "naturalearth.countries_110m",
        "naturalearth.countries_50m",
        "naturalearth.countries_10m",
    }
)


class IndexError_(Exception):
    """Operational error: could not read the catalogue, Parquet file, or object store."""


class ValidationError(Exception):
    """Schema, budget, or contract violation in a ReferenceIndex."""


# --------------------------------------------------------------------- Bloom & keys


def build_bloom(
    keys: Iterable[str],
    *,
    bits_per_key: int = BLOOM_BITS_PER_KEY,
    num_hashes: int = BLOOM_HASHES,
) -> dict[str, Any]:
    """Deterministic SHA-256 double-hashed Bloom filter (LSB-first bit layout).

    Bit-for-bit identical to Brightfield's Rust `BloomFilter::from_keys` / `contains`,
    which widens `h1` and `h2` to `u128` (non-wrapping arithmetic) before taking the
    modulus: `h1 = u64_le(sha256[0..8])`, `h2 = u64_le(sha256[8..16]) | 1`,
    `bit_i = (u128(h1) + i * u128(h2)) % num_bits`.
    """
    unique = sorted(set(keys))
    n = max(len(unique), 1)
    num_bits = max(MIN_BLOOM_BITS, ((n * max(bits_per_key, 1) + 7) // 8) * 8)
    hashes = max(num_hashes, 1)
    buf = bytearray(num_bits // 8)
    for key in unique:
        digest = hashlib.sha256(key.encode("utf-8")).digest()
        h1 = int.from_bytes(digest[0:8], "little")
        h2 = int.from_bytes(digest[8:16], "little") | 1
        for i in range(hashes):
            bit = (h1 + i * h2) % num_bits
            buf[bit >> 3] |= 1 << (bit & 7)
    return {
        "num_bits": num_bits,
        "num_hashes": hashes,
        "bits_b64": base64.b64encode(bytes(buf)).decode("ascii"),
    }


def bloom_contains(filter_obj: dict[str, Any], key: str) -> bool:
    """Test membership in an encoded `exact_bloom` or `prefix_bloom` dict (non-wrapping u128 math)."""
    num_bits = int(filter_obj["num_bits"])
    num_hashes = int(filter_obj["num_hashes"])
    buf = base64.b64decode(filter_obj["bits_b64"])
    digest = hashlib.sha256(key.encode("utf-8")).digest()
    h1 = int.from_bytes(digest[0:8], "little")
    h2 = int.from_bytes(digest[8:16], "little") | 1
    for i in range(num_hashes):
        bit = (h1 + i * h2) % num_bits
        if (buf[bit >> 3] & (1 << (bit & 7))) == 0:
            return False
    return True


def canonicalise_key(rule: str, raw: str) -> str:
    s = raw.strip()
    if rule == "gb_postcode":
        compact = re.sub(r"[\s-]+", "", s.upper())
        if 5 <= len(compact) <= 7:
            return f"{compact[:-3]} {compact[-3:]}"
        return s.upper()
    if rule == "us_zip5":
        if "-" in s:
            left = s.split("-", 1)[0].strip()
            return left.zfill(5) if left.isdigit() and 1 <= len(left) <= 5 else left
        if s.isdigit() and 8 <= len(s) <= 9:
            return s.zfill(9)[:5]
        if s.isdigit() and 1 <= len(s) <= 5:
            return s.zfill(5)
        return s
    if rule == "au_postcode4":
        return s.zfill(4) if s.isdigit() and 1 <= len(s) <= 4 else s
    if rule == "fips_code":
        if s.isdigit():
            if 3 <= len(s) <= 5:
                return s.zfill(5)
            if 1 <= len(s) <= 2:
                return s.zfill(2)
        return s
    if rule == "fixed_width_4":
        return s.zfill(4) if s.isdigit() and 1 <= len(s) <= 4 else s
    if rule == "country_name_fold":
        return s.lower()
    if rule == "plain_trim":
        return s
    return s.upper()


def extract_prefix(rule: str, canonical: str) -> str | None:
    if rule == "gb_sector":
        if len(canonical) >= 6 and canonical[-4] == " ":
            return canonical[:-2]
        return None
    if rule == "lei_lou_mod97":
        if len(canonical) == 20 and canonical.isascii() and canonical.isalnum():
            return canonical[:4]
        return None
    if rule == "ndc_labeler":
        if "-" in canonical:
            left = canonical.split("-", 1)[0]
            return left if left else None
        return canonical[:5] if len(canonical) >= 5 else None
    raise ValueError(f"unknown prefix rule: {rule}")


# --------------------------------------------------------------------- catalogue reads


def _clean_catalog_url(catalog: str) -> str:
    cleaned = catalog.removeprefix("ducklake:")
    if cleaned.startswith(("http://", "https://")):
        parts = urllib.parse.urlsplit(cleaned)
        return urllib.parse.urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))
    return cleaned


def _attach_catalog_url(catalog: str, bypass_edge: bool) -> str:
    cleaned = catalog.removeprefix("ducklake:")
    if bypass_edge and cleaned.startswith(("http://", "https://")) and "?" not in cleaned:
        return f"{cleaned}?v={secrets.token_hex(8)}"
    return cleaned


def _parquet_read_url(url: str, sha256: str, bypass_edge: bool) -> str:
    if bypass_edge and url.startswith(("http://", "https://")):
        sep = "&" if "?" in url else "?"
        return f"{url}{sep}v={sha256[:16]}"
    return url


def _duckdb_connect(need_httpfs: bool) -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    try:
        con.execute("INSTALL ducklake; LOAD ducklake")
        if need_httpfs:
            con.execute("INSTALL httpfs; LOAD httpfs")
    except duckdb.Error as exc:
        con.close()
        raise IndexError_(f"cannot load DuckDB extensions: {exc}") from exc
    return con


def _read_catalogue_meta(
    attach_url: str,
) -> tuple[dict[str, list[dict[str, Any]]], str | None]:
    """Read `meta.fields` (grouped by table_name, ordered by ordinal) and latest snapshot time."""
    con = _duckdb_connect(need_httpfs=attach_url.startswith(("http://", "https://")))
    try:
        quoted = "'" + f"ducklake:{attach_url}".replace("'", "''") + "'"
        con.execute(f"ATTACH {quoted} AS lake (READ_ONLY)")
        field_rows = con.execute(
            """
            SELECT
                table_name,
                column_name,
                ordinal,
                type,
                finetype_label,
                description,
                constraints::VARCHAR,
                is_key
            FROM lake.meta.fields
            ORDER BY table_name, ordinal
            """
        ).fetchall()
        snap_row = con.execute(
            "SELECT epoch_us(max(snapshot_time)) FROM ducklake_snapshots('lake')"
        ).fetchone()
    except duckdb.Error as exc:
        raise IndexError_(f"cannot read catalogue metadata from {attach_url}: {exc}") from exc
    finally:
        con.close()

    fields_by_table: dict[str, list[dict[str, Any]]] = {}
    for table_name, col, ordinal, typ, ft, desc, constraints, is_key in field_rows:
        fields_by_table.setdefault(str(table_name), []).append(
            {
                "column_name": str(col),
                "ordinal": int(ordinal) if ordinal is not None else 0,
                "type": str(typ) if typ else "string",
                "finetype_label": str(ft) if ft else None,
                "description": str(desc) if desc else None,
                "constraints": constraints,
                "is_key": bool(is_key),
            }
        )
    latest_time = iso_second(int(snap_row[0])) if snap_row and snap_row[0] is not None else None
    return fields_by_table, latest_time


def _read_parquet_row_count(con: duckdb.DuckDBPyConnection, parquet_url: str) -> int:
    escaped = parquet_url.replace("'", "''")
    try:
        row = con.execute(
            f"SELECT coalesce(sum(num_rows), 0) FROM parquet_file_metadata('{escaped}')"
        ).fetchone()
    except duckdb.Error as exc:
        raise IndexError_(f"cannot read row count from {parquet_url}: {exc}") from exc
    return int(row[0]) if row and row[0] is not None else 0


def _read_distinct_keys(
    con: duckdb.DuckDBPyConnection,
    parquet_url: str,
    column: str,
    prefix_rule: str | None,
) -> set[str]:
    escaped = parquet_url.replace("'", "''")
    qcol = '"' + column.replace('"', '""') + '"'
    trimmed = f"trim(CAST({qcol} AS VARCHAR))"
    if prefix_rule == "gb_sector":
        compact = f"regexp_replace(upper({trimmed}), '[\\s-]+', '', 'g')"
        expr = (
            f"CASE WHEN length({compact}) BETWEEN 5 AND 7 "
            f"THEN left({compact}, length({compact}) - 3) || ' ' || "
            f"substr({compact}, length({compact}) - 2, 1) "
            f"ELSE NULL END"
        )
    elif prefix_rule == "lei_lou_mod97":
        upper = f"upper({trimmed})"
        expr = f"CASE WHEN length({upper}) = 20 THEN left({upper}, 4) ELSE NULL END"
    elif prefix_rule == "ndc_labeler":
        expr = (
            f"CASE WHEN strpos({trimmed}, '-') > 0 THEN split_part({trimmed}, '-', 1) "
            f"WHEN length({trimmed}) >= 5 THEN left({trimmed}, 5) "
            f"ELSE NULL END"
        )
    elif prefix_rule is None:
        expr = trimmed
    else:
        raise ValidationError(f"unknown prefix rule: {prefix_rule}")

    sql = (
        f"SELECT DISTINCT {expr} AS k FROM read_parquet('{escaped}') "
        f"WHERE {qcol} IS NOT NULL AND {trimmed} <> ''"
    )
    try:
        rows = con.execute(sql).fetchall()
    except duckdb.Error as exc:
        raise IndexError_(f"cannot read column {column!r} from {parquet_url}: {exc}") from exc
    return {str(r[0]) for r in rows if r[0] is not None and str(r[0]) != ""}


# --------------------------------------------------------------------- index builder


def build_index(
    catalog: str = PUBLIC_CATALOG,
    *,
    bypass_edge: bool = False,
    generated_at: str | None = None,
    exact_bloom_max_keys: int = EXACT_BLOOM_MAX_KEYS,
    verbose: bool = True,
) -> dict[str, Any]:
    """Build a validated ReferenceIndex v1 dict from `catalog`."""
    attach_url = _attach_catalog_url(catalog, bypass_edge)
    canonical_catalog_url = _clean_catalog_url(catalog)

    try:
        lake = read_lake(attach_url, bypass_edge=bypass_edge)
    except LakeError as exc:
        raise IndexError_(str(exc)) from exc

    fields_by_table, latest_snapshot_time = _read_catalogue_meta(attach_url)

    # First pass: collect eligible tables and their published URLs/digests/fields so
    # shared filters can pick their canonical superset table before indexing keys.
    @dataclass
    class _TableInfo:
        table_name: str
        dataset_id: str
        desc: dict[str, Any]
        url: str
        read_url: str
        sha256: str
        download_bytes: int
        fields: list[dict[str, Any]]
        key_fields: list[dict[str, Any]]

    eligible: dict[str, _TableInfo] = {}
    for table_name in sorted(lake.stored):
        if table_name in EXCLUDED_TABLES:
            continue
        desc = lake.stored[table_name]
        resources = desc.get("resources") or []
        if not resources or not isinstance(resources[0], dict) or not isinstance(resources[0].get("path"), str):
            raise IndexError_(
                f"{table_name}: stored descriptor declares no resources[0].path"
            )
        url = str(resources[0]["path"])
        fields = fields_by_table.get(table_name) or []
        if not fields:
            raise IndexError_(
                f"{table_name}: catalogue meta.fields has no rows for this table"
            )
        key_fields = [f for f in fields if f.get("is_key")]
        if not key_fields:
            raise IndexError_(
                f"{table_name}: catalogue meta.fields marks no column with is_key = true"
            )
        try:
            pub = lake.publication(table_name, url)
        except LakeError as exc:
            raise IndexError_(str(exc)) from exc
        eligible[table_name] = _TableInfo(
            table_name=table_name,
            dataset_id=table_name.replace(".", "/", 1),
            desc=desc,
            url=url,
            read_url=_parquet_read_url(url, pub.sha256, bypass_edge),
            sha256=pub.sha256,
            download_bytes=pub.bytes,
            fields=fields,
            key_fields=key_fields,
        )

    need_httpfs = any(t.read_url.startswith(("http://", "https://")) for t in eligible.values())
    con = _duckdb_connect(need_httpfs=need_httpfs)
    filters: dict[str, dict[str, Any]] = {}
    datasets: list[dict[str, Any]] = []

    def ensure_filter(
        filter_id: str,
        table_info: _TableInfo,
        column: str,
        norm: str,
        prefix_rule: str | None,
    ) -> None:
        if filter_id in filters:
            return
        # For a shared filter, prefer its canonical superset table when present in the lake.
        src_info, src_col = table_info, column
        canonical = SHARED_FILTER_CANONICAL.get(filter_id)
        if canonical is not None and canonical[0] in eligible:
            src_info, src_col = eligible[canonical[0]], canonical[1]

        if verbose:
            print(
                f"  indexing {src_info.table_name}.{src_col} -> {filter_id}...",
                file=sys.stderr,
                flush=True,
            )
        raw_keys = _read_distinct_keys(con, src_info.read_url, src_col, prefix_rule)
        if prefix_rule:
            if prefix_rule == "lei_lou_mod97":
                keys_to_hash = {k for k in raw_keys if len(k) == 4 and k.isascii() and k.isalnum()}
            else:
                keys_to_hash = raw_keys
            bloom = build_bloom(keys_to_hash)
            filters[filter_id] = {
                "kind": "prefix_bloom",
                "prefix_rule": prefix_rule,
                **bloom,
            }
        else:
            canon_keys = {canonicalise_key(norm, k) for k in raw_keys if k}
            if len(canon_keys) > exact_bloom_max_keys:
                raise ValidationError(
                    f"{src_info.table_name}.{src_col} has {len(canon_keys):,} distinct keys, "
                    f"exceeding the ExactBloom cap of {exact_bloom_max_keys:,}; configure a "
                    "PrefixBloom rule before publishing"
                )
            bloom = build_bloom(canon_keys)
            filters[filter_id] = {
                "kind": "exact_bloom",
                **bloom,
            }

    try:
        for table_name in sorted(eligible):
            info = eligible[table_name]
            desc = info.desc
            lic = (desc.get("licenses") or [{}])[0]
            if not isinstance(lic, dict):
                lic = {}
            licence_spdx = str(lic.get("name") or "unknown")
            licence_title = str(lic.get("title") or licence_spdx)
            attribution = str(lic.get("x-attribution") or lic.get("title") or "")

            ref_keys: list[dict[str, Any]] = []
            for kf in info.key_fields:
                col = kf["column_name"]
                constraints = json.loads(kf["constraints"]) if kf.get("constraints") else {}
                pattern = constraints.get("pattern") if isinstance(constraints, dict) else None
                ft = kf.get("finetype_label") or ""
                finetype_labels = [ft] if ft else []
                if table_name in COUNTRY_TABLES and col == "iso_a3":
                    finetype_labels = [
                        "geography.location.country_code_alpha3",
                        "geography.location.country_code",
                    ]
                elif table_name == "naturalearth.country_names" and col == "name_key":
                    finetype_labels = ["geography.location.country"]
                norm = NORMALISATION_OVERRIDES.get((table_name, col), "upper_trim")
                prefix_rule = PREFIX_FILTER_RULES.get((table_name, col))
                filter_id = SHARED_FILTER_IDS.get(
                    (table_name, col), f"{table_name.replace('.', '_')}__{col}"
                )
                ensure_filter(filter_id, info, col, norm, prefix_rule)
                ref_keys.append(
                    {
                        "column": col,
                        "data_type": kf.get("type") or "string",
                        "finetype_labels": finetype_labels,
                        "pattern": pattern,
                        "normalisation": norm,
                        "name_hints": list(NAME_HINTS.get((table_name, col), [col])),
                        "filter_id": filter_id,
                    }
                )

            # Natural Earth country tables expose iso_a2 as a second joinable key.
            if table_name in COUNTRY_TABLES and any(f["column_name"] == "iso_a2" for f in info.fields):
                iso_a2_filter = f"{table_name.replace('.', '_')}__iso_a2"
                if iso_a2_filter not in filters:
                    if verbose:
                        print(
                            f"  indexing {table_name}.iso_a2 -> {iso_a2_filter}...",
                            file=sys.stderr,
                            flush=True,
                        )
                    raw_a2 = _read_distinct_keys(con, info.read_url, "iso_a2", None)
                    canon_a2 = {
                        k.strip().upper()
                        for k in raw_a2
                        if re.fullmatch(r"[A-Za-z]{2}", k.strip())
                    }
                    if len(canon_a2) > exact_bloom_max_keys:
                        raise ValidationError(
                            f"{table_name}.iso_a2 has {len(canon_a2):,} distinct keys, "
                            f"exceeding the ExactBloom cap of {exact_bloom_max_keys:,}"
                        )
                    filters[iso_a2_filter] = {
                        "kind": "exact_bloom",
                        **build_bloom(canon_a2),
                    }
                ref_keys.append(
                    {
                        "column": "iso_a2",
                        "data_type": "string",
                        "finetype_labels": ["geography.location.country_code"],
                        "pattern": "^[A-Z]{2}$",
                        "normalisation": "upper_trim",
                        "name_hints": ["iso_a2", "iso2", "country_code"],
                        "filter_id": iso_a2_filter,
                    }
                )

            row_count = _read_parquet_row_count(con, info.read_url)
            primary_cols = {k["column"] for k in ref_keys}
            enrichment_columns = [
                {
                    "name": f["column_name"],
                    "data_type": f.get("type") or "string",
                }
                for f in info.fields
                if f["column_name"] not in primary_cols
            ]
            has_geometry = any(
                f["column_name"] in ("geom", "geometry") or f.get("type") == "geojson"
                for f in info.fields
            )
            datasets.append(
                {
                    "id": info.dataset_id,
                    "table_name": table_name,
                    "title": str(desc.get("title") or info.dataset_id),
                    "description": str(desc.get("description") or ""),
                    "homepage": str(
                        desc.get("homepage") or f"https://meridian.online/datasets/{info.dataset_id}"
                    ),
                    "url": info.url,
                    "sha256": info.sha256,
                    "download_bytes": info.download_bytes,
                    "row_count": row_count,
                    "licence_spdx": licence_spdx,
                    "licence_title": licence_title,
                    "attribution": attribution,
                    "keys": ref_keys,
                    "enrichment_columns": enrichment_columns,
                    "has_geometry": has_geometry,
                    "bundled": table_name in BUNDLED_TABLES,
                }
            )
    finally:
        con.close()

    datasets.sort(key=lambda d: d["id"])
    stamp = generated_at or latest_snapshot_time or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    index = {
        "version": INDEX_SCHEMA_VERSION,
        "generated_at": stamp,
        "catalog_url": canonical_catalog_url,
        "filters": dict(sorted(filters.items())),
        "datasets": datasets,
    }
    validate_index(index)
    return index


# --------------------------------------------------------------------- validation & encoding


def validate_index(index: Any) -> None:
    """Validate an in-memory ReferenceIndex v1 structure, raising ValidationError on fault."""
    if not isinstance(index, dict):
        raise ValidationError("reference index must be a JSON object")
    if index.get("version") != INDEX_SCHEMA_VERSION:
        raise ValidationError(
            f"unsupported reference index version {index.get('version')!r} "
            f"(expected {INDEX_SCHEMA_VERSION})"
        )
    if not isinstance(index.get("generated_at"), str) or not index["generated_at"].strip():
        raise ValidationError("reference index missing generated_at")
    if not isinstance(index.get("catalog_url"), str) or not index["catalog_url"].strip():
        raise ValidationError("reference index missing catalog_url")

    filters = index.get("filters")
    if not isinstance(filters, dict):
        raise ValidationError("reference index filters must be a JSON object")
    for fid, flt in filters.items():
        if not isinstance(flt, dict):
            raise ValidationError(f"filter {fid!r} must be a JSON object")
        kind = flt.get("kind")
        if kind == "prefix_bloom":
            rule = flt.get("prefix_rule")
            if rule not in VALID_PREFIX_RULES:
                raise ValidationError(f"filter {fid!r} has unknown prefix_rule {rule!r}")
        elif kind != "exact_bloom":
            raise ValidationError(f"filter {fid!r} has unknown kind {kind!r}")
        num_bits = flt.get("num_bits")
        num_hashes = flt.get("num_hashes")
        bits_b64 = flt.get("bits_b64")
        if not isinstance(num_bits, int) or isinstance(num_bits, bool) or num_bits <= 0:
            raise ValidationError(f"filter {fid!r} must have positive integer num_bits")
        if not isinstance(num_hashes, int) or isinstance(num_hashes, bool) or num_hashes <= 0:
            raise ValidationError(f"filter {fid!r} must have positive integer num_hashes")
        if not isinstance(bits_b64, str) or not bits_b64:
            raise ValidationError(f"filter {fid!r} missing bits_b64")
        try:
            raw = base64.b64decode(bits_b64.encode("ascii"), validate=True)
        except Exception as exc:
            raise ValidationError(f"filter {fid!r} has invalid base64: {exc}") from exc
        if len(raw) * 8 < num_bits:
            raise ValidationError(
                f"filter {fid!r} buffer too small: {len(raw)} bytes for {num_bits} bits"
            )

    datasets = index.get("datasets")
    if not isinstance(datasets, list):
        raise ValidationError("reference index datasets must be a JSON list")
    if not datasets:
        raise ValidationError("reference index must contain at least one dataset")

    ids: list[str] = []
    for ds in datasets:
        if not isinstance(ds, dict):
            raise ValidationError("each dataset entry must be a JSON object")
        ds_id = ds.get("id")
        if not isinstance(ds_id, str) or "/" not in ds_id:
            raise ValidationError(f"invalid dataset id {ds_id!r}")
        ids.append(ds_id)
        sha = ds.get("sha256")
        if not isinstance(sha, str) or not HEX64.match(sha):
            raise ValidationError(f"dataset {ds_id}: invalid sha256 {sha!r}")
        dl = ds.get("download_bytes")
        if not isinstance(dl, int) or isinstance(dl, bool) or dl <= 0:
            raise ValidationError(f"dataset {ds_id}: invalid download_bytes {dl!r}")
        keys = ds.get("keys")
        if not isinstance(keys, list) or not keys:
            raise ValidationError(f"dataset {ds_id}: must declare at least one key")
        for key in keys:
            if not isinstance(key, dict):
                raise ValidationError(f"dataset {ds_id}: key must be an object")
            fid = key.get("filter_id")
            if fid not in filters:
                raise ValidationError(
                    f"dataset {ds_id} key {key.get('column')!r} references unknown filter {fid!r}"
                )
            norm = key.get("normalisation")
            if norm not in VALID_NORMALISATIONS:
                raise ValidationError(
                    f"dataset {ds_id} key {key.get('column')!r} has unknown normalisation {norm!r}"
                )

    if ids != sorted(ids):
        raise ValidationError("datasets are not in deterministic ascending id order")
    if len(set(ids)) != len(ids):
        raise ValidationError("duplicate dataset id in reference index")


def encode_index_gz(index: dict[str, Any], *, max_bytes: int = MAX_INDEX_GZ_BYTES) -> bytes:
    """Serialise `index` to deterministic gzipped JSON and enforce the compressed size cap."""
    validate_index(index)
    payload = json.dumps(index, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    if len(payload) > MAX_DECOMPRESSED_INDEX_BYTES:
        raise ValidationError(
            f"decompressed reference index ({len(payload):,} bytes) exceeds limit "
            f"{MAX_DECOMPRESSED_INDEX_BYTES:,}"
        )
    compressed = gzip.compress(payload, compresslevel=9, mtime=0)
    if len(compressed) > max_bytes:
        raise ValidationError(
            f"compressed reference index ({len(compressed):,} bytes) exceeds budget "
            f"{max_bytes:,} bytes"
        )
    return compressed


def decode_index_gz(data: bytes) -> dict[str, Any]:
    """Decompress, parse, and validate gzipped ReferenceIndex v1 bytes."""
    try:
        raw = gzip.decompress(data)
    except OSError as exc:
        raise ValidationError(f"cannot decompress reference index: {exc}") from exc
    if len(raw) > MAX_DECOMPRESSED_INDEX_BYTES:
        raise ValidationError(
            f"decompressed reference index ({len(raw):,} bytes) exceeds limit "
            f"{MAX_DECOMPRESSED_INDEX_BYTES:,}"
        )
    try:
        doc = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise ValidationError(f"invalid reference index JSON: {exc}") from exc
    validate_index(doc)
    return doc


# --------------------------------------------------------------------- R2 / S3 SigV4 upload


def _hmac_sha256(key: bytes, msg: str) -> bytes:
    return hmac.new(key, msg.encode("utf-8"), hashlib.sha256).digest()


def sign_s3_headers(
    *,
    method: str,
    url: str,
    payload_sha256: str,
    access_key_id: str,
    secret_access_key: str,
    region: str = DEFAULT_REGION,
    service: str = "s3",
    extra_headers: dict[str, str] | None = None,
    now: datetime | None = None,
) -> dict[str, str]:
    """Build AWS Signature Version 4 headers for an S3-compatible request (such as Cloudflare R2)."""
    ts = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    amz_date = ts.strftime("%Y%m%dT%H%M%SZ")
    date_stamp = ts.strftime("%Y%m%d")

    parts = urllib.parse.urlsplit(url)
    host = parts.netloc
    canonical_uri = urllib.parse.quote(parts.path or "/", safe="/-_.~")
    if parts.query:
        query_items = urllib.parse.parse_qsl(parts.query, keep_blank_values=True)
        query_items.sort()
        canonical_querystring = "&".join(
            f"{urllib.parse.quote(k, safe='-_.~')}={urllib.parse.quote(v, safe='-_.~')}"
            for k, v in query_items
        )
    else:
        canonical_querystring = ""

    headers_lower: dict[str, str] = {
        "host": host,
        "x-amz-content-sha256": payload_sha256,
        "x-amz-date": amz_date,
    }
    for k, v in (extra_headers or {}).items():
        headers_lower[k.lower().strip()] = " ".join(v.strip().split())

    sorted_keys = sorted(headers_lower)
    canonical_headers = "".join(f"{k}:{headers_lower[k]}\n" for k in sorted_keys)
    signed_headers = ";".join(sorted_keys)

    canonical_request = "\n".join(
        [
            method.upper(),
            canonical_uri,
            canonical_querystring,
            canonical_headers,
            signed_headers,
            payload_sha256,
        ]
    )
    credential_scope = f"{date_stamp}/{region}/{service}/aws4_request"
    string_to_sign = "\n".join(
        [
            "AWS4-HMAC-SHA256",
            amz_date,
            credential_scope,
            hashlib.sha256(canonical_request.encode("utf-8")).hexdigest(),
        ]
    )

    k_date = _hmac_sha256(f"AWS4{secret_access_key}".encode("utf-8"), date_stamp)
    k_region = _hmac_sha256(k_date, region)
    k_service = _hmac_sha256(k_region, service)
    k_signing = _hmac_sha256(k_service, "aws4_request")
    signature = hmac.new(k_signing, string_to_sign.encode("utf-8"), hashlib.sha256).hexdigest()

    authorization = (
        f"AWS4-HMAC-SHA256 Credential={access_key_id}/{credential_scope}, "
        f"SignedHeaders={signed_headers}, Signature={signature}"
    )

    out: dict[str, str] = {
        "Authorization": authorization,
        "User-Agent": USER_AGENT,
        "x-amz-content-sha256": payload_sha256,
        "x-amz-date": amz_date,
    }
    for k, v in (extra_headers or {}).items():
        out[k] = v
    return out


def _s3_object_url(endpoint_url: str, bucket: str, key: str) -> str:
    base = endpoint_url.rstrip("/")
    clean_key = key.lstrip("/")
    return f"{base}/{bucket}/{clean_key}"


def _cache_control_ok(value: str | None) -> bool:
    if not value:
        return False
    m = MAX_AGE_RE.search(value)
    return m is not None and int(m.group(1)) <= MAX_AGE_LIMIT


def head_r2_object(
    *,
    endpoint_url: str,
    bucket: str,
    key: str,
    access_key_id: str,
    secret_access_key: str,
    region: str = DEFAULT_REGION,
    timeout: float = 30.0,
) -> tuple[str | None, str | None, str | None] | None:
    """HEAD `key` on the S3-compatible store.

    Returns `(etag, x_amz_meta_sha256, cache_control)`, or `None` on 404.
    """
    url = _s3_object_url(endpoint_url, bucket, key)
    empty_sha = hashlib.sha256(b"").hexdigest()
    headers = sign_s3_headers(
        method="HEAD",
        url=url,
        payload_sha256=empty_sha,
        access_key_id=access_key_id,
        secret_access_key=secret_access_key,
        region=region,
    )
    req = urllib.request.Request(url, method="HEAD", headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return (
                resp.headers.get("ETag"),
                resp.headers.get("x-amz-meta-sha256"),
                resp.headers.get("Cache-Control"),
            )
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return None
        raise IndexError_(f"HEAD {bucket}/{key} failed with HTTP {exc.code}") from exc
    except (urllib.error.URLError, http.client.HTTPException, OSError) as exc:
        raise IndexError_(f"HEAD {bucket}/{key} failed: {exc}") from exc


def put_r2_object(
    *,
    endpoint_url: str,
    bucket: str,
    key: str,
    body: bytes,
    access_key_id: str,
    secret_access_key: str,
    region: str = DEFAULT_REGION,
    content_type: str = CONTENT_TYPE,
    cache_control: str = CACHE_CONTROL,
    timeout: float = 120.0,
) -> tuple[str, str]:
    """PUT `body` to `key` on the S3-compatible store. Returns `(sha256_hex, etag)`."""
    url = _s3_object_url(endpoint_url, bucket, key)
    sha256_hex = hashlib.sha256(body).hexdigest()
    extra = {
        "Content-Type": content_type,
        "Cache-Control": cache_control,
        "x-amz-meta-sha256": sha256_hex,
    }
    headers = sign_s3_headers(
        method="PUT",
        url=url,
        payload_sha256=sha256_hex,
        access_key_id=access_key_id,
        secret_access_key=secret_access_key,
        region=region,
        extra_headers=extra,
    )
    headers["Content-Length"] = str(len(body))
    req = urllib.request.Request(url, data=body, method="PUT", headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            etag = resp.headers.get("ETag") or ""
            return sha256_hex, etag
    except urllib.error.HTTPError as exc:
        raise IndexError_(f"PUT {bucket}/{key} failed with HTTP {exc.code}") from exc
    except (urllib.error.URLError, http.client.HTTPException, OSError) as exc:
        raise IndexError_(f"PUT {bucket}/{key} failed: {exc}") from exc


def _resolve_r2_credentials(
    *,
    endpoint_url: str | None,
    key_id_env: str = "R2_ACCESS_KEY_ID",
    secret_env: str = "R2_SECRET_ACCESS_KEY",
    account_id_env: str = "R2_ACCOUNT_ID",
) -> tuple[str, str, str]:
    """Return `(endpoint_url, access_key_id, secret_access_key)` from env and optional override."""
    missing = [name for name in (key_id_env, secret_env) if not os.environ.get(name, "").strip()]
    if not endpoint_url and not os.environ.get(account_id_env, "").strip():
        missing.append(account_id_env)
    if missing:
        raise IndexError_(
            f"missing required R2 credential environment variable(s): {', '.join(missing)}"
        )
    key_id = os.environ[key_id_env].strip()
    secret = os.environ[secret_env].strip()
    resolved_endpoint = (
        endpoint_url.strip()
        if endpoint_url
        else f"https://{os.environ[account_id_env].strip()}.r2.cloudflarestorage.com"
    )
    return resolved_endpoint, key_id, secret


def publish_index(
    *,
    catalog: str,
    bucket: str,
    key: str,
    bypass_edge: bool,
    endpoint_url: str | None = None,
    region: str = DEFAULT_REGION,
    out: Path | None = None,
    dry_run: bool = False,
    force: bool = False,
    generated_at: str | None = None,
    key_id_env: str = "R2_ACCESS_KEY_ID",
    secret_env: str = "R2_SECRET_ACCESS_KEY",
    account_id_env: str = "R2_ACCOUNT_ID",
    verbose: bool = True,
) -> dict[str, Any]:
    """Build, validate, and upload `catalog/reference-index.json.gz`."""
    if not dry_run:
        # Fail fast before spending time indexing keys if credentials are missing.
        resolved_endpoint, key_id, secret = _resolve_r2_credentials(
            endpoint_url=endpoint_url,
            key_id_env=key_id_env,
            secret_env=secret_env,
            account_id_env=account_id_env,
        )
    else:
        resolved_endpoint = key_id = secret = ""

    index = build_index(
        catalog,
        bypass_edge=bypass_edge,
        generated_at=generated_at,
        verbose=verbose,
    )
    gz_bytes = encode_index_gz(index)
    sha256_hex = hashlib.sha256(gz_bytes).hexdigest()

    if out is not None:
        try:
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(gz_bytes)
        except OSError as exc:
            raise IndexError_(f"cannot write {out}: {exc}") from exc

    if dry_run:
        print(
            f"reference-index: dry-run: {len(index['datasets'])} datasets, "
            f"{len(index['filters'])} filters, {len(gz_bytes):,} gzip bytes, sha256:{sha256_hex}"
        )
        return {
            "status": "dry_run",
            "datasets": len(index["datasets"]),
            "filters": len(index["filters"]),
            "bytes": len(gz_bytes),
            "sha256": sha256_hex,
        }

    if not force:
        existing = head_r2_object(
            endpoint_url=resolved_endpoint,
            bucket=bucket,
            key=key,
            access_key_id=key_id,
            secret_access_key=secret,
            region=region,
        )
        if existing is not None:
            existing_etag, existing_sha, existing_cc = existing
            if existing_sha == sha256_hex and _cache_control_ok(existing_cc):
                print(
                    f"reference-index: unchanged at {bucket}/{key}: {len(index['datasets'])} datasets, "
                    f"{len(index['filters'])} filters, {len(gz_bytes):,} gzip bytes, "
                    f"sha256:{sha256_hex} (etag {existing_etag or '(none)'})"
                )
                return {
                    "status": "unchanged",
                    "datasets": len(index["datasets"]),
                    "filters": len(index["filters"]),
                    "bytes": len(gz_bytes),
                    "sha256": sha256_hex,
                    "etag": existing_etag or "",
                }

    uploaded_sha, etag = put_r2_object(
        endpoint_url=resolved_endpoint,
        bucket=bucket,
        key=key,
        body=gz_bytes,
        access_key_id=key_id,
        secret_access_key=secret,
        region=region,
    )
    print(
        f"reference-index: uploaded {bucket}/{key}: {len(index['datasets'])} datasets, "
        f"{len(index['filters'])} filters, {len(gz_bytes):,} gzip bytes, "
        f"sha256:{uploaded_sha} (etag {etag or '(none)'}, cache-control: {CACHE_CONTROL})"
    )
    return {
        "status": "uploaded",
        "datasets": len(index["datasets"]),
        "filters": len(index["filters"]),
        "bytes": len(gz_bytes),
        "sha256": uploaded_sha,
        "etag": etag,
    }


# --------------------------------------------------------------------- verification


def fetch_url_bytes(url: str, *, bypass_edge: bool = False, timeout: float = 60.0) -> bytes:
    target = url
    if bypass_edge:
        sep = "&" if "?" in url else "?"
        target = f"{url}{sep}v={secrets.token_hex(8)}"
    req = urllib.request.Request(target, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read()
    except (urllib.error.URLError, http.client.HTTPException, OSError) as exc:
        raise IndexError_(f"GET {url} failed: {exc}") from exc


def verify_index_against_catalogue(
    served_index: dict[str, Any],
    catalog: str,
    *,
    bypass_edge: bool = False,
) -> list[str]:
    """Compare a served/local ReferenceIndex against what `catalog` currently holds.

    Returns a list of disagreement descriptions (empty means the index matches).
    """
    validate_index(served_index)
    expected = build_index(
        catalog,
        bypass_edge=bypass_edge,
        generated_at=served_index["generated_at"],
        verbose=False,
    )

    problems: list[str] = []
    if served_index.get("catalog_url") != expected["catalog_url"]:
        problems.append(
            f"catalog_url differs: index declares {served_index.get('catalog_url')!r}, "
            f"expected {expected['catalog_url']!r}"
        )

    got_by_id = {d["id"]: d for d in served_index["datasets"]}
    want_by_id = {d["id"]: d for d in expected["datasets"]}

    missing = sorted(set(want_by_id) - set(got_by_id))
    extra = sorted(set(got_by_id) - set(want_by_id))
    if missing:
        problems.append(f"missing dataset(s): {', '.join(missing)}")
    if extra:
        problems.append(f"unexpected dataset(s): {', '.join(extra)}")

    for ds_id in sorted(set(want_by_id) & set(got_by_id)):
        got, want = got_by_id[ds_id], want_by_id[ds_id]
        for field_name in (
            "table_name",
            "title",
            "description",
            "homepage",
            "url",
            "sha256",
            "download_bytes",
            "row_count",
            "licence_spdx",
            "licence_title",
            "attribution",
            "has_geometry",
            "bundled",
            "keys",
            "enrichment_columns",
        ):
            if got.get(field_name) != want.get(field_name):
                problems.append(f"{ds_id}.{field_name} differs from the catalogue")

    for fid in sorted(set(expected["filters"]) | set(served_index["filters"])):
        if fid not in served_index["filters"]:
            problems.append(f"missing filter {fid}")
        elif fid not in expected["filters"]:
            problems.append(f"unexpected filter {fid}")
        elif served_index["filters"][fid] != expected["filters"][fid]:
            problems.append(f"filter {fid} differs from the catalogue")

    return problems


# --------------------------------------------------------------------- protocol publish wrapper


@dataclass(frozen=True)
class ProtocolPublishConfig:
    protocol_dir: Path
    public_base: str
    catalog_url: str
    index_key: str
    bucket: str
    key_id_env: str
    secret_env: str
    account_id_env: str
    dataset_addresses: tuple[str, ...]


def read_protocol_publish_config(protocol_dir: Path) -> ProtocolPublishConfig:
    """Read the `ducklake_write@1` step's lake & credential configuration from `arcform.yaml`."""
    manifest_path = protocol_dir / "arcform.yaml"
    if not manifest_path.is_file():
        raise IndexError_(f"no arcform.yaml in {protocol_dir}")
    try:
        doc = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise IndexError_(f"cannot read {manifest_path}: {exc}") from exc
    if not isinstance(doc, dict):
        raise IndexError_(f"{manifest_path}: manifest is not a YAML mapping")

    try:
        walked = every_step(doc)
    except ValueError as exc:
        raise IndexError_(f"{manifest_path}: {exc}") from exc

    publish_steps = [
        step
        for step, _block in walked
        if step.get("op") == "ducklake_write@1"
    ]
    if len(publish_steps) != 1:
        raise IndexError_(
            f"{manifest_path}: expected 1 ducklake_write@1 step, found {len(publish_steps)}"
        )

    cfg = publish_steps[0].get("with") or {}
    public_base = str(cfg.get("public_base") or "").strip()
    catalog_key = str(cfg.get("catalog") or "").strip()
    cred = cfg.get("credential") or {}
    bucket = str(cred.get("bucket") or "").strip()
    env_cfg = cred.get("env") or {}
    key_id_env = str(env_cfg.get("key_id") or "R2_ACCESS_KEY_ID").strip()
    secret_env = str(env_cfg.get("secret") or "R2_SECRET_ACCESS_KEY").strip()
    account_id_env = str(env_cfg.get("account_id") or "R2_ACCOUNT_ID").strip()

    if not public_base or not catalog_key or not bucket:
        raise IndexError_(
            f"{manifest_path}: ducklake_write@1 must declare public_base, catalog, and credential.bucket"
        )

    base = public_base if public_base.endswith("/") else f"{public_base}/"
    catalog_url = urllib.parse.urljoin(base, catalog_key.lstrip("/"))
    catalog_parent = str(Path(catalog_key).parent)
    index_key = (
        f"{catalog_parent.strip('/')}/reference-index.json.gz"
        if catalog_parent not in ("", ".")
        else "reference-index.json.gz"
    )

    addresses: list[str] = []
    for table in cfg.get("tables") or []:
        if isinstance(table, dict) and isinstance(table.get("table"), str):
            addresses.append(table["table"].replace(".", "/", 1))

    return ProtocolPublishConfig(
        protocol_dir=protocol_dir,
        public_base=base,
        catalog_url=catalog_url,
        index_key=index_key,
        bucket=bucket,
        key_id_env=key_id_env,
        secret_env=secret_env,
        account_id_env=account_id_env,
        dataset_addresses=tuple(addresses),
    )


# --------------------------------------------------------------------- CLI commands


def command_build(args: argparse.Namespace) -> int:
    index = build_index(
        args.catalog,
        bypass_edge=args.bypass_edge,
        generated_at=args.generated_at,
        verbose=not args.quiet,
    )
    gz_bytes = encode_index_gz(index)
    out = Path(args.out)
    try:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(gz_bytes)
    except OSError as exc:
        raise IndexError_(f"cannot write {out}: {exc}") from exc
    sha = hashlib.sha256(gz_bytes).hexdigest()
    print(
        f"wrote {out}: {len(index['datasets'])} datasets, {len(index['filters'])} filters, "
        f"{len(gz_bytes):,} gzip bytes, sha256:{sha}",
        file=sys.stderr,
    )
    return EXIT_OK


def command_publish(args: argparse.Namespace) -> int:
    publish_index(
        catalog=args.catalog,
        bucket=args.bucket,
        key=args.key,
        bypass_edge=not args.no_bypass_edge,
        endpoint_url=args.endpoint_url,
        region=args.region,
        out=args.out,
        dry_run=args.dry_run,
        force=args.force,
        generated_at=args.generated_at,
        verbose=not args.quiet,
    )
    return EXIT_OK


def command_verify(args: argparse.Namespace) -> int:
    if args.file is not None:
        try:
            raw_bytes = Path(args.file).read_bytes()
        except OSError as exc:
            raise IndexError_(f"cannot read {args.file}: {exc}") from exc
        source = str(args.file)
    else:
        raw_bytes = fetch_url_bytes(args.url, bypass_edge=args.bypass_edge)
        source = args.url

    if len(raw_bytes) > MAX_INDEX_GZ_BYTES:
        raise ValidationError(
            f"{source}: {len(raw_bytes):,} gzip bytes exceeds budget {MAX_INDEX_GZ_BYTES:,}"
        )
    served = decode_index_gz(raw_bytes)
    problems = verify_index_against_catalogue(
        served, args.catalog, bypass_edge=args.bypass_edge
    )
    if problems:
        print(f"verify: FAILED: {len(problems)} disagreement(s) in {source}:", file=sys.stderr)
        for p in problems:
            print(f"  - {p}", file=sys.stderr)
        return EXIT_FAILED
    print(
        f"verify: ok: {source} matches {args.catalog} "
        f"({len(served['datasets'])} datasets, {len(served['filters'])} filters, "
        f"{len(raw_bytes):,} gzip bytes)"
    )
    return EXIT_OK


def command_publish_protocol(args: argparse.Namespace) -> int:
    cfg = read_protocol_publish_config(args.protocol_dir)
    catalog_override = args.catalog or cfg.catalog_url
    key_override = args.key or cfg.index_key
    bucket_override = args.bucket or cfg.bucket
    arc_bin = os.path.abspath(args.arc_bin) if os.path.dirname(args.arc_bin) else args.arc_bin

    # Check credentials before invoking `arc run --publish`, so a missing credential fails
    # cleanly up front.
    _resolve_r2_credentials(
        endpoint_url=args.endpoint_url,
        key_id_env=cfg.key_id_env,
        secret_env=cfg.secret_env,
        account_id_env=cfg.account_id_env,
    )

    if args.check_edge:
        try:
            probe_proc = subprocess.run(
                [arc_bin, "lake", "edge-check", "--help"],
                capture_output=True,
                text=True,
                check=False,
            )
        except OSError as exc:
            raise IndexError_(f"cannot run {arc_bin!r}: {exc}") from exc
        if probe_proc.returncode != 0:
            detail = (probe_proc.stderr or probe_proc.stdout or "").strip()
            msg = (
                f"{arc_bin!r} does not support `arc lake edge-check` "
                "(requires arc from arcform c71f20b or later)"
            )
            if detail:
                msg = f"{msg}: {detail}"
            raise IndexError_(msg)

    arc_args = list(getattr(args, "arc_args", None) or [])
    cmd = [arc_bin, "run", "--publish", *arc_args]
    print(f"publish-protocol: running {' '.join(cmd)} in {cfg.protocol_dir}", flush=True)
    try:
        proc = subprocess.run(cmd, cwd=str(cfg.protocol_dir), check=False)
    except OSError as exc:
        raise IndexError_(f"cannot run {arc_bin!r}: {exc}") from exc
    if proc.returncode != 0:
        print(
            f"publish-protocol: arc run --publish failed (exit {proc.returncode}); "
            "skipping reference-index upload",
            file=sys.stderr,
        )
        return EXIT_FAILED

    publish_index(
        catalog=catalog_override,
        bucket=bucket_override,
        key=key_override,
        bypass_edge=not args.no_bypass_edge,
        endpoint_url=args.endpoint_url,
        region=args.region,
        out=args.out,
        force=args.force,
        key_id_env=cfg.key_id_env,
        secret_env=cfg.secret_env,
        account_id_env=cfg.account_id_env,
        verbose=not args.quiet,
    )

    if args.check_edge:
        edge_catalog = (
            catalog_override
            if catalog_override.startswith(
                ("http://", "https://", "ducklake:http://", "ducklake:https://")
            )
            else cfg.catalog_url
        )
        edge_cmd = [
            arc_bin,
            "lake",
            "edge-check",
            "--lake",
            cfg.public_base,
            "--catalog",
            edge_catalog,
            "--reference-index",
            *cfg.dataset_addresses,
        ]
        print(f"publish-protocol: running {' '.join(edge_cmd)}", flush=True)
        try:
            edge_proc = subprocess.run(edge_cmd, check=False)
        except OSError as exc:
            raise IndexError_(f"cannot run {arc_bin!r}: {exc}") from exc
        if edge_proc.returncode != 0:
            return edge_proc.returncode

    return EXIT_OK


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_build = sub.add_parser("build", help="build and validate a local reference-index.json.gz")
    p_build.add_argument("--catalog", default=PUBLIC_CATALOG, help="DuckLake catalogue URL or path")
    p_build.add_argument("--out", required=True, type=Path, help="output .json.gz path")
    p_build.add_argument(
        "--bypass-edge",
        action="store_true",
        help="append cache-busting query strings so reads reach origin",
    )
    p_build.add_argument("--generated-at", default=None, help="override generated_at ISO timestamp")
    p_build.add_argument("--quiet", action="store_true", help="suppress per-table progress lines")
    p_build.set_defaults(handler=command_build)

    p_pub = sub.add_parser("publish", help="build, validate, and upload reference-index.json.gz to R2")
    p_pub.add_argument("--catalog", default=PUBLIC_CATALOG, help="DuckLake catalogue URL or path")
    p_pub.add_argument("--bucket", default=DEFAULT_BUCKET, help="R2 bucket name")
    p_pub.add_argument("--key", default=INDEX_KEY, help="object key in the bucket")
    p_pub.add_argument("--region", default=DEFAULT_REGION, help="S3 signing region (default: auto)")
    p_pub.add_argument(
        "--endpoint-url",
        default=None,
        help="override S3 endpoint URL (default: https://<R2_ACCOUNT_ID>.r2.cloudflarestorage.com)",
    )
    p_pub.add_argument(
        "--no-bypass-edge",
        action="store_true",
        help="read catalogue and Parquet files through the edge cache instead of origin",
    )
    p_pub.add_argument("--out", default=None, type=Path, help="also write the built .json.gz locally")
    p_pub.add_argument("--dry-run", action="store_true", help="build and validate without uploading")
    p_pub.add_argument("--force", action="store_true", help="upload even if remote sha256 matches")
    p_pub.add_argument("--generated-at", default=None, help="override generated_at ISO timestamp")
    p_pub.add_argument("--quiet", action="store_true", help="suppress per-table progress lines")
    p_pub.set_defaults(handler=command_publish)

    p_ver = sub.add_parser("verify", help="verify a served or local reference-index.json.gz against the catalogue")
    p_ver.add_argument("--catalog", default=PUBLIC_CATALOG, help="DuckLake catalogue URL or path")
    p_ver.add_argument(
        "--url",
        default=urllib.parse.urljoin(DEFAULT_PUBLIC_BASE, INDEX_KEY),
        help="served reference-index.json.gz URL",
    )
    p_ver.add_argument("--file", default=None, type=Path, help="verify a local .json.gz instead of --url")
    p_ver.add_argument(
        "--bypass-edge",
        action="store_true",
        help="read index, catalogue, and Parquet files from origin",
    )
    p_ver.set_defaults(handler=command_verify)

    p_proto = sub.add_parser(
        "publish-protocol",
        help="run `arc run --publish` in a Protocol folder and then publish reference-index.json.gz",
    )
    p_proto.add_argument("protocol_dir", type=Path, help="Protocol directory containing arcform.yaml")
    p_proto.add_argument("--arc-bin", default="arc", help="path to arc binary (default: arc)")
    p_proto.add_argument("--catalog", default=None, help="override DuckLake catalogue URL or path")
    p_proto.add_argument("--bucket", default=None, help="override R2 bucket name")
    p_proto.add_argument("--key", default=None, help="override object key in the bucket")
    p_proto.add_argument("--region", default=DEFAULT_REGION, help="S3 signing region (default: auto)")
    p_proto.add_argument("--endpoint-url", default=None, help="override S3 endpoint URL")
    p_proto.add_argument(
        "--no-bypass-edge",
        action="store_true",
        help="read catalogue and Parquet files through the edge cache instead of origin",
    )
    p_proto.add_argument("--out", default=None, type=Path, help="also write the built .json.gz locally")
    p_proto.add_argument("--force", action="store_true", help="upload index even if remote sha256 matches")
    p_proto.add_argument(
        "--check-edge",
        action="store_true",
        help="run `arc lake edge-check --reference-index` on the published addresses after upload",
    )
    p_proto.add_argument("--quiet", action="store_true", help="suppress per-table progress lines")
    p_proto.set_defaults(handler=command_publish_protocol)

    return parser


def main(argv: Iterable[str] | None = None) -> int:
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    extra_args: list[str] = []
    if "--" in raw_argv:
        split_at = raw_argv.index("--")
        extra_args = raw_argv[split_at + 1 :]
        raw_argv = raw_argv[:split_at]
    parser = build_parser()
    args = parser.parse_args(raw_argv)
    if extra_args and args.command != "publish-protocol":
        parser.error(f"unexpected arguments after `--` for {args.command}")
    args.arc_args = extra_args
    try:
        return int(args.handler(args))
    except ValidationError as exc:
        print(f"reference-index: validation failed: {exc}", file=sys.stderr)
        return EXIT_FAILED
    except IndexError_ as exc:
        print(f"reference-index: could not complete: {exc}", file=sys.stderr)
        return EXIT_ERROR


if __name__ == "__main__":
    sys.exit(main())
