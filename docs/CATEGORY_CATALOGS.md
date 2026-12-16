# Category catalogs

All trackable things live in `catalog_entities`, one row per item, with
`kind` choosing the category. The API never fetches from third parties at
runtime: catalogs are built offline into a JSONL artifact and imported.

## Kinds and sources

| kind | ID | Source | Licence | Notes |
|---|---|---|---|---|
| `country`, `admin1` | `country:ISO3`, `admin1:…` | geoBoundaries ADM0/ADM1 | CC BY 4.0 | Built by `download_geoboundaries_catalog` (polygons too) |
| `admin2` | `admin2:{geonameid}` | GeoNames `admin2Codes.txt` + `allCountries` | CC BY 4.0 | See the caveat below |
| `city` | `city:{geonameid}` | GeoNames `cities15000` | CC BY 4.0 | Population stored in metadata and used for ranking |
| `bird` | `bird:{ebird code}` | eBird/Clements taxonomy API (`en` + `zh_SIM`) | eBird terms of use | Species only; not a place, so it adds no country |
| `michelin` | `michelin:{slug}-{hash}` | [ngshiheng/michelin-my-maps](https://github.com/ngshiheng/michelin-my-maps) | See the repo (community scrape of the Guide) | 1–3 stars only; green star kept as a flag |
| `unesco` | `unesco:{site id}` | Wikidata P757 | CC0 | Transnational components are grouped by base site ID |
| `unesco_tentative` | `unesco_tentative:{id}` | Wikidata P4171 | CC0 | |
| `museum` | `museum:{QID}` | Wikidata, `P31/P279* Q33506` | CC0 | Only items with ≥ 5 sitelinks (`--min-museum-sitelinks`) |

Every place gets `parent_id = country:ISO3`, plus `admin1_id`/`admin1_name`
in metadata, by point-in-polygon lookup against the geoBoundaries shapes
(nearest polygon within a small tolerance for coastal points). Chinese names
come from the source where it has them (eBird `zh_SIM`, Wikidata
`zh-hans` → `zh-cn` → `zh`); none are machine-translated. Museums are
labelled with the nearest notable GeoNames city, because Wikidata's "located
in" is often a quarter or district.

`search_text` holds extra searchable names (Chinese name, scientific name,
city, cuisine…). `rank_score` orders results when the search is blank or
equally good: population for cities, stars for Michelin, sitelinks for
museums and heritage sites.

## Building and importing

```bash
cd backend
uv sync --extra pipeline          # shapely, for the geocoder
# geoBoundaries first: the other builders use its polygons
uv run python -m scripts.download_geoboundaries_catalog
# downloads into data/raw/{geonames,categories}, writes data/normalized/categories/
uv run python -m scripts.build_category_catalogs --download
# rebuild one kind from cached downloads
uv run python -m scripts.build_category_catalogs --only museum
# import (idempotent; upserts by id)
uv run python -m scripts.import_catalog_artifact \
  --artifact ../data/normalized/categories/catalog_all.jsonl
```

`manifest.json` in the output folder records counts per kind. The full build
is about 112k rows and imports in roughly 15 s on SQLite.

## Schema changes

`catalog_entities` gained `search_text` (text) and `rank_score` (float),
plus an index on `(kind, parent_id)`. `init_db()` adds missing columns with
`ALTER TABLE … ADD COLUMN` on startup, so existing databases (including
Cloud SQL) upgrade without data loss. Re-import the artifact afterwards to
fill them.

## API

- `GET /v1/categories`: public; the registry with live totals per kind.
- `GET /v1/catalog?kind=…&q=…&parentId=country:JPN&limit=…`: public. Matches
  name, ASCII name, code and `search_text`; exact matches first, then prefix,
  then `rank_score`. Each row carries `subtitle`, `badge` and `localName` for
  display.
- `GET /v1/rankings/category/{kind}`: signed in; ranks users by distinct
  items of that kind.

## Known limitations

- GeoNames admin2 is not the same level everywhere. In China it is the
  prefecture (地级市, 360 units), so districts such as 海淀区 are admin3 and are
  not in the catalog yet.
- Michelin data is a community scrape and lags the Guide by up to a few months.
- Museum coverage is limited to museums notable enough to have ≥ 5 Wikipedia
  editions; lower `--min-museum-sitelinks` for more.
