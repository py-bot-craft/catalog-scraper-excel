"""Обход каталога books.toscrape.com и сбор данных о книгах."""

from __future__ import annotations

import logging
from dataclasses import dataclass

from src.http_client import FetchError, PoliteClient
from src.models import Book, ListingItem
from src.parsing import (
    parse_categories,
    parse_detail_page,
    parse_listing_page,
    parse_next_page_url,
)

logger = logging.getLogger(__name__)

BASE_URL = "https://books.toscrape.com/"


class CategoryNotFoundError(ValueError):
    """Запрошенной категории нет на сайте."""


@dataclass(slots=True)
class ScrapeResult:
    books: list[Book]
    pages_visited: int
    detail_errors: int


def resolve_category(categories: dict[str, str], wanted: str) -> tuple[str, str]:
    """Ищет категорию без учёта регистра и дефисов/пробелов."""

    def key(value: str) -> str:
        return " ".join(value.replace("-", " ").replace("_", " ").lower().split())

    target = key(wanted)
    for name, url in categories.items():
        if key(name) == target:
            return name, url
    available = ", ".join(sorted(categories))
    raise CategoryNotFoundError(f"Категория {wanted!r} не найдена. Доступны: {available}")


def _enrich(client: PoliteClient, item: ListingItem, fallback_category: str) -> tuple[Book, bool]:
    category = fallback_category
    availability = item.availability
    in_stock = item.in_stock
    count: int | None = None
    failed = False
    try:
        detail = parse_detail_page(client.get_html(item.url))
        category = str(detail["category"]) or fallback_category
        if detail["availability"]:
            availability = str(detail["availability"])
            in_stock = bool(detail["in_stock"])
        raw_count = detail["in_stock_count"]
        count = raw_count if isinstance(raw_count, int) else None
    except FetchError as exc:
        failed = True
        logger.warning("Не удалось открыть страницу книги %s: %s", item.url, exc)
    book = Book(
        title=item.title,
        category=category or "Unknown",
        price=item.price,
        currency=item.currency,
        rating=item.rating,
        availability=availability,
        in_stock=in_stock,
        in_stock_count=count,
        url=item.url,
    )
    return book, failed


def scrape(
    client: PoliteClient,
    *,
    max_pages: int | None = 5,
    category: str | None = None,
    base_url: str = BASE_URL,
    with_details: bool = True,
) -> ScrapeResult:
    """Собирает книги каталога (или одной категории), не более ``max_pages`` страниц."""
    home_html = client.get_html(base_url)
    fallback_category = ""
    if category:
        categories = parse_categories(home_html, base_url)
        fallback_category, start_url = resolve_category(categories, category)
    else:
        start_url = base_url

    books: list[Book] = []
    seen: set[str] = set()
    pages = 0
    detail_errors = 0
    page_url: str | None = start_url
    while page_url and (max_pages is None or pages < max_pages):
        html = home_html if page_url == base_url else client.get_html(page_url)
        pages += 1
        for item in parse_listing_page(html, page_url):
            if item.url in seen:
                continue
            seen.add(item.url)
            if with_details:
                book, failed = _enrich(client, item, fallback_category)
                detail_errors += int(failed)
            else:
                book = Book(
                    title=item.title,
                    category=fallback_category or "Unknown",
                    price=item.price,
                    currency=item.currency,
                    rating=item.rating,
                    availability=item.availability,
                    in_stock=item.in_stock,
                    in_stock_count=None,
                    url=item.url,
                )
            books.append(book)
        page_url = parse_next_page_url(html, page_url)
    return ScrapeResult(books=books, pages_visited=pages, detail_errors=detail_errors)
