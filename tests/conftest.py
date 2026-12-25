"""Общие фикстуры: локальные HTML-снимки страниц books.toscrape.com."""

from __future__ import annotations

from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"


def load_fixture(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


@pytest.fixture
def home_html() -> str:
    return load_fixture("home.html")


@pytest.fixture
def page2_html() -> str:
    return load_fixture("page2.html")


@pytest.fixture
def category_html() -> str:
    return load_fixture("category_travel.html")


@pytest.fixture
def detail_html() -> str:
    return load_fixture("detail_light_in_the_attic.html")
