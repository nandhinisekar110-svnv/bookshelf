"""Pydantic schemas: request validation and response serialisation."""
from datetime import date, datetime
from typing import Generic, TypeVar

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

T = TypeVar("T")


def _strip(v: str | None) -> str | None:
    return v.strip() if isinstance(v, str) else v


# ----------------------------------------------------------------- Authors
class AuthorBase(BaseModel):
    name: str = Field(min_length=1, max_length=100, examples=["Ursula K. Le Guin"])
    bio: str | None = Field(default=None, max_length=2000)

    _strip_name = field_validator("name", mode="before")(_strip)


class AuthorCreate(AuthorBase):
    """Body for POST and PUT (full representation)."""


class AuthorUpdate(BaseModel):
    """Body for PATCH: every field optional."""

    name: str | None = Field(default=None, min_length=1, max_length=100)
    bio: str | None = Field(default=None, max_length=2000)

    _strip_name = field_validator("name", mode="before")(_strip)

    @model_validator(mode="after")
    def _name_not_null(self):
        if "name" in self.model_fields_set and self.name is None:
            raise ValueError("name cannot be null")
        return self


class AuthorOut(AuthorBase):
    model_config = ConfigDict(from_attributes=True)
    id: int
    created_at: datetime


class AuthorSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str


# ------------------------------------------------------------------- Books
class BookBase(BaseModel):
    title: str = Field(min_length=1, max_length=200, examples=["The Dispossessed"])
    isbn: str | None = Field(
        default=None,
        pattern=r"^(\d{10}|\d{13})$",
        description="10 or 13 digits, no hyphens.",
        examples=["9780060512750"],
    )
    published_year: int | None = Field(default=None, ge=1000)
    price: float = Field(default=0, ge=0, le=100000, description="Price, 2 decimals.")
    author_id: int = Field(gt=0)

    _strip_title = field_validator("title", mode="before")(_strip)

    @field_validator("published_year")
    @classmethod
    def _year_not_future(cls, v):
        if v is not None and v > date.today().year + 1:
            raise ValueError("published_year cannot be in the far future")
        return v

    @field_validator("price")
    @classmethod
    def _round_price(cls, v):
        return round(v, 2)


class BookCreate(BookBase):
    """Body for POST and PUT (full representation)."""


class BookUpdate(BaseModel):
    """Body for PATCH: every field optional."""

    title: str | None = Field(default=None, min_length=1, max_length=200)
    isbn: str | None = Field(default=None, pattern=r"^(\d{10}|\d{13})$")
    published_year: int | None = Field(default=None, ge=1000)
    price: float | None = Field(default=None, ge=0, le=100000)
    author_id: int | None = Field(default=None, gt=0)

    _strip_title = field_validator("title", mode="before")(_strip)

    @field_validator("published_year")
    @classmethod
    def _year_not_future(cls, v):
        if v is not None and v > date.today().year + 1:
            raise ValueError("published_year cannot be in the far future")
        return v

    @model_validator(mode="after")
    def _required_not_null(self):
        for f in ("title", "price", "author_id"):
            if f in self.model_fields_set and getattr(self, f) is None:
                raise ValueError(f"{f} cannot be null")
        return self


class BookOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    title: str
    isbn: str | None
    published_year: int | None
    price: float
    author: AuthorSummary
    created_at: datetime
    updated_at: datetime


# ------------------------------------------------------------- Pagination
class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    limit: int
    offset: int


# ------------------------------------------------------------------ Errors
class ErrorBody(BaseModel):
    code: str
    message: str
    details: list[dict] | None = None


class ErrorResponse(BaseModel):
    error: ErrorBody
