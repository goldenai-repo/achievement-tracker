"""Build catalog artifacts for every non-admin1 achievement category.

Sources (all downloaded into ``--raw-dir``; nothing is fetched at API runtime):

* ``bird``              eBird/Clements taxonomy (species only), English + Simplified Chinese
* ``michelin``          ngshiheng/michelin-my-maps CSV, filtered to 1/2/3-star restaurants
* ``unesco``            Wikidata items carrying a World Heritage Site ID (P757)
* ``unesco_tentative``  Wikidata items carrying a Tentative List ID (P4171)
* ``museum``            Wikidata museums with coordinates and >= N sitelinks
* ``admin2``            GeoNames admin2Codes + coordinates from allCountries
* ``city``              GeoNames cities15000

Every place-like record is linked to the geoBoundaries country catalog
(``country:ISO3``) as ``parent_id`` and, where its point falls inside an ADM1
polygon, gets ``metadata.admin1_id``. That reverse geocoding uses the
normalized geoBoundaries output, so run ``download_geoboundaries_catalog``
first.

Example (from ``backend/``):

    python -m scripts.build_category_catalogs --download
    python -m scripts.import_catalog_artifact \
        --artifact ../data/normalized/categories/catalog_all.jsonl

The combined ``catalog_all.jsonl`` contains the geoBoundaries country/admin1
records followed by every category, so the importer's parent validation passes.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import re
import sys
import time
import zipfile
from collections import defaultdict
from pathlib import Path
from typing import Any, Callable, Iterable, Iterator, Optional
from urllib.parse import urlencode
from urllib.request import Request, urlopen

USER_AGENT = "AchievementTrackerDataPipeline/1.0 (https://github.com/goldenai-repo/achievement-tracker)"
WIKIDATA_SPARQL = "https://query.wikidata.org/sparql"
EBIRD_TAXONOMY = "https://api.ebird.org/v2/ref/taxonomy/ebird?fmt=csv&cat=species"
MICHELIN_CSV = (
    "https://raw.githubusercontent.com/ngshiheng/michelin-my-maps/main/data/michelin_my_maps.csv"
)
GEONAMES = "https://download.geonames.org/export/dump/"

csv.field_size_limit(sys.maxsize)


# --------------------------------------------------------------------------- helpers


def _fetch(url: str, timeout: int = 300, accept: Optional[str] = None) -> bytes:
    headers = {"User-Agent": USER_AGENT}
    if accept:
        headers["Accept"] = accept
    with urlopen(Request(url, headers=headers), timeout=timeout) as response:  # noqa: S310
        return response.read()


def _download(url: str, path: Path, force: bool = False) -> None:
    if path.is_file() and path.stat().st_size > 0 and not force:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    print(f"downloading {url}", file=sys.stderr)
    path.write_bytes(_fetch(url))


def _sparql_csv(query: str, path: Path, force: bool = False) -> None:
    if path.is_file() and path.stat().st_size > 0 and not force:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    print(f"querying Wikidata -> {path.name}", file=sys.stderr)
    for attempt in range(4):
        try:
            data = _fetch(f"{WIKIDATA_SPARQL}?{urlencode({'query': query})}", accept="text/csv")
            path.write_bytes(data)
            return
        except Exception as error:  # noqa: BLE001 - retry transient query-service failures
            print(f"  attempt {attempt + 1} failed: {error}", file=sys.stderr)
            time.sleep(10 * (attempt + 1))
    raise RuntimeError(f"Wikidata query for {path.name} failed")


def _slug(value: str, limit: int = 48) -> str:
    value = value.casefold().encode("ascii", "ignore").decode("ascii")
    value = re.sub(r"[^a-z0-9]+", "-", value).strip("-")
    return value[:limit].strip("-") or "item"


def _ascii(value: str) -> str:
    import unicodedata

    return unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode("ascii")


def _qid(uri: str) -> str:
    return uri.rsplit("/", 1)[-1]


def _point(wkt: str) -> Optional[tuple[float, float]]:
    """Parse a Wikidata ``Point(lon lat)`` literal into (lat, lon)."""
    match = re.match(r"Point\(([-\d.eE]+) ([-\d.eE]+)\)", wkt or "")
    if not match:
        return None
    lon, lat = float(match.group(1)), float(match.group(2))
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        return None
    return lat, lon


def _search_text(*values: Any) -> str:
    seen: list[str] = []
    for value in values:
        if not value:
            continue
        for text in (str(value).casefold(), _ascii(str(value)).casefold()):
            if text and text not in seen:
                seen.append(text)
    return " | ".join(seen)


def _record(
    *,
    entity_id: str,
    kind: str,
    code: str,
    name: str,
    parent_id: Optional[str],
    source: str,
    source_id: str,
    source_version: str,
    point: Optional[tuple[float, float]],
    metadata: dict[str, Any],
    rank_score: float = 0.0,
    extra_search: Iterable[Any] = (),
) -> dict[str, Any]:
    metadata = {key: value for key, value in metadata.items() if value not in (None, "", [])}
    return {
        "id": entity_id,
        "kind": kind,
        "code": code[:64],
        "name": name[:300],
        "name_ascii": _ascii(name)[:300] or None,
        "parent_id": parent_id,
        "source": source,
        "source_id": source_id[:128],
        "source_version": source_version,
        "latitude": round(point[0], 6) if point else None,
        "longitude": round(point[1], 6) if point else None,
        "metadata": metadata,
        "rank_score": float(rank_score or 0),
        "search_text": _search_text(name, metadata.get("name_zh"), *extra_search),
        "active": True,
    }


# --------------------------------------------------------------------------- geocoder


class Geocoder:
    """Point-in-polygon lookup against the normalized geoBoundaries catalog."""

    def __init__(self, geo_dir: Path, adm0_dir: Path) -> None:
        from shapely.geometry import Point, shape
        from shapely.strtree import STRtree

        self._Point = Point
        self.countries: dict[str, dict[str, Any]] = {}
        self.admin1_names: dict[str, str] = {}
        with (geo_dir / "catalog_entities.jsonl").open(encoding="utf-8") as stream:
            for line in stream:
                row = json.loads(line)
                if row["kind"] == "country":
                    self.countries[row["code"]] = row
                elif row["kind"] == "admin1":
                    self.admin1_names[row["id"]] = row["name"]

        geoms, owners = [], []
        for path in sorted(adm0_dir.glob("*.geojson")):
            iso3 = path.name.split("_")[0].split(".")[0].upper()
            if iso3 not in self.countries:
                continue
            document = json.loads(path.read_text(encoding="utf-8"))
            for feature in document.get("features", []):
                if feature.get("geometry"):
                    geoms.append(shape(feature["geometry"]).buffer(0))
                    owners.append(iso3)
        self._adm0 = STRtree(geoms)
        self._adm0_geoms = geoms
        self._adm0_owner = owners

        a_geoms, a_owners = [], []
        for path in sorted((geo_dir / "boundaries").glob("*-admin1.geojson")):
            document = json.loads(path.read_text(encoding="utf-8"))
            for feature in document.get("features", []):
                catalog_id = (feature.get("properties") or {}).get("catalog_id")
                if catalog_id and feature.get("geometry"):
                    a_geoms.append(shape(feature["geometry"]).buffer(0))
                    a_owners.append(catalog_id)
        self._adm1 = STRtree(a_geoms)
        self._adm1_geoms = a_geoms
        self._adm1_owner = a_owners

    def _lookup(
        self, tree, geoms, owners, lat: float, lon: float, tolerance: float
    ) -> Optional[str]:
        point = self._Point(lon, lat)
        for index in tree.query(point, predicate="intersects"):
            return owners[int(index)]
        # Simplified coastlines can miss harbour-side or island points.
        index = tree.nearest(point)
        if index is not None and geoms[int(index)].distance(point) <= tolerance:
            return owners[int(index)]
        return None

    def country(self, lat: float, lon: float) -> Optional[str]:
        return self._lookup(self._adm0, self._adm0_geoms, self._adm0_owner, lat, lon, 0.25)

    def admin1(self, lat: float, lon: float, iso3: Optional[str] = None) -> Optional[str]:
        found = self._lookup(self._adm1, self._adm1_geoms, self._adm1_owner, lat, lon, 0.15)
        if found and iso3 and not found.startswith(f"admin1:{iso3}-"):
            return None
        return found

    def locate(
        self, point: Optional[tuple[float, float]], iso3_hint: Optional[str] = None
    ) -> dict[str, Any]:
        """Return parent country ID and admin1 metadata for a point."""
        iso3 = iso3_hint.upper() if iso3_hint and iso3_hint.upper() in self.countries else None
        if point and iso3 is None:
            iso3 = self.country(*point)
        result: dict[str, Any] = {"parent_id": f"country:{iso3}" if iso3 else None}
        if iso3:
            result["country_name"] = self.countries[iso3]["name"]
            result["country_code"] = iso3
        if point:
            admin1_id = self.admin1(point[0], point[1], iso3)
            if admin1_id:
                result["admin1_id"] = admin1_id
                result["admin1_name"] = self.admin1_names.get(admin1_id)
        return result


def _place_metadata(located: dict[str, Any], extra: dict[str, Any]) -> dict[str, Any]:
    meta = {key: value for key, value in located.items() if key != "parent_id"}
    meta.update({key: value for key, value in extra.items() if value not in (None, "")})
    return meta


# --------------------------------------------------------------------------- birds


def build_birds(raw: Path, version: str) -> list[dict[str, Any]]:
    zh_names: dict[str, str] = {}
    with (raw / "ebird_zh.csv").open(encoding="utf-8") as stream:
        for row in csv.DictReader(stream):
            zh_names[row["SPECIES_CODE"]] = row["COMMON_NAME"]
    records = []
    with (raw / "ebird_en.csv").open(encoding="utf-8") as stream:
        for row in csv.DictReader(stream):
            if row["CATEGORY"] != "species" or row.get("EXTINCT"):
                continue
            code = row["SPECIES_CODE"]
            zh = zh_names.get(code)
            if zh == row["COMMON_NAME"]:
                zh = None
            records.append(
                _record(
                    entity_id=f"bird:{code}",
                    kind="bird",
                    code=code,
                    name=row["COMMON_NAME"],
                    parent_id=None,
                    source="ebird",
                    source_id=code,
                    source_version=version,
                    point=None,
                    metadata={
                        "sci_name": row["SCIENTIFIC_NAME"],
                        "name_zh": zh,
                        "family": row["FAMILY_COM_NAME"],
                        "family_sci": row["FAMILY_SCI_NAME"],
                        "order": row["ORDER"],
                        "taxon_order": float(row["TAXON_ORDER"] or 0),
                    },
                    extra_search=(row["SCIENTIFIC_NAME"], row["FAMILY_COM_NAME"]),
                )
            )
    return records


# --------------------------------------------------------------------------- Michelin


def build_michelin(raw: Path, version: str, geo: Geocoder) -> list[dict[str, Any]]:
    stars_by_award = {"1 Star": 1, "2 Stars": 2, "3 Stars": 3}
    records: dict[str, dict[str, Any]] = {}
    with (raw / "michelin_my_maps.csv").open(encoding="utf-8") as stream:
        for row in csv.DictReader(stream):
            stars = stars_by_award.get(row["Award"].strip())
            if not stars:
                continue
            try:
                point = (float(row["Latitude"]), float(row["Longitude"]))
            except ValueError:
                point = None
            url = row.get("Url") or ""
            key = hashlib.sha1((url or row["Name"] + row["Address"]).encode()).hexdigest()[:12]
            code = f"{_slug(row['Name'], 40)}-{key[:6]}"
            located = geo.locate(point)
            city = row["Location"].split(",")[0].strip() if row.get("Location") else None
            records[code] = _record(
                entity_id=f"michelin:{code}",
                kind="michelin",
                code=code,
                name=row["Name"],
                parent_id=located["parent_id"],
                source="michelin-my-maps",
                source_id=url or key,
                source_version=version,
                point=point,
                metadata=_place_metadata(
                    located,
                    {
                        "stars": stars,
                        "green_star": row.get("GreenStar") in ("1", "True", "true"),
                        "city": city,
                        "cuisine": row.get("Cuisine"),
                        "price": row.get("Price"),
                        "address": row.get("Address"),
                        "url": url,
                    },
                ),
                rank_score=stars,
                extra_search=(city, row.get("Cuisine"), located.get("country_name")),
            )
    return list(records.values())


# --------------------------------------------------------------------------- UNESCO

WHS_QUERY = """
SELECT ?s ?label ?zhs ?zhc ?zh ?id ?coord ?iso ?crit ?start WHERE {
  ?s wdt:P757 ?id .
  OPTIONAL { ?s rdfs:label ?label FILTER(LANG(?label) = "en") }
  OPTIONAL { ?s rdfs:label ?zhs FILTER(LANG(?zhs) = "zh-hans") }
  OPTIONAL { ?s rdfs:label ?zhc FILTER(LANG(?zhc) = "zh-cn") }
  OPTIONAL { ?s rdfs:label ?zh FILTER(LANG(?zh) = "zh") }
  OPTIONAL { ?s wdt:P625 ?coord }
  OPTIONAL { ?s wdt:P17 ?c . ?c wdt:P298 ?iso }
  OPTIONAL { ?s wdt:P2614 ?critItem . ?critItem rdfs:label ?crit FILTER(LANG(?crit) = "en") }
  OPTIONAL { ?s p:P1435 ?st . ?st ps:P1435 wd:Q9259 . ?st pq:P580 ?start }
}
"""

TENTATIVE_QUERY = """
SELECT ?s ?label ?zhs ?zhc ?zh ?id ?coord ?iso ?start WHERE {
  ?s wdt:P4171 ?id .
  OPTIONAL { ?s rdfs:label ?label FILTER(LANG(?label) = "en") }
  OPTIONAL { ?s rdfs:label ?zhs FILTER(LANG(?zhs) = "zh-hans") }
  OPTIONAL { ?s rdfs:label ?zhc FILTER(LANG(?zhc) = "zh-cn") }
  OPTIONAL { ?s rdfs:label ?zh FILTER(LANG(?zh) = "zh") }
  OPTIONAL { ?s wdt:P625 ?coord }
  OPTIONAL { ?s wdt:P17 ?c . ?c wdt:P298 ?iso }
  OPTIONAL { ?s p:P1435 ?st . ?st ps:P1435 wd:Q12592487 . ?st pq:P580 ?start }
}
"""

NATURAL_CRITERIA = {"(vii)", "(viii)", "(ix)", "(x)"}


def _zh(rows: list[dict[str, str]]) -> Optional[str]:
    """Prefer Simplified Chinese labels; Wikidata's bare "zh" mixes scripts."""
    for key in ("zhs", "zhc", "zh"):
        for row in rows:
            if row.get(key):
                return row[key]
    return None


