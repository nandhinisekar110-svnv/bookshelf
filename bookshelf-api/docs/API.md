# Bookshelf API Reference

Base URL (local): `http://127.0.0.1:8000`
Content type: `application/json` for all requests and responses (except `204`).
Interactive version: `/docs` (Swagger UI) and `/redoc`. Spec: `docs/openapi.json`.

---

## Authors

### POST /authors
Create an author.

Request
```json
{ "name": "Ursula K. Le Guin", "bio": "American author of science fiction." }
```
Response `201 Created` + `Location: /authors/1`
```json
{ "id": 1, "name": "Ursula K. Le Guin", "bio": "American author of science fiction.",
  "created_at": "2026-12-08T13:28:08.984011" }
```
Errors: `409` name already exists (case-insensitive), `422` invalid body.

### GET /authors
Query: `q` (name contains), `limit` (1-100, default 20), `offset` (default 0).

Response `200`
```json
{ "items": [ { "id": 1, "name": "Ursula K. Le Guin", "bio": null, "created_at": "..." } ],
  "total": 1, "limit": 20, "offset": 0 }
```

### GET /authors/{author_id}
Response `200`: an author object. Error `404` if not found.

### PUT /authors/{author_id}
Replace the author. Body is identical to `POST`. Omitted `bio` is reset to `null`.
Errors: `404`, `409`, `422`.

### PATCH /authors/{author_id}
Update only the provided fields.
```json
{ "bio": "Updated biography" }
```
`name` cannot be set to `null`. Errors: `404`, `409`, `422`.

### DELETE /authors/{author_id}
Response `204 No Content`.
Errors: `404`; `409` if the author still has books.

---

## Books

### POST /books
```json
{ "title": "The Dispossessed", "author_id": 1, "isbn": "9780060512750",
  "published_year": 1974, "price": 12.5 }
```
Response `201 Created` + `Location: /books/1`
```json
{ "id": 1, "title": "The Dispossessed", "isbn": "9780060512750",
  "published_year": 1974, "price": 12.5,
  "author": { "id": 1, "name": "Ursula K. Le Guin" },
  "created_at": "2026-12-08T13:28:09.009244",
  "updated_at": "2026-12-08T13:28:09.009249" }
```
Errors: `409` duplicate ISBN; `422` invalid field or `author_id` does not exist.

### GET /books
| Param | Type | Description |
|---|---|---|
| `q` | string | Title contains (case-insensitive) |
| `author_id` | int | Only books by this author |
| `min_year`, `max_year` | int | Publication year range (`min_year` <= `max_year`) |
| `max_price` | number | Price ceiling |
| `sort` | string | `title` (default), `published_year`, `price`, `created_at`; prefix `-` = descending |
| `limit` | int | 1-100, default 20 |
| `offset` | int | Default 0 |

Response `200`
```json
{ "items": [ { "id": 1, "title": "The Dispossessed", "...": "..." } ],
  "total": 1, "limit": 20, "offset": 0 }
```
`total` is the number of matches before pagination.

### GET /books/{book_id}
Response `200`: a book object. Error `404`.

### PUT /books/{book_id}
Replace the book. Body identical to `POST`. Errors: `404`, `409`, `422`.

### PATCH /books/{book_id}
Update only provided fields, e.g. `{ "price": 15 }`.
`title`, `price`, `author_id` cannot be `null`. Errors: `404`, `409`, `422`.

### DELETE /books/{book_id}
Response `204 No Content`. Error `404`.

---

## Meta

| Method | Path | Response |
|---|---|---|
| GET | `/` | `{ "name": "Bookshelf API", "version": "1.0.0", "docs": "/docs" }` |
| GET | `/health` | `{ "status": "ok" }` |

---

## Errors

All errors share one shape:
```json
{ "error": { "code": "validation_error", "message": "Request validation failed",
             "details": [ { "field": "isbn", "message": "String should match pattern '^(\\d{10}|\\d{13})$'" } ] } }
```
`details` appears only for validation errors.

| Status | code | Meaning |
|---|---|---|
| 404 | `not_found` | Unknown resource or route |
| 405 | `method_not_allowed` | HTTP verb not supported on this path |
| 409 | `conflict` | Duplicate author name / ISBN, or author still has books |
| 422 | `validation_error` | Body, query or path parameter failed validation |
| 500 | `error` | Unexpected database error |

## Validation rules summary

| Field | Rule |
|---|---|
| `author.name` | 1-100 chars after trimming; unique, case-insensitive |
| `author.bio` | <= 2000 chars |
| `book.title` | 1-200 chars after trimming |
| `book.isbn` | exactly 10 or 13 digits; unique |
| `book.published_year` | integer >= 1000 and <= current year + 1 |
| `book.price` | 0 <= price <= 100000, rounded to 2 decimals |
| `book.author_id` | positive integer referencing an existing author |
