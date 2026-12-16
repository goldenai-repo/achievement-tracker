from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth import CurrentUser, get_current_user
from app.categories import CATEGORY_KINDS, describe_entity
from app.checkins import CheckInCreate, create_checkin, get_summary
from app.db import Base, CatalogEntity, User, get_db, init_db
from app.main import app
from app.rankings import get_category_ranking


def _entity(entity_id, kind, name, parent_id=None, rank_score=0.0, search_text=None, **meta):
    now = datetime.now(timezone.utc)
    return CatalogEntity(
        id=entity_id,
        kind=kind,
        code=entity_id.split(":", 1)[1],
        name=name,
        name_ascii=name,
        parent_id=parent_id,
        source="test",
        source_id=entity_id,
        source_version="test",
        metadata_json=meta,
        search_text=search_text,
        rank_score=rank_score,
        active=True,
        created_at=now,
        updated_at=now,
    )


@pytest.fixture()
def db():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    init_db(engine)
    factory = sessionmaker(bind=engine)
    with factory() as session:
        session.add_all(
            [
                _entity("country:FRA", "country", "France"),
                _entity("country:PER", "country", "Peru"),
                _entity(
                    "museum:Q19675", "museum", "Louvre", "country:FRA", 200,
                    "louvre | 卢浮宫 | paris", name_zh="卢浮宫", city="Paris",
                    country_name="France",
                ),
                _entity(
                    "museum:Q1", "museum", "Parish Museum of Lourdes", "country:FRA", 3,
                    "parish museum of lourdes", city="Lourdes", country_name="France",
                ),
                _entity(
                    "unesco:274", "unesco", "Historic Sanctuary of Machu Picchu", "country:PER",
                    heritage_type="Mixed", year="1983", country_name="Peru",
                ),
                _entity(
                    "michelin:arpege-1", "michelin", "Arpège", "country:FRA", 3,
                    stars=3, city="Paris", cuisine="Creative", country_name="France",
                ),
                _entity(
                    "bird:grbher3", "bird", "Great Blue Heron", None, 0,
                    "great blue heron | 大蓝鹭 | ardea herodias",
                    sci_name="Ardea herodias", name_zh="大蓝鹭", family="Herons",
                ),
            ]
        )
        session.commit()
        yield session


@pytest.fixture()
def client(db):
    app.dependency_overrides[get_db] = lambda: db
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_catalog_search_is_public_and_ranks_prefix_and_popularity(client) -> None:
    response = client.get("/v1/catalog", params={"kind": "museum", "q": "l"})
    assert response.status_code == 200
    assert [row["id"] for row in response.json()] == ["museum:Q19675", "museum:Q1"]

    by_chinese = client.get("/v1/catalog", params={"kind": "bird", "q": "大蓝鹭"}).json()
    assert by_chinese[0]["name"] == "Great Blue Heron"
    assert by_chinese[0]["localName"] == "大蓝鹭"
    assert by_chinese[0]["subtitle"] == "Ardea herodias · Herons"
    assert by_chinese[0]["boundaryGeoJsonUrl"] is None

    by_scientific = client.get("/v1/catalog", params={"kind": "bird", "q": "ardea"}).json()
    assert [row["id"] for row in by_scientific] == ["bird:grbher3"]


def test_catalog_rejects_unknown_kind(client) -> None:
    assert client.get("/v1/catalog", params={"kind": "movie"}).status_code == 400


def test_categories_report_catalog_totals(client) -> None:
    rows = {row["kind"]: row for row in client.get("/v1/categories").json()}
    assert set(rows) == {item.kind for item in CATEGORY_KINDS}
    assert rows["museum"]["total"] == 2
    assert rows["museum"]["typeKey"] == "culture.museum"
    assert rows["bird"]["isPlace"] is False
    assert rows["admin2"]["total"] == 0


def test_describe_entity_formats_michelin_and_unesco(db) -> None:
    assert describe_entity(db.get(CatalogEntity, "michelin:arpege-1")) == {
        "subtitle": "Paris, France · Creative",
        "badge": "★★★",
        "localName": None,
    }
    assert describe_entity(db.get(CatalogEntity, "unesco:274"))["subtitle"] == (
        "Peru · inscribed 1983"
    )


def test_place_checkins_count_their_country_but_birds_do_not(db) -> None:
    user = CurrentUser(uid="u1", email=None, display_name="Ana")
    when = datetime(2025, 5, 1, tzinfo=timezone.utc)
    for entity_id in ("museum:Q19675", "unesco:274", "bird:grbher3", "michelin:arpege-1"):
        create_checkin(db, user, CheckInCreate(entity_id=entity_id, visited_at=when))

    summary = get_summary(db, "u1")
    assert summary["countryCount"] == 2
    assert summary["byKind"] == {"museum": 1, "unesco": 1, "bird": 1, "michelin": 1}


def test_category_ranking_counts_distinct_entities(db) -> None:
    when = datetime(2025, 5, 1, tzinfo=timezone.utc)
    ana = CurrentUser(uid="u1", email=None, display_name="Ana")
    ben = CurrentUser(uid="u2", email=None, display_name="Ben")
    create_checkin(db, ana, CheckInCreate(entity_id="museum:Q19675", visited_at=when))
    create_checkin(db, ana, CheckInCreate(entity_id="museum:Q19675", visited_at=when))
    create_checkin(db, ben, CheckInCreate(entity_id="museum:Q19675", visited_at=when))
    create_checkin(db, ben, CheckInCreate(entity_id="museum:Q1", visited_at=when))
    assert db.get(User, "u1") is not None

    ranking = get_category_ranking(db, "u1", "museum")
    assert [(e["displayName"], e["rank"], e["uniqueCount"]) for e in ranking["entries"]] == [
        ("Ben", 1, 2),
        ("Ana", 2, 1),
    ]
    assert ranking["me"]["checkinCount"] == 2


def test_category_ranking_endpoint_requires_known_kind(client) -> None:
    app.dependency_overrides[get_current_user] = lambda: CurrentUser("u1", None, None)
    assert client.get("/v1/rankings/category/museum").status_code == 200
    assert client.get("/v1/rankings/category/movie").status_code == 404


def test_init_db_adds_search_columns_to_existing_table(tmp_path) -> None:
    from sqlalchemy import inspect, text

    engine = create_engine(f"sqlite:///{tmp_path / 'old.db'}")
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE catalog_entities (id VARCHAR(160) PRIMARY KEY, "
                                "kind VARCHAR(32), parent_id VARCHAR(160))"))
    Base.metadata.create_all(engine)
    init_db(engine)
    columns = {column["name"] for column in inspect(engine).get_columns("catalog_entities")}
    assert {"search_text", "rank_score"} <= columns