def _read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8") as stream:
        return list(csv.DictReader(stream))


def _heritage_records(
    rows: list[dict[str, str]],
    *,
    kind: str,
    version: str,
    geo: Geocoder,
    with_type: bool,
) -> list[dict[str, Any]]:
    by_base: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in rows:
        match = re.match(r"\d+", row["id"].strip())
        if match:
            by_base[str(int(match.group(0)))].append(row)

    records = []
    for base, items in by_base.items():
        # Prefer the Wikidata item whose ID is exactly the site ID: serial
        # nominations also have component items such as "1133-001".
        exact = [row for row in items if row["id"].strip() == base]
        primary = (exact or sorted(items, key=lambda row: (len(row["id"]), row["id"])))[0]
        name = primary.get("label") or next((r["label"] for r in items if r.get("label")), "")
        if not name or re.fullmatch(r"Q\d+", name):
            continue
        point = _point(primary.get("coord", "")) or next(
            (p for p in (_point(r.get("coord", "")) for r in items) if p), None
        )
        iso = primary.get("iso") or next((r["iso"] for r in items if r.get("iso")), None)
        located = geo.locate(point, iso)
        years = sorted({r["start"][:4] for r in items if r.get("start")})
        extra: dict[str, Any] = {
            "site_id": base,
            "name_zh": _zh([primary, *items]),
            "wikidata": _qid(primary["s"]),
            "year": years[0] if years else None,
        }
        if with_type:
            criteria = sorted({r["crit"] for r in items if r.get("crit")})
            if criteria:
                natural = [c for c in criteria if c in NATURAL_CRITERIA]
                extra["criteria"] = criteria
                extra["heritage_type"] = (
                    "Mixed" if natural and len(natural) < len(criteria)
                    else "Natural" if natural else "Cultural"
                )
        records.append(
            _record(
                entity_id=f"{kind}:{base}",
                kind=kind,
                code=base,
                name=name,
                parent_id=located["parent_id"],
                # The UNESCO site ID is the external key; the Wikidata item can
                # also appear as a museum or under several site IDs.
                source=f"unesco-{'whs' if with_type else 'tentative'}",
                source_id=base,
                source_version=version,
                point=point,
                metadata=_place_metadata(located, extra),
                extra_search=(located.get("country_name"),),
            )
        )
    return records


