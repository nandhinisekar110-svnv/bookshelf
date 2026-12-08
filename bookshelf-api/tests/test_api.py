import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.main import app


@pytest.fixture()
def client():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )

    @event.listens_for(engine, "connect")
    def _fk(conn, _):
        conn.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False)

    def override():
        db = Session()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


def make_author(client, name="Ursula K. Le Guin"):
    r = client.post("/authors", json={"name": name, "bio": "SF author"})
    assert r.status_code == 201
    return r.json()


def make_book(client, author_id, **kw):
    body = {"title": "The Dispossessed", "author_id": author_id, "price": 12.5, **kw}
    r = client.post("/books", json=body)
    assert r.status_code == 201, r.text
    return r.json()


# ---------------------------------------------------------------- meta
def test_health_and_docs(client):
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/openapi.json").status_code == 200


# ------------------------------------------------------------- authors
def test_author_crud_lifecycle(client):
    a = make_author(client)
    assert client.get(f"/authors/{a['id']}").json()["name"] == a["name"]

    r = client.put(f"/authors/{a['id']}", json={"name": "Ursula Le Guin"})
    assert r.status_code == 200 and r.json()["bio"] is None

    r = client.patch(f"/authors/{a['id']}", json={"bio": "Updated"})
    assert r.json()["bio"] == "Updated" and r.json()["name"] == "Ursula Le Guin"

    assert client.delete(f"/authors/{a['id']}").status_code == 204
    assert client.get(f"/authors/{a['id']}").status_code == 404


def test_author_validation_and_conflicts(client):
    r = client.post("/authors", json={"name": "   "})
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "validation_error"
    assert r.json()["error"]["details"][0]["field"] == "name"

    make_author(client, "Octavia Butler")
    r = client.post("/authors", json={"name": "octavia butler"})
    assert r.status_code == 409

    a = make_author(client, "Someone Else")
    assert client.patch(f"/authors/{a['id']}", json={"name": None}).status_code == 422


def test_author_list_search_pagination(client):
    for n in ["Alpha", "Beta", "Gamma"]:
        make_author(client, n)
    page = client.get("/authors", params={"limit": 2}).json()
    assert page["total"] == 3 and len(page["items"]) == 2
    assert client.get("/authors", params={"q": "gam"}).json()["total"] == 1
    assert client.get("/authors", params={"limit": 0}).status_code == 422


def test_cannot_delete_author_with_books(client):
    a = make_author(client)
    make_book(client, a["id"])
    r = client.delete(f"/authors/{a['id']}")
    assert r.status_code == 409


# --------------------------------------------------------------- books
def test_book_crud_lifecycle(client):
    a = make_author(client)
    b = make_book(client, a["id"], isbn="9780060512750", published_year=1974)
    assert b["author"]["name"] == a["name"]

    r = client.put(
        f"/books/{b['id']}",
        json={"title": "Left Hand", "author_id": a["id"], "price": 9.99},
    )
    assert r.status_code == 200 and r.json()["isbn"] is None

    r = client.patch(f"/books/{b['id']}", json={"price": 15})
    assert r.json()["price"] == 15 and r.json()["title"] == "Left Hand"

    assert client.delete(f"/books/{b['id']}").status_code == 204
    assert client.get(f"/books/{b['id']}").status_code == 404


def test_book_validation(client):
    a = make_author(client)
    base = {"title": "X", "author_id": a["id"]}
    assert client.post("/books", json={**base, "isbn": "abc"}).status_code == 422
    assert client.post("/books", json={**base, "price": -1}).status_code == 422
    assert client.post("/books", json={**base, "published_year": 99999}).status_code == 422
    assert client.post("/books", json={"title": "X"}).status_code == 422
    # author must exist
    r = client.post("/books", json={**base, "author_id": 9999})
    assert r.status_code == 422 and "author_id" in r.json()["error"]["message"]
    # malformed JSON
    r = client.post("/books", content="{bad", headers={"content-type": "application/json"})
    assert r.status_code == 422


def test_duplicate_isbn_conflict(client):
    a = make_author(client)
    make_book(client, a["id"], isbn="9780060512750")
    r = client.post(
        "/books",
        json={"title": "Y", "author_id": a["id"], "isbn": "9780060512750"},
    )
    assert r.status_code == 409


def test_book_filter_sort_paginate(client):
    a1, a2 = make_author(client, "A1"), make_author(client, "A2")
    make_book(client, a1["id"], title="Alpha", published_year=1990, price=10)
    make_book(client, a1["id"], title="Beta", published_year=2000, price=20)
    make_book(client, a2["id"], title="Gamma", published_year=2010, price=30)

    r = client.get("/books", params={"author_id": a1["id"]}).json()
    assert r["total"] == 2
    r = client.get("/books", params={"min_year": 1995, "max_price": 25}).json()
    assert [b["title"] for b in r["items"]] == ["Beta"]
    r = client.get("/books", params={"sort": "-price", "limit": 1}).json()
    assert r["items"][0]["title"] == "Gamma" and r["total"] == 3
    assert client.get("/books", params={"sort": "nope"}).status_code == 422
    assert client.get("/books", params={"min_year": 2020, "max_year": 2000}).status_code == 422


def test_error_format_for_unknown_route_and_method(client):
    r = client.get("/nope")
    assert r.status_code == 404 and r.json()["error"]["code"] == "not_found"
    r = client.post("/health")
    assert r.status_code == 405 and r.json()["error"]["code"] == "method_not_allowed"
    assert client.get("/books/abc").status_code == 422
