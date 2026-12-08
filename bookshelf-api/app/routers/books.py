"""CRUD endpoints for /books."""
from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from ..database import get_db
from ..models import Author, Book
from ..schemas import BookCreate, BookOut, BookUpdate, ErrorResponse, Page

router = APIRouter(
    prefix="/books",
    tags=["Books"],
    responses={404: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)

SORT_FIELDS = {
    "title": Book.title,
    "published_year": Book.published_year,
    "price": Book.price,
    "created_at": Book.created_at,
}


def _get_or_404(db: Session, book_id: int) -> Book:
    book = db.get(Book, book_id)
    if book is None:
        raise HTTPException(404, f"Book {book_id} not found")
    return book


def _check_author(db: Session, author_id: int) -> None:
    if db.get(Author, author_id) is None:
        raise HTTPException(422, f"author_id {author_id} does not reference an existing author")


def _check_isbn_free(db: Session, isbn: str | None, exclude_id: int | None = None) -> None:
    if not isbn:
        return
    q = select(Book.id).where(Book.isbn == isbn)
    if exclude_id is not None:
        q = q.where(Book.id != exclude_id)
    if db.scalar(q) is not None:
        raise HTTPException(409, f"A book with ISBN {isbn} already exists")


@router.post(
    "",
    response_model=BookOut,
    status_code=status.HTTP_201_CREATED,
    summary="Create a book",
    responses={409: {"model": ErrorResponse}},
)
def create_book(payload: BookCreate, response: Response, db: Session = Depends(get_db)):
    _check_author(db, payload.author_id)
    _check_isbn_free(db, payload.isbn)
    book = Book(**payload.model_dump())
    db.add(book)
    db.commit()
    db.refresh(book)
    response.headers["Location"] = f"/books/{book.id}"
    return book


@router.get("", response_model=Page[BookOut], summary="List and filter books")
def list_books(
    q: str | None = Query(None, description="Case-insensitive title search"),
    author_id: int | None = Query(None, gt=0),
    min_year: int | None = Query(None, ge=1000),
    max_year: int | None = Query(None, ge=1000),
    max_price: float | None = Query(None, ge=0),
    sort: str = Query(
        "title",
        pattern="^-?(title|published_year|price|created_at)$",
        description="Field name; prefix with '-' for descending.",
    ),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    if min_year and max_year and min_year > max_year:
        raise HTTPException(422, "min_year cannot be greater than max_year")

    stmt = select(Book).options(joinedload(Book.author))
    if q:
        stmt = stmt.where(Book.title.ilike(f"%{q}%"))
    if author_id:
        stmt = stmt.where(Book.author_id == author_id)
    if min_year:
        stmt = stmt.where(Book.published_year >= min_year)
    if max_year:
        stmt = stmt.where(Book.published_year <= max_year)
    if max_price is not None:
        stmt = stmt.where(Book.price <= max_price)

    total = db.scalar(select(func.count()).select_from(
        stmt.order_by(None).options().with_only_columns(Book.id).subquery()
    ))
    col = SORT_FIELDS[sort.lstrip("-")]
    col = col.desc() if sort.startswith("-") else col.asc()
    items = db.scalars(stmt.order_by(col, Book.id).limit(limit).offset(offset)).unique().all()
    return Page(items=items, total=total, limit=limit, offset=offset)


@router.get("/{book_id}", response_model=BookOut, summary="Get one book")
def get_book(book_id: int, db: Session = Depends(get_db)):
    return _get_or_404(db, book_id)


@router.put(
    "/{book_id}",
    response_model=BookOut,
    summary="Replace a book",
    responses={409: {"model": ErrorResponse}},
)
def replace_book(book_id: int, payload: BookCreate, db: Session = Depends(get_db)):
    book = _get_or_404(db, book_id)
    _check_author(db, payload.author_id)
    _check_isbn_free(db, payload.isbn, exclude_id=book_id)
    for k, v in payload.model_dump().items():
        setattr(book, k, v)
    db.commit()
    db.refresh(book)
    return book


@router.patch(
    "/{book_id}",
    response_model=BookOut,
    summary="Partially update a book",
    responses={409: {"model": ErrorResponse}},
)
def update_book(book_id: int, payload: BookUpdate, db: Session = Depends(get_db)):
    book = _get_or_404(db, book_id)
    data = payload.model_dump(exclude_unset=True)
    if "author_id" in data:
        _check_author(db, data["author_id"])
    if "isbn" in data:
        _check_isbn_free(db, data["isbn"], exclude_id=book_id)
    for k, v in data.items():
        setattr(book, k, v)
    db.commit()
    db.refresh(book)
    return book


@router.delete(
    "/{book_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete a book"
)
def delete_book(book_id: int, db: Session = Depends(get_db)):
    book = _get_or_404(db, book_id)
    db.delete(book)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
