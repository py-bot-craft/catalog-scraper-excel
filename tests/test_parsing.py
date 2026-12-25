"""Тесты разбора HTML и отдельных полей."""

from __future__ import annotations

import pytest

from src.parsing import (
    is_in_stock,
    parse_categories,
    parse_detail_page,
    parse_listing_page,
    parse_next_page_url,
    parse_price,
    parse_rating,
    parse_stock_count,
)

BASE = "https://books.toscrape.com/"


def test_catalog_page_has_20_books(home_html: str) -> None:
    items = parse_listing_page(home_html, BASE)
    assert len(items) == 20
    first = items[0]
    assert first.title == "A Light in the Attic"
    assert first.price == 51.77
    assert first.currency == "GBP"
    assert first.rating == 3
    assert first.in_stock is True
    assert first.availability == "In stock"
    assert first.url == BASE + "catalogue/a-light-in-the-attic_1000/index.html"


def test_catalog_urls_are_absolute_and_unique(home_html: str) -> None:
    items = parse_listing_page(home_html, BASE)
    urls = [i.url for i in items]
    assert all(u.startswith(BASE + "catalogue/") for u in urls)
    assert len(set(urls)) == len(urls)
    assert all(1 <= i.rating <= 5 for i in items)
    assert all(i.price > 0 for i in items)


def test_second_page_relative_links(page2_html: str) -> None:
    page_url = BASE + "catalogue/page-2.html"
    items = parse_listing_page(page2_html, page_url)
    assert len(items) == 20
    assert all("/catalogue/" in i.url and "../" not in i.url for i in items)
    assert parse_next_page_url(page2_html, page_url) == BASE + "catalogue/page-3.html"


def test_next_page_from_home(home_html: str) -> None:
    assert parse_next_page_url(home_html, BASE) == BASE + "catalogue/page-2.html"


def test_no_next_page() -> None:
    html = '<ul class="pager"><li class="current">Page 1 of 1</li></ul>'
    assert parse_next_page_url(html, BASE) is None


def test_category_page(category_html: str) -> None:
    page_url = BASE + "catalogue/category/books/travel_2/index.html"
    items = parse_listing_page(category_html, page_url)
    assert len(items) == 11
    assert all(i.url.startswith(BASE + "catalogue/") for i in items)
    assert all("../../../" not in i.url for i in items)
    assert parse_next_page_url(category_html, page_url) is None


def test_categories_menu(home_html: str) -> None:
    cats = parse_categories(home_html, BASE)
    assert len(cats) == 50
    assert cats["Travel"] == BASE + "catalogue/category/books/travel_2/index.html"
    assert "Books" not in cats
    assert "Science Fiction" in cats


def test_detail_page(detail_html: str) -> None:
    detail = parse_detail_page(detail_html)
    assert detail == {
        "category": "Poetry",
        "availability": "In stock (22 available)",
        "in_stock": True,
        "in_stock_count": 22,
    }


@pytest.mark.parametrize(
    ("classes", "expected"),
    [
        (["star-rating", "One"], 1),
        (["star-rating", "Two"], 2),
        (["star-rating", "Three"], 3),
        (["star-rating", "Four"], 4),
        (["star-rating", "Five"], 5),
        (["star-rating", "five"], 5),
        (["star-rating"], 0),
        ([], 0),
        (None, 0),
    ],
)
def test_parse_rating(classes: list[str] | None, expected: int) -> None:
    assert parse_rating(classes) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("£51.77", (51.77, "GBP")),
        ("£0.99", (0.99, "GBP")),
        (" £12.00 ", (12.0, "GBP")),
        ("$10.00", (10.0, "USD")),
        ("€7.50", (7.5, "EUR")),
        ("15.20", (15.2, "GBP")),
    ],
)
def test_parse_price(text: str, expected: tuple[float, str]) -> None:
    assert parse_price(text) == expected


@pytest.mark.parametrize("text", ["", "free", "£", "abc"])
def test_parse_price_invalid(text: str) -> None:
    with pytest.raises(ValueError):
        parse_price(text)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("In stock (22 available)", 22),
        ("In stock (1 available)", 1),
        ("in stock (0 available)", 0),
        ("In stock", None),
        ("Out of stock", None),
        ("", None),
    ],
)
def test_parse_stock_count(text: str, expected: int | None) -> None:
    assert parse_stock_count(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [("In stock", True), ("In stock (3 available)", True), ("Out of stock", False), ("", False)],
)
def test_is_in_stock(text: str, expected: bool) -> None:
    assert is_in_stock(text) is expected


def test_broken_listing_is_skipped_gracefully() -> None:
    html = '<article class="product_pod"><p>нет ссылки</p></article>'
    assert parse_listing_page(html, BASE) == []


def test_listing_with_bad_price_defaults_to_zero() -> None:
    html = (
        '<article class="product_pod"><h3><a href="x.html" title="X">X</a></h3>'
        '<p class="price_color">n/a</p></article>'
    )
    (item,) = parse_listing_page(html, BASE)
    assert item.price == 0.0
    assert item.url == BASE + "x.html"
