"""Registry of trackable catalog kinds.

Every check-in references one ``catalog_entities`` row. The row's ``kind``
decides which achievement category it unlocks. Clients receive this registry
from ``GET /v1/categories`` so a new kind can be added on the server without
hard-coding counts or search hints in every client.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

from app.db import CatalogEntity


@dataclass(frozen=True)
class CategoryKind:
    kind: str
    type_key: str
    group: str
    label: str
    label_zh: str
    emoji: str
    search_hint: str
    # Place-like kinds have a parent country and count toward countries visited.
    is_place: bool = True


CATEGORY_KINDS: tuple[CategoryKind, ...] = (
    CategoryKind("country", "geography.country", "geography", "Countries", "国家与地区", "🌍",
                 "Search a country"),
    CategoryKind("admin1", "geography.state", "geography", "States & provinces", "省 / 州", "🗺️",
                 "Search a state or province"),
    CategoryKind("admin2", "geography.admin2", "geography", "Counties & districts", "市县 / 区",
                 "🏘️", "Search a county, district or prefecture"),
    CategoryKind("city", "geography.city", "geography", "Cities", "城市", "🏙️",
                 "Search a city"),
    CategoryKind("bird", "wildlife.bird", "wildlife", "Birds", "鸟种", "🐦",
                 "Search by English, Chinese or scientific name", is_place=False),
    CategoryKind("michelin", "culinary.michelin", "culinary", "Michelin-starred restaurants",
                 "米其林星级餐厅", "⭐", "Search a restaurant or city"),
    CategoryKind("unesco", "heritage.unesco", "heritage", "UNESCO World Heritage",
                 "世界遗产", "🏛️", "Search a World Heritage Site"),
    CategoryKind("unesco_tentative", "heritage.unesco_tentative", "heritage",
                 "UNESCO Tentative List", "世界遗产预备名录", "📜",
                 "Search a Tentative List site"),
    CategoryKind("museum", "culture.museum", "culture", "Museums", "博物馆", "🖼️",
                 "Search a museum or city"),
)

KINDS: dict[str, CategoryKind] = {item.kind: item for item in CATEGORY_KINDS}
GEOGRAPHY_KINDS = frozenset(item.kind for item in CATEGORY_KINDS if item.group == "geography")


def _stars(count: Any) -> Optional[str]:
    try:
        value = int(count)
    except (TypeError, ValueError):
        return None
    return "★" * value if 1 <= value <= 3 else None


def _join(*parts: Any, sep: str = ", ") -> Optional[str]:
    values = [str(part).strip() for part in parts if part not in (None, "")]
    values = [value for value in values if value]
    return sep.join(values) if values else None


def describe_entity(entity: CatalogEntity) -> dict[str, Optional[str]]:
    """Return human-readable, client-ready descriptors for one catalog row.

    The raw metadata stays server-side; clients only need a subtitle line, an
    optional local-language name, and a short badge such as Michelin stars.
    """
    meta = entity.metadata_json or {}
    kind = entity.kind
    country = meta.get("country_name")
    subtitle: Optional[str] = None
    badge: Optional[str] = None
    local_name: Optional[str] = meta.get("name_zh")

    if kind == "admin1":
        subtitle = country
    elif kind in ("admin2", "city"):
        subtitle = _join(meta.get("admin1_name"), country)
        population = meta.get("population")
        if kind == "city" and population:
            try:
                subtitle = _join(subtitle, f"pop. {int(population):,}", sep=" · ")
            except (TypeError, ValueError):
                pass
    elif kind == "bird":
        subtitle = _join(meta.get("sci_name"), meta.get("family"), sep=" · ")
    elif kind == "michelin":
        badge = _stars(meta.get("stars"))
        subtitle = _join(_join(meta.get("city"), country), meta.get("cuisine"), sep=" · ")
        if meta.get("green_star"):
            badge = _join(badge, "🌿", sep=" ")
    elif kind == "unesco":
        badge = meta.get("heritage_type")
        subtitle = _join(country, meta.get("year") and f"inscribed {meta['year']}", sep=" · ")
    elif kind == "unesco_tentative":
        subtitle = _join(country, meta.get("year") and f"submitted {meta['year']}", sep=" · ")
    elif kind == "museum":
        subtitle = _join(meta.get("city"), country)

    return {"subtitle": subtitle, "badge": badge, "localName": local_name}


def country_id_for(entity: CatalogEntity) -> Optional[str]:
    """Return the country a check-in on this entity implies the user visited."""
    if entity.kind == "country":
        return entity.id
    if entity.parent_id and entity.parent_id.startswith("country:"):
        return entity.parent_id
    return None
