# Bookshelf API

A RESTful API for managing **authors** and their **books**, built with
**FastAPI**, **SQLAlchemy 2** and **SQLite** (PostgreSQL-ready).

- Full CRUD (`POST`, `GET`, `PUT`, `PATCH`, `DELETE`) on two related resources
- Input validation with Pydantic v2 (types, lengths, ranges, ISBN pattern)
- Consistent JSON error format and correct HTTP status codes
- Pagination, filtering and sorting on list endpoints
- Interactive docs (Swagger UI / ReDoc) generated from the code
- Automated test suite (pytest)

## Quick start

```bash
git clone <your-repo-url> bookshelf-api
cd bookshelf-api

python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt

uvicorn app.main:app --reload
```

The server starts at <http://127.0.0.1:8000>. Tables are created automatically
on first start (SQLite file `bookshelf.db`).

| URL | Description |
|---|---|
| `/docs` | Swagger UI (try requests in the browser) |
| `/redoc` | ReDoc reference |
| `/openapi.json` | Machine-readable OpenAPI 3 spec (also saved in `docs/openapi.json`) |

### Run the tests

```bash
pytest -q
```

### Use PostgreSQL instead of SQLite

```bash
pip install psycopg2-binary
export DATABASE_URL="postgresql+psycopg2://user:password@localhost:5432/bookshelf"
uvicorn app.main:app
```

## Project layout

```
app/
  main.py          FastAPI app, router registration, health check
  database.py      Engine, session, DATABASE_URL config
  models.py        SQLAlchemy models (Author, Book)
  schemas.py       Pydantic request/response schemas + validation rules
  errors.py        Global exception handlers -> uniform JSON errors
  routers/
    authors.py     /authors endpoints
    books.py       /books endpoints
tests/test_api.py  End-to-end tests (in-memory SQLite)
docs/
  API.md           Full endpoint reference with examples
  openapi.json     Exported OpenAPI spec
```

## Data models

### Author

| Field | Type | Rules |
|---|---|---|
| `id` | integer | Server-generated primary key |
| `name` | string | Required, 1-100 chars, trimmed, **unique** (case-insensitive) |
| `bio` | string \| null | Optional, max 2000 chars |
| `created_at` | datetime (UTC) | Server-generated |

### Book

| Field | Type | Rules |
|---|---|---|
| `id` | integer | Server-generated primary key |
| `title` | string | Required, 1-200 chars, trimmed |
| `isbn` | string \| null | Optional, 10 or 13 digits (no hyphens), **unique** |
| `published_year` | integer \| null | Optional, >= 1000, not beyond next year |
| `price` | number | Optional (default 0), 0 - 100000, rounded to 2 decimals |
| `author_id` | integer | Required (on write), must reference an existing author |
| `author` | object | Read-only `{id, name}` returned in responses |
| `created_at` / `updated_at` | datetime (UTC) | Server-generated |

**Relationship:** one Author has many Books (`books.author_id -> authors.id`).
An author with books cannot be deleted (409).

## Endpoints

| Method | Path | Description | Success |
|---|---|---|---|
| `POST` | `/authors` | Create an author | `201` |
| `GET` | `/authors` | List authors (`q`, `limit`, `offset`) | `200` |
| `GET` | `/authors/{id}` | Get one author | `200` |
| `PUT` | `/authors/{id}` | Replace an author | `200` |
| `PATCH` | `/authors/{id}` | Partially update an author | `200` |
| `DELETE` | `/authors/{id}` | Delete an author (must have no books) | `204` |
| `POST` | `/books` | Create a book | `201` |
| `GET` | `/books` | List books (filters, sort, pagination) | `200` |
| `GET` | `/books/{id}` | Get one book | `200` |
| `PUT` | `/books/{id}` | Replace a book | `200` |
| `PATCH` | `/books/{id}` | Partially update a book | `200` |
| `DELETE` | `/books/{id}` | Delete a book | `204` |
| `GET` | `/health` | Health check | `200` |

`GET /books` query parameters: `q` (title search), `author_id`, `min_year`,
`max_year`, `max_price`, `sort` (`title`, `published_year`, `price`,
`created_at`; prefix `-` for descending), `limit` (1-100, default 20), `offset`.

Full request/response examples are in [`docs/API.md`](docs/API.md).

## Error format

Every error, including unknown routes and malformed JSON, returns:

```json
{
  "error": {
    "code": "validation_error",
    "message": "Request validation failed",
    "details": [{ "field": "isbn", "message": "String should match pattern ..." }]
  }
}
```

| Status | `code` | When |
|---|---|---|
| 404 | `not_found` | Resource or route does not exist |
| 405 | `method_not_allowed` | Wrong HTTP verb for the route |
| 409 | `conflict` | Duplicate name/ISBN, or deleting an author that still has books |
| 422 | `validation_error` | Invalid body/query/path, or `author_id` does not exist |
| 500 | `error` | Unexpected database failure |

## Quick example

```bash
curl -X POST localhost:8000/authors -H 'Content-Type: application/json' \
     -d '{"name": "Ursula K. Le Guin"}'

curl -X POST localhost:8000/books -H 'Content-Type: application/json' \
     -d '{"title": "The Dispossessed", "author_id": 1, "isbn": "9780060512750", "published_year": 1974, "price": 12.5}'

curl "localhost:8000/books?author_id=1&sort=-price"
```

## Design notes

- **PUT vs PATCH:** `PUT` replaces the full representation (omitted optional
  fields reset to defaults); `PATCH` changes only the fields sent.
- **Application-level uniqueness checks** give friendly 409 messages; database
  `UNIQUE` constraints remain as the safety net (race conditions map to 409 too).
- **Location header** is returned on `201 Created`.
- Schema is created with `create_all` for simplicity; for production use Alembic
  migrations.