def build_unesco(raw: Path, version: str, geo: Geocoder) -> list[dict[str, Any]]:
    return _heritage_records(
        _read_csv(raw / "wikidata_whs.csv"), kind="unesco", version=version, geo=geo, with_type=True
    )


def build_unesco_tentative(raw: Path, version: str, geo: Geocoder) -> list[dict[str, Any]]:
    return _heritage_records(
        _read_csv(raw / "wikidata_tentative.csv"),
        kind="unesco_tentative",
        version=version,
        geo=geo,
        with_type=False,
    )


# --------------------------------------------------------------------------- museums

MUSEUM_ID_QUERY = """
SELECT DISTINCT ?s ?sl ?coord WHERE {
  ?cls wdt:P279* wd:Q33506 .
  ?s wdt:P31 ?cls ; wikibase:sitelinks ?sl ; wdt:P625 ?coord .
  FILTER(?sl >= %(min_sitelinks)d)
}
"""

MUSEUM_DETAIL_QUERY = """
SELECT ?s ?label ?zhs ?zhc ?zh ?iso ?cityLabel WHERE {
  VALUES ?s { %(values)s }
  OPTIONAL { ?s rdfs:label ?label FILTER(LANG(?label) = "en") }
  OPTIONAL { ?s rdfs:label ?zhs FILTER(LANG(?zhs) = "zh-hans") }
  OPTIONAL { ?s rdfs:label ?zhc FILTER(LANG(?zhc) = "zh-cn") }
  OPTIONAL { ?s rdfs:label ?zh FILTER(LANG(?zh) = "zh") }
  OPTIONAL { ?s wdt:P17 ?c . ?c wdt:P298 ?iso }
  OPTIONAL { ?s wdt:P131 ?city . ?city rdfs:label ?cityLabel FILTER(LANG(?cityLabel) = "en") }
}
"""


