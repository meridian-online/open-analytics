"""Fetch geoBoundaries' simplified per-country boundaries at ADM2 and ADM3.

Run by the Protocol's `fetch_boundaries` step (op: uv@1), which pins this file's SHA-256.
It reads the release's file manifest (files.json, fetched and pinned by the step before)
and licences.json, and writes two files of JSON, one record per line, sorted:

  boundaries.json  one record per country file at each level: the file's metaData.json
                    as geoBoundaries writes it, plus `level` (ADM2 or ADM3) and
                    `licence`, the identifier licences.json gives its boundaryLicense
                    (null where the boundary is not published)
  shapes.json      one record per shape of each published country file: `level`,
                    `boundaryID` and the feature's properties as given (shapeID,
                    shapeName, shapeISO, shapeGroup, shapeType), with its geometry
                    as GeoJSON text in `geometry`

Fetching only, no judgement beyond the licence: a boundary whose licence licences.json
maps to null has its metadata written and its shapes left unfetched. Keys, codes and
checks are models/load.sql's, which reads both files.

Every file is checked against the SHA-256 the manifest gives it, and a mismatch fails
the run. A file already in the cache folder with the right digest is not fetched again.
A boundaryLicense licences.json does not list fails the run, so a new licence is read
before a boundary under it publishes.

Usage: fetch_boundaries.py <files.json> <licences.json> <cache dir> <boundaries.json> <shapes.json>
"""
import hashlib
import json
import os
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

LEVELS = ("ADM2", "ADM3")
# Requests in flight at once: a few, to be gentle with geoBoundaries' server.
WORKERS = 6
USER_AGENT = "Meridian Protocol (open-analytics; research@meridian.online)"


def fetch(entry, cache):
    """The bytes of one manifest entry, from the cache or the network, checked."""
    path = os.path.join(cache, entry["sha256"])
    if os.path.exists(path):
        with open(path, "rb") as f:
            body = f.read()
        if hashlib.sha256(body).hexdigest() == entry["sha256"]:
            return body
    body = b""
    for attempt in range(4):
        try:
            req = urllib.request.Request(entry["url"], headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=120) as r:
                body = r.read()
            break
        except OSError:
            if attempt == 3:
                raise
            time.sleep(2 ** attempt)
    digest = hashlib.sha256(body).hexdigest()
    if digest != entry["sha256"]:
        sys.exit(f"geoBoundaries file {entry['path']} has SHA-256 {digest}, not the {entry['sha256']} the release manifest gives")
    with open(path + ".part", "wb") as f:
        f.write(body)
    os.replace(path + ".part", path)
    return body


def line(record):
    return json.dumps(record, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def main(manifest_path, licences_path, cache, boundaries_out, shapes_out):
    with open(manifest_path, encoding="utf-8") as f:
        manifest = {e["path"]: e for e in json.load(f)}
    with open(licences_path, encoding="utf-8") as f:
        licences = json.load(f)["licences"]
    os.makedirs(cache, exist_ok=True)

    files = []
    for path in sorted(manifest):
        parts = path.split("/")
        if (len(parts) == 4 and parts[0] == "gbOpen" and parts[2] in LEVELS
                and parts[3] == f"geoBoundaries-{parts[1]}-{parts[2]}-metaData.json"):
            files.append((parts[1], parts[2], path))

    def boundary(item):
        iso, level, path = item
        meta = json.loads(fetch(manifest[path], cache))
        name = meta.get("boundaryLicense")
        if name not in licences:
            sys.exit(f"geoBoundaries licence not in licences.json: {name!r} ({iso} {level}); read it and add it")
        licence = licences[name]["licence"]
        rows = []
        if licence is not None:
            geo_path = f"gbOpen/{iso}/{level}/geoBoundaries-{iso}-{level}_simplified.geojson"
            if geo_path not in manifest:
                sys.exit(f"geoBoundaries release has no {geo_path}")
            collection = json.loads(fetch(manifest[geo_path], cache))
            for feature in collection["features"]:
                rows.append(line({
                    **feature["properties"],
                    "level": level,
                    "boundaryID": meta["boundaryID"],
                    "geometry": None if feature.get("geometry") is None
                    else json.dumps(feature["geometry"], separators=(",", ":")),
                }))
        return line({**meta, "level": level, "licence": licence}), rows

    boundaries, shapes = [], []
    pool = ThreadPoolExecutor(WORKERS)
    try:
        for meta_line, rows in pool.map(boundary, files):
            boundaries.append(meta_line)
            shapes.extend(rows)
    except BaseException:
        # Fail fast: drop the files still queued rather than fetch them all first.
        pool.shutdown(wait=True, cancel_futures=True)
        raise
    pool.shutdown(wait=True)

    for out, rows in ((boundaries_out, boundaries), (shapes_out, shapes)):
        os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
        with open(out + ".part", "w", encoding="utf-8") as f:
            for row in sorted(rows):
                f.write(row + "\n")
        os.replace(out + ".part", out)


if __name__ == "__main__":
    if len(sys.argv) != 6:
        sys.exit(__doc__)
    main(*sys.argv[1:])
