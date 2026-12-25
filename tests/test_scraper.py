"""Тесты обхода каталога на замоканном HTTP."""

from __future__ import annotations

import httpx
import pytest

from src.http_client import PoliteClient
from src.scraper import BASE_URL, CategoryNotFoundError, resolve_category, scrape
from tests.conftest import load_fixture

LAST_PAGE = """
<html><body><ol>
<article class="product_pod">
<p class="star-rating Five"></p>
<h3><a href="last-book_1/index.html" title="Last Book">Last...</a></h3>
<div class="product_price"><p class="price_color">£10.00</p>
<p class="instock availability">In stock</p></div>
</article></ol>
<ul class="pager"><li class="current">Page 3 of 3</li></ul>
</body></html>
"""

DETAIL = """
<ul class="breadcrumb"><li><a href="#">Home</a></li><li><a href="#">Books</a></li>
<li><a href="#">Travel</a></li><li class="active">Last Book</li></ul>
<div class="product_main"><p class="instock availability">In stock (5 available)</p></div>
"""


def site_handler(overrides: dict[str, object] | None = None):
    pages = {
        "/": load_fixture("home.html"),
        "/index.html": load_fixture("home.html"),
        "/catalogue/page-2.html": load_fixture("page2.html"),
        "/catalogue/page-3.html": LAST_PAGE,
        "/catalogue/category/books/travel_2/index.html": load_fixture("category_travel.html"),
    }
    overrides = overrides or {}

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path in overrides:
            value = overrides[path]
            if isinstance(value, int):
                return httpx.Response(value)
        if path in pages:
            return httpx.Response(200, text=pages[path])
        if path.startswith("/catalogue/") and path.endswith(".html"):
            if "detail_status" in overrides:
                return httpx.Response(int(overrides["detail_status"]))  # type: ignore[call-overload]
            if path.endswith("a-light-in-the-attic_1000/index.html"):
                return httpx.Response(200, text=load_fixture("detail_light_in_the_attic.html"))
            return httpx.Response(200, text=DETAIL)
        return httpx.Response(404)

    return handler


def client_for(handler) -> PoliteClient:
    return PoliteClient(transport=httpx.MockTransport(handler), delay=0, sleep=lambda s: None)


def test_scrape_multiple_pages_with_details() -> None:
    with client_for(site_handler()) as client:
        result = scrape(client, max_pages=3)
    assert result.pages_visited == 3
    assert len(result.books) == 41
    first = result.books[0]
    assert first.category == "Poetry"
    assert first.in_stock_count == 22
    assert first.availability == "In stock (22 available)"
    last = result.books[-1]
    assert last.title == "Last Book"
    assert last.category == "Travel"
    assert last.in_stock_count == 5


def test_scrape_stops_at_last_page_when_all() -> None:
    with client_for(site_handler()) as client:
        result = scrape(client, max_pages=None)
    assert result.pages_visited == 3
    assert len(result.books) == 41
    assert len({b.url for b in result.books}) == 41


def test_scrape_category() -> None:
    with client_for(site_handler()) as client:
        result = scrape(client, max_pages=5, category="travel")
    assert len(result.books) == 11
    assert result.pages_visited == 1
    assert {b.category for b in result.books} == {"Travel"}


def test_unknown_category() -> None:
    with client_for(site_handler()) as client, pytest.raises(CategoryNotFoundError):
        scrape(client, category="Cooking")


def test_resolve_category_normalization() -> None:
    cats = {"Science Fiction": BASE_URL + "sf", "Travel": BASE_URL + "tr"}
    assert resolve_category(cats, "science-fiction")[0] == "Science Fiction"
    assert resolve_category(cats, " TRAVEL ")[1] == BASE_URL + "tr"


def test_no_details_mode() -> None:
    with client_for(site_handler()) as client:
        result = scrape(client, max_pages=1, with_details=False)
        assert client.requests_made == 1
    assert len(result.books) == 20
    assert all(b.in_stock_count is None for b in result.books)


def test_detail_failure_keeps_listing_data() -> None:
    with client_for(site_handler({"detail_status": 404})) as client:
        result = scrape(client, max_pages=1)
    assert len(result.books) == 20
    assert result.detail_errors == 20
    assert all(b.category == "Unknown" and b.in_stock for b in result.books)