def download_museums(raw: Path, min_sitelinks: int, force: bool) -> None:
    """Fetch museum IDs first, then labels in batches: one query times out."""
    target = raw / "wikidata_museums.csv"
    if target.is_file() and target.stat().st_size > 0 and not force:
        return
    ids_path = raw / "wikidata_museum_ids.csv"
    _sparql_csv(MUSEUM_ID_QUERY % {"min_sitelinks": min_sitelinks}, ids_path, force)
    base: dict[str, dict[str, str]] = {}
    for row in _read_csv(ids_path):
        base.setdefault(_qid(row["s"]), row)
    qids = sorted(base)
    rows: list[dict[str, str]] = []
    batch_dir = raw / "museum_batches"
    for start in range(0, len(qids), 300):
        batch = qids[start:start + 300]
        part = batch_dir / f"{start:06d}.csv"
        values = " ".join(f"wd:{qid}" for qid in batch)
        _sparql_csv(MUSEUM_DETAIL_QUERY % {"values": values}, part, force)
        for row in _read_csv(part):
            seed = base[_qid(row["s"])]
            rows.append({**row, "coord": seed["coord"], "sl": seed["sl"]})
    fields = ["s", "label", "zhs", "zhc", "zh", "coord", "iso", "cityLabel", "sl"]
    with target.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


