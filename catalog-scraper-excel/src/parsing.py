"""Разбор HTML страниц books.toscrape.com (без сетевых вызовов)."""

from __future__ import annotations

import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup, Tag

from src.models import ListingItem

RATING_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5}
_PRICE_RE = re.compile(r"([£$€]?)\s*(\d+(?:[.,]\d+)?)")
_CURRENCY_CODES = {"£": "GBP", "$": "USD", "€": "EUR"}
_STOCK_COUNT_RE = re.compile(r"\((\d+)\s+available\)", re.IGNORECASE)


def make_soup(html: str) -> BeautifulSoup:
    """Безопасный разбор HTML стандартным парсером Python."""
    return BeautifulSoup(html, "html.parser")


def parse_rating(classes: list[str] | None) -> int:
    """`["star-rating", "Three"]` -> `3`; неизвестное значение -> `0`."""
    for cls in classes or []:
        value = RATING_WORDS.get(cls.strip().lower())
        if value is not None:
            return value
    return 0


def parse_price(text: str) -> tuple[float, str]:
    """`"£51.77"` -> `(51.77, "GBP")`. Бросает `ValueError` при мусоре."""
    cleaned = text.replace("\xa0", " ").strip()
    match = _PRICE_RE.search(cleaned)
    if not match:
        raise ValueError(f"Не удалось разобрать цену: {text!r}")
    symbol, number = match.groups()
    return float(number.replace(",", ".")), _CURRENCY_CODES.get(symbol, "GBP")


def parse_stock_count(text: str) -> int | None:
    """`"In stock (22 available)"` -> `22`; без числа -> `None`."""
    match = _STOCK_COUNT_RE.search(text)
    return int(match.group(1)) if match else None


def is_in_stock(text: str) -> bool:
    """`True`, если текст наличия говорит «In stock»."""
    return "in stock" in text.lower()


def _normalize_space(text: str) -> str:
    return " ".join(text.replace("\xa0", " ").split())


def parse_listing_page(html: str, page_url: str) -> list[ListingItem]:
    """Разбирает страницу каталога/категории в список книг листинга."""
    soup = make_soup(html)
    items: list[ListingItem] = []
    for pod in soup.select("article.product_pod"):
        link = pod.select_one("h3 a")
        if link is None:
            continue
        title = str(link.get("title") or link.get_text(strip=True)).strip()
        href = str(link.get("href") or "")
        price_tag = pod.select_one("p.price_color")
        try:
            price, currency = parse_price(price_tag.get_text() if price_tag else "")
        except ValueError:
            price, currency = 0.0, "GBP"
        rating_tag = pod.select_one("p.star-rating")
        classes = rating_tag.get("class") if isinstance(rating_tag, Tag) else None
        rating = parse_rating(list(classes) if isinstance(classes, list) else None)
        avail_tag = pod.select_one("p.availability")
        availability = _normalize_space(avail_tag.get_text()) if avail_tag else ""
        items.append(
            ListingItem(
                title=title,
                price=price,
                currency=currency,
                rating=rating,
                availability=availability,
                in_stock=is_in_stock(availability),
                url=urljoin(page_url, href),
            )
        )
    return items


def parse_next_page_url(html: str, page_url: str) -> str | None:
    """Абсолютный URL следующей страницы пагинации или `None`."""
    link = make_soup(html).select_one("ul.pager li.next a")
    if link is None or not link.get("href"):
        return None
    return urljoin(page_url, str(link["href"]))


def parse_categories(html: str, page_url: str) -> dict[str, str]:
    """Словарь `{название категории: абсолютный URL}` из бокового меню."""
    result: dict[str, str] = {}
    for link in make_soup(html).select("div.side_categories ul li ul li a"):
        name = _normalize_space(link.get_text())
        href = str(link.get("href") or "")
        if name and href:
            result[name] = urljoin(page_url, href)
    return result


def parse_detail_page(html: str) -> dict[str, object]:
    """Данные со страницы товара: категория, наличие, количество на складе."""
    soup = make_soup(html)
    crumbs = [_normalize_space(a.get_text()) for a in soup.select("ul.breadcrumb li a")]
    # Home > Books > <Категория>
    category = crumbs[2] if len(crumbs) >= 3 else (crumbs[-1] if len(crumbs) > 1 else "")
    avail_tag = soup.select_one("div.product_main p.availability") or soup.select_one(
        "p.availability"
    )
    availability = _normalize_space(avail_tag.get_text()) if avail_tag else ""
    return {
        "category": category,
        "availability": availability,
        "in_stock": is_in_stock(availability),
        "in_stock_count": parse_stock_count(availability),
    }
