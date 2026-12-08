"""Streamlit demo UI for the Bookshelf API.

Modes
-----
* Default: runs the FastAPI app in-process (single deploy on Streamlit Cloud).
* Remote:  set API_URL (env var or Streamlit secret) to use a hosted API,
           e.g. API_URL = "https://bookshelf-api.onrender.com"
"""
import os

import httpx
import pandas as pd
import streamlit as st

st.set_page_config(page_title="Bookshelf API Demo", page_icon="📚", layout="wide")


# ------------------------------------------------------------------ client
def _api_url() -> str | None:
    url = os.getenv("API_URL")
    if url:
        return url
    try:
        return st.secrets.get("API_URL")
    except Exception:  # no secrets file
        return None


@st.cache_resource
def get_client():
    url = _api_url()
    if url:
        return httpx.Client(base_url=url.rstrip("/"), timeout=15), f"Remote API: {url}"
    from fastapi.testclient import TestClient

    from app.database import Base, engine
    from app.main import app

    Base.metadata.create_all(bind=engine)
    return TestClient(app), "In-process FastAPI app (SQLite)"


client, mode = get_client()


def call(method: str, path: str, **kw):
    """Return (ok, data). Errors are normalised to the API's error object."""
    try:
        r = client.request(method, path, **kw)
    except Exception as exc:  # network problems
        return False, {"message": f"Could not reach API: {exc}"}
    if r.status_code == 204:
        return True, None
    data = r.json()
    return r.is_success, (data if r.is_success else data.get("error", data))


def show_error(err: dict):
    st.error(f"{err.get('message', 'Request failed')}")
    for d in err.get("details") or []:
        st.caption(f"• **{d['field']}**: {d['message']}")


def flash(msg: str):
    st.session_state["flash"] = msg
    st.rerun()


if "flash" in st.session_state:
    st.success(st.session_state.pop("flash"))


def fetch_all(path: str, **params):
    ok, data = call("GET", path, params={"limit": 100, **params})
    if not ok:
        show_error(data)
        return [], 0
    return data["items"], data["total"]


# ------------------------------------------------------------------- layout
st.title("📚 Bookshelf API")
st.caption(f"{mode}  ·  Full CRUD for Authors and Books")

with st.sidebar:
    st.header("About")
    st.write(
        "A demo front-end for the Bookshelf REST API "
        "(FastAPI + SQLAlchemy + SQLite)."
    )
    ok, health = call("GET", "/health")
    st.metric("API health", health["status"] if ok else "down")
    if _api_url():
        st.markdown(f"[Swagger docs]({_api_url().rstrip('/')}/docs)")
    st.caption("Validation rules: ISBN = 10 or 13 digits, unique author names, "
               "price ≥ 0.")

tab_authors, tab_books, tab_raw = st.tabs(["👤 Authors", "📖 Books", "🔧 API explorer"])

# ------------------------------------------------------------------ AUTHORS
with tab_authors:
    authors, total = fetch_all("/authors")
    left, right = st.columns([3, 2])

    with left:
        st.subheader(f"Authors ({total})")
        if authors:
            st.dataframe(
                pd.DataFrame(authors)[["id", "name", "bio", "created_at"]],
                hide_index=True,
                width="stretch",
            )
        else:
            st.info("No authors yet. Add one on the right.")

    with right:
        st.subheader("Create author")
        with st.form("create_author", clear_on_submit=True):
            name = st.text_input("Name *")
            bio = st.text_area("Bio")
            if st.form_submit_button("Create", type="primary"):
                ok, data = call("POST", "/authors", json={"name": name, "bio": bio or None})
                flash(f"Created author #{data['id']}") if ok else show_error(data)

    if authors:
        st.divider()
        st.subheader("Edit / delete author")
        sel = st.selectbox(
            "Choose author", authors, format_func=lambda a: f"#{a['id']} · {a['name']}",
            key="sel_author",
        )
        c1, c2 = st.columns(2)
        new_name = c1.text_input("Name", sel["name"], key=f"an_{sel['id']}")
        new_bio = c2.text_area("Bio", sel["bio"] or "", key=f"ab_{sel['id']}")
        b1, b2, _ = st.columns([1, 1, 4])
        if b1.button("Save changes", key="save_author"):
            ok, data = call("PATCH", f"/authors/{sel['id']}",
                            json={"name": new_name, "bio": new_bio or None})
            flash("Author updated") if ok else show_error(data)
        if b2.button("Delete", key="del_author"):
            ok, data = call("DELETE", f"/authors/{sel['id']}")
            flash("Author deleted") if ok else show_error(data)