class NearestCity:
    """Nearest notable GeoNames city, used to label museums with a city name.

    Wikidata's "located in" (P131) is often a district or quarter (the Louvre
    is in "Saint-Germain-l'Auxerrois"), which reads badly as a subtitle.
    """

    def __init__(self, cities_zip: Path) -> None:
        self.grid: dict[tuple[int, int], list[tuple[float, float, str, int]]] = defaultdict(list)
        for fields in _geonames_rows(cities_zip):
            if len(fields) < 15:
                continue
            try:
                lat, lon, pop = float(fields[4]), float(fields[5]), int(fields[14] or 0)
            except ValueError:
                continue
            self.grid[(int(lat // 0.5), int(lon // 0.5))].append((lat, lon, fields[1], pop))

    def find(self, point: Optional[tuple[float, float]]) -> Optional[str]:
        if not point:
            return None
        import math

        lat, lon = point
        best: Optional[tuple[float, str]] = None
        cell = (int(lat // 0.5), int(lon // 0.5))
        for dlat in (-1, 0, 1):
            for dlon in (-1, 0, 1):
                for clat, clon, name, pop in self.grid.get((cell[0] + dlat, cell[1] + dlon), []):
                    km = 111 * math.hypot(clat - lat, (clon - lon) * math.cos(math.radians(lat)))
                    # Prefer big cities a little further away over tiny suburbs.
                    limit = 30 if pop >= 500_000 else 15 if pop >= 100_000 else 6
                    if km <= limit:
                        score = km - 3 * math.log10(max(pop, 10))
                        if best is None or score < best[0]:
                            best = (score, name)
        return best[1] if best else None


_NEAREST_CITY: Optional[NearestCity] = None


def build_museums(raw: Path, version: str, geo: Geocoder) -> list[dict[str, Any]]:
    global _NEAREST_CITY
    cities_zip = raw.parent / "geonames" / "cities15000.zip"
    if _NEAREST_CITY is None and cities_zip.is_file():
        _NEAREST_CITY = NearestCity(cities_zip)
    grouped: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in _read_csv(raw / "wikidata_museums.csv"):
        grouped[_qid(row["s"])].append(row)
    records = []
    for qid, items in grouped.items():
        primary = items[0]
        name = next((r["label"] for r in items if r.get("label")), "")
        if not name:
            continue
        point = _point(primary.get("coord", ""))
        iso = next((r["iso"] for r in items if r.get("iso")), None)
        located = geo.locate(point, iso)
        city = (_NEAREST_CITY.find(point) if _NEAREST_CITY else None) or next(
            (r["cityLabel"] for r in items if r.get("cityLabel")), None
        )
        records.append(
            _record(
                entity_id=f"museum:{qid}",
                kind="museum",
                code=qid,
                name=name,
                parent_id=located["parent_id"],
                source="wikidata-museum",
                source_id=qid,
                source_version=version,
                point=point,
                metadata=_place_metadata(
                    located,
                    {
                        "name_zh": _zh(items),
                        "city": city,
                        "wikidata": qid,
                        "sitelinks": int(primary.get("sl") or 0),
                    },
                ),
                rank_score=int(primary.get("sl") or 0),
                extra_search=(city, located.get("country_name")),
            )
        )
    return records


# --------------------------------------------------------------------------- GeoNames


def _geonames_rows(path: Path, member: Optional[str] = None) -> Iterator[list[str]]:
    if path.suffix == ".zip":
        with zipfile.ZipFile(path) as archive:
            name = member or archive.namelist()[0]
            with archive.open(name) as binary:
                for line in io.TextIOWrapper(binary, encoding="utf-8"):
                    yield line.rstrip("\n").split("\t")
    else:
        with path.open(encoding="utf-8") as stream:
            for line in stream:
                if line.startswith("#") or not line.strip():
                    continue
                yield line.rstrip("\n").split("\t")


def _iso2_to_iso3(raw: Path) -> dict[str, str]:
    return {row[0]: row[1] for row in _geonames_rows(raw / "countryInfo.txt") if len(row) > 1}


def _admin1_names(raw: Path) -> dict[str, str]:
    return {row[0]: row[2] or row[1] for row in _geonames_rows(raw / "admin1CodesASCII.txt")}


def build_admin2(raw: Path, version: str, geo: Geocoder) -> list[dict[str, Any]]:
    iso3_by_iso2 = _iso2_to_iso3(raw)
    admin1_names = _admin1_names(raw)
    admin2 = [row for row in _geonames_rows(raw / "admin2Codes.txt") if len(row) >= 4]
    wanted = {row[3] for row in admin2}
    coordinates: dict[str, tuple[float, float]] = {}
    print("scanning allCountries.zip for admin2 coordinates", file=sys.stderr)
    for fields in _geonames_rows(raw / "allCountries.zip", "allCountries.txt"):
        if fields[0] in wanted:
            try:
                coordinates[fields[0]] = (float(fields[4]), float(fields[5]))
            except (IndexError, ValueError):
                pass
    records = []
    for code, name, ascii_name, geoname_id in (row[:4] for row in admin2):
        iso2 = code.split(".")[0]
        point = coordinates.get(geoname_id)
        located = geo.locate(point, iso3_by_iso2.get(iso2))
        if not located["parent_id"]:
            continue
        admin1_code = ".".join(code.split(".")[:2])
        meta = _place_metadata(
            located, {"geonames_code": code, "geonames_admin1": admin1_names.get(admin1_code)}
        )
        meta.setdefault("admin1_name", admin1_names.get(admin1_code))
        records.append(
            _record(
                entity_id=f"admin2:{geoname_id}",
                kind="admin2",
                code=geoname_id,
                name=name,
                parent_id=located["parent_id"],
                source="geonames",
                source_id=geoname_id,
                source_version=version,
                point=point,
                metadata=meta,
                extra_search=(ascii_name, meta.get("admin1_name"), located.get("country_name")),
            )
        )
    return records


def build_cities(raw: Path, version: str, geo: Geocoder) -> list[dict[str, Any]]:
    iso3_by_iso2 = _iso2_to_iso3(raw)
    admin1_names = _admin1_names(raw)
    records = []
    for fields in _geonames_rows(raw / "cities15000.zip"):
        if len(fields) < 15:
            continue
        geoname_id, name, ascii_name = fields[0], fields[1], fields[2]
        try:
            point = (float(fields[4]), float(fields[5]))
        except ValueError:
            point = None
        population = int(fields[14] or 0)
        located = geo.locate(point, iso3_by_iso2.get(fields[8]))
        if not located["parent_id"]:
            continue
        meta = _place_metadata(located, {"population": population, "feature_code": fields[7]})
        meta.setdefault("admin1_name", admin1_names.get(f"{fields[8]}.{fields[10]}"))
        records.append(
            _record(
                entity_id=f"city:{geoname_id}",
                kind="city",
                code=geoname_id,
                name=name,
                parent_id=located["parent_id"],
                source="geonames",
                source_id=geoname_id,
                source_version=version,
                point=point,
                metadata=meta,
                rank_score=population,
                extra_search=(ascii_name, meta.get("admin1_name"), located.get("country_name")),
            )
        )
    return records


# --------------------------------------------------------------------------- main

BUILDERS: dict[str, Callable[..., list[dict[str, Any]]]] = {
    "bird": build_birds,
    "michelin": build_michelin,
    "unesco": build_unesco,
    "unesco_tentative": build_unesco_tentative,
    "museum": build_museums,
    "admin2": build_admin2,
    "city": build_cities,
}


def download_sources(
    categories_raw: Path, geonames_raw: Path, min_sitelinks: int, force: bool
) -> None:
    _download(EBIRD_TAXONOMY, categories_raw / "ebird_en.csv", force)
    _download(f"{EBIRD_TAXONOMY}&locale=zh_SIM", categories_raw / "ebird_zh.csv", force)
    _download(MICHELIN_CSV, categories_raw / "michelin_my_maps.csv", force)
    _sparql_csv(WHS_QUERY, categories_raw / "wikidata_whs.csv", force)
    _sparql_csv(TENTATIVE_QUERY, categories_raw / "wikidata_tentative.csv", force)
    download_museums(categories_raw, min_sitelinks, force)
    for name in ("countryInfo.txt", "admin1CodesASCII.txt", "admin2Codes.txt",
                 "cities15000.zip", "allCountries.zip"):
        _download(GEONAMES + name, geonames_raw / name, force)


def _write_jsonl(path: Path, records: Iterable[dict[str, Any]]) -> int:
    count = 0
    with path.open("w", encoding="utf-8") as stream:
        for record in records:
            stream.write(json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n")
            count += 1
    return count


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--raw-dir", type=Path, default=Path("../data/raw/categories"))
    parser.add_argument("--geonames-dir", type=Path, default=Path("../data/raw/geonames"))
    parser.add_argument("--geo-dir", type=Path, default=Path("../data/normalized/geoboundaries"))
    parser.add_argument(
        "--adm0-dir", type=Path, default=Path("../data/raw/geoboundaries/provider/adm0")
    )
    parser.add_argument("--output-dir", type=Path, default=Path("../data/normalized/categories"))
    parser.add_argument("--only", nargs="*", choices=sorted(BUILDERS), help="Kinds to build")
    parser.add_argument("--download", action="store_true", help="Fetch missing source files")
    parser.add_argument("--force-download", action="store_true")
    parser.add_argument("--min-museum-sitelinks", type=int, default=5)
    parser.add_argument("--source-version", default=time.strftime("%Y-%m"))
    args = parser.parse_args()

    if args.download or args.force_download:
        download_sources(args.raw_dir, args.geonames_dir, args.min_museum_sitelinks,
                         args.force_download)

    geo = Geocoder(args.geo_dir, args.adm0_dir)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    counts: dict[str, int] = {}
    for kind in args.only or list(BUILDERS):
        source_dir = args.geonames_dir if kind in ("admin2", "city") else args.raw_dir
        builder = BUILDERS[kind]
        started = time.time()
        records = builder(source_dir, args.source_version) if kind == "bird" else builder(
            source_dir, args.source_version, geo
        )
        records.sort(key=lambda record: record["id"])
        counts[kind] = _write_jsonl(args.output_dir / f"{kind}.jsonl", records)
        print(f"{kind}: {counts[kind]} records in {time.time() - started:.1f}s", file=sys.stderr)

    # Combined artifact: geography first so every parent precedes its children.
    combined = args.output_dir / "catalog_all.jsonl"
    with combined.open("w", encoding="utf-8") as out:
        total = 0
        # Admin1 rows from geoBoundaries only know their parent ID; add the
        # country name so clients can show "Kyoto Prefecture · Japan".
        with (args.geo_dir / "catalog_entities.jsonl").open(encoding="utf-8") as stream:
            for line in stream:
                row = json.loads(line)
                if row["kind"] == "admin1" and row.get("parent_id"):
                    country = geo.countries.get(row["parent_id"].removeprefix("country:"))
                    if country:
                        row["metadata"] = {**row["metadata"], "country_name": country["name"]}
                out.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
                total += 1
        for path in (args.output_dir / f"{kind}.jsonl" for kind in BUILDERS):
            if path.is_file():
                with path.open(encoding="utf-8") as stream:
                    for line in stream:
                        out.write(line)
                        total += 1
    for kind in BUILDERS:
        path = args.output_dir / f"{kind}.jsonl"
        if kind not in counts and path.is_file():
            with path.open(encoding="utf-8") as stream:
                counts[kind] = sum(1 for _ in stream)
    manifest = {"records": counts, "combined_records": total, "source_version": args.source_version}
    (args.output_dir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
