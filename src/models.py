"""Модели данных парсера."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ListingItem:
    """Книга со страницы каталога (листинг): данных детали ещё нет."""

    title: str
    price: float
    currency: str
    rating: int
    availability: str
    in_stock: bool
    url: str


@dataclass(frozen=True, slots=True)
class Book:
    """Полная запись книги после обогащения страницей товара."""

    title: str
    category: str
    price: float
    currency: str
    rating: int
    availability: str
    in_stock: bool
    in_stock_count: int | None
    url: str