# -------------------------------------------------------------------- BOOKS
with tab_books:
    authors, _ = fetch_all("/authors")
    author_label = {a["id"]: a["name"] for a in authors}

    f1, f2, f3 = st.columns([2, 2, 2])
    q = f1.text_input("Search title")
    author_filter = f2.selectbox(
        "Author", [None] + [a["id"] for a in authors],
        format_func=lambda i: "All authors" if i is None else author_label[i],
    )
    sort = f3.selectbox(
        "Sort by", ["title", "-title", "price", "-price", "published_year",
                    "-published_year", "-created_at"],
    )
    params = {"sort": sort}
    if q:
        params["q"] = q
    if author_filter:
        params["author_id"] = author_filter
    books, btotal = fetch_all("/books", **params)

    left, right = st.columns([3, 2])
    with left:
        st.subheader(f"Books ({btotal})")
        if books:
            df = pd.DataFrame(
                [{"id": b["id"], "title": b["title"], "author": b["author"]["name"],
                  "isbn": b["isbn"], "year": b["published_year"], "price": b["price"]}
                 for b in books]
            )
            st.dataframe(df, hide_index=True, width="stretch")
        else:
            st.info("No books match.")

    with right:
        st.subheader("Create book")
        if not authors:
            st.warning("Create an author first.")
        else:
            with st.form("create_book", clear_on_submit=True):
                aid = st.selectbox("Author *", list(author_label),
                                   format_func=author_label.get)
                title = st.text_input("Title *")
                isbn = st.text_input("ISBN (10 or 13 digits)")
                year = st.number_input("Published year (0 = unknown)", 0, 3000, 0)
                price = st.number_input("Price", 0.0, 100000.0, 0.0, step=0.5)
                if st.form_submit_button("Create", type="primary"):
                    body = {"title": title, "author_id": aid, "price": price,
                            "isbn": isbn or None, "published_year": year or None}
                    ok, data = call("POST", "/books", json=body)
                    flash(f"Created book #{data['id']}") if ok else show_error(data)

    if books:
        st.divider()
        st.subheader("Edit / delete book")
        sel = st.selectbox("Choose book", books,
                           format_func=lambda b: f"#{b['id']} · {b['title']}", key="sel_book")
        e1, e2, e3, e4 = st.columns(4)
        t = e1.text_input("Title", sel["title"], key=f"bt_{sel['id']}")
        i = e2.text_input("ISBN", sel["isbn"] or "", key=f"bi_{sel['id']}")
        y = e3.number_input("Year (0 = none)", 0, 3000, sel["published_year"] or 0,
                            key=f"by_{sel['id']}")
        p = e4.number_input("Price", 0.0, 100000.0, float(sel["price"]), step=0.5,
                            key=f"bp_{sel['id']}")
        b1, b2, _ = st.columns([1, 1, 4])
        if b1.button("Save changes", key="save_book"):
            ok, data = call("PATCH", f"/books/{sel['id']}",
                            json={"title": t, "isbn": i or None,
                                  "published_year": y or None, "price": p})
            flash("Book updated") if ok else show_error(data)
        if b2.button("Delete", key="del_book"):
            ok, data = call("DELETE", f"/books/{sel['id']}")
            flash("Book deleted") if ok else show_error(data)

# ------------------------------------------------------------- API EXPLORER
with tab_raw:
    st.subheader("Send a raw request")
    c1, c2 = st.columns([1, 4])
    method = c1.selectbox("Method", ["GET", "POST", "PUT", "PATCH", "DELETE"])
    path = c2.text_input("Path", "/books?sort=-price&limit=5")
    body_txt = st.text_area("JSON body (for POST/PUT/PATCH)", '{"name": "Test Author"}')
    if st.button("Send"):
        import json

        kwargs = {}
        if method in {"POST", "PUT", "PATCH"}:
            try:
                kwargs["json"] = json.loads(body_txt)
            except json.JSONDecodeError as exc:
                st.error(f"Invalid JSON: {exc}")
                st.stop()
        r = client.request(method, path, **kwargs)
        st.write(f"**Status:** {r.status_code}")
        st.code(r.text or "(empty body)", language="json")
