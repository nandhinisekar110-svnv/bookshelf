"""Application entry point.

Run with:  uvicorn app.main:app --reload
"""
from contextlib import asynccontextmanager

from fastapi import FastAPI

from . import models  # noqa: F401  (registers tables on Base.metadata)
from .database import Base, engine
from .errors import register_error_handlers
from .routers import authors, books

DESCRIPTION = """
A small RESTful API for managing **authors** and their **books**.

* Full CRUD on both resources (POST, GET, PUT, PATCH, DELETE)
* Pagination, filtering and sorting on list endpoints
* Consistent JSON error format: `{"error": {"code", "message", "details"}}`
"""


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(
    title="Bookshelf API",
    version="1.0.0",
    description=DESCRIPTION,
    lifespan=lifespan,
)
register_error_handlers(app)
app.include_router(authors.router)
app.include_router(books.router)


@app.get("/", tags=["Meta"], summary="API index")
def root():
    return {"name": "Bookshelf API", "version": app.version, "docs": "/docs"}


@app.get("/health", tags=["Meta"], summary="Health check")
def health():
    return {"status": "ok"}
