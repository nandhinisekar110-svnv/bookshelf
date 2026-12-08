"""CRUD endpoints for /authors."""
from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Author, Book
from ..schemas import (
    AuthorCreate,
    AuthorOut,
    AuthorUpdate,
    ErrorResponse,
    Page,
)

router = APIRouter(
    prefix="/authors",
    tags=["Authors"],
    responses={404: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)


def _get_or_404(db: Session, author_id: int) -> Author:
    author = db.get(Author, author_id)
    if author is None:
        raise HTTPException(404, f"Author {author_id} not found")
    return author


def _ensure_name_free(db: Session, name: str, exclude_id: int | None = None) -> None:
    q = select(Author.id).where(func.lower(Author.name) == name.lower())
    if exclude_id is not None:
        q = q.where(Author.id != exclude_id)
    if db.scalar(q) is not None:
        raise HTTPException(409, f"An author named '{name}' already exists")


@router.post(
    "",
    response_model=AuthorOut,
    status_code=status.HTTP_201_CREATED,
    summary="Create an author",
    responses={409: {"model": ErrorResponse}},
)
def create_author(payload: AuthorCreate, response: Response, db: Session = Depends(get_db)):
    _ensure_name_free(db, payload.name)
    author = Author(**payload.model_dump())
    db.add(author)
    db.commit()
    db.refresh(author)
    response.headers["Location"] = f"/authors/{author.id}"
    return author


@router.get("", response_model=Page[AuthorOut], summary="List authors")
def list_authors(
    q: str | None = Query(None, description="Case-insensitive name search"),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    stmt = select(Author)
    if q:
        stmt = stmt.where(Author.name.ilike(f"%{q}%"))
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    items = db.scalars(stmt.order_by(Author.name).limit(limit).offset(offset)).all()
    return Page(items=items, total=total, limit=limit, offset=offset)


@router.get("/{author_id}", response_model=AuthorOut, summary="Get one author")
def get_author(author_id: int, db: Session = Depends(get_db)):
    return _get_or_404(db, author_id)


@router.put(
    "/{author_id}",
    response_model=AuthorOut,
    summary="Replace an author",
    responses={409: {"model": ErrorResponse}},
)
def replace_author(author_id: int, payload: AuthorCreate, db: Session = Depends(get_db)):
    author = _get_or_404(db, author_id)
    _ensure_name_free(db, payload.name, exclude_id=author_id)
    for k, v in payload.model_dump().items():
        setattr(author, k, v)
    db.commit()
    db.refresh(author)
    return author


@router.patch(
    "/{author_id}",
    response_model=AuthorOut,
    summary="Partially update an author",
    responses={409: {"model": ErrorResponse}},
)
def update_author(author_id: int, payload: AuthorUpdate, db: Session = Depends(get_db)):
    author = _get_or_404(db, author_id)
    data = payload.model_dump(exclude_unset=True)
    if "name" in data:
        _ensure_name_free(db, data["name"], exclude_id=author_id)
    for k, v in data.items():
        setattr(author, k, v)
    db.commit()
    db.refresh(author)
    return author


@router.delete(
    "/{author_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete an author",
    responses={409: {"model": ErrorResponse}},
)
def delete_author(author_id: int, db: Session = Depends(get_db)):
    author = _get_or_404(db, author_id)
    book_count = db.scalar(select(func.count()).where(Book.author_id == author_id))
    if book_count:
        raise HTTPException(
            409, f"Author has {book_count} book(s); delete or reassign them first"
        )
    db.delete(author)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
