"""Тесты Excel-экспорта: листы, оформление, форматы, защита от formula injection."""

from __future__ import annotations

from pathlib import Path

import pytest
from openpyxl import load_workbook

from src.excel_export import (
    CATALOG_SHEET,
    HEADERS,
    PRICE_FORMAT,
    SUMMARY_SHEET,
    export_books,
    sanitize_cell,
)
from src.models import Book


def book(**overrides: object) -> Book:
    data: dict[str, object] = {
        "title": "Book",
        "category": "Travel",
        "price": 10.0,
        "currency": "GBP",
        "rating": 3,
        "availability": "In stock (5 available)",
        "in_stock": True,
        "in_stock_count": 5,
        "url": "https://books.toscrape.com/catalogue/book_1/index.html",
    }
    data.update(overrides)
    return Book(**data)  # type: ignore[arg-type]


BOOKS = [
    book(title="Alpha", category="Travel", price=10.0, rating=5, in_stock_count=5),
    book(title="Beta", category="Travel", price=20.0, rating=3, in_stock_count=2),
    book(
        title="Gamma",
        category="Poetry",
        price=30.0,
        rating=1,
        in_stock=False,
        in_stock_count=0,
        availability="Out of stock",
    ),
]


@pytest.fixture
def workbook(tmp_path: Path):
    path = export_books(BOOKS, tmp_path / "out.xlsx")
    return load_workbook(path)


def test_sheets(workbook) -> None:
    assert workbook.sheetnames == [CATALOG_SHEET, SUMMARY_SHEET]


def test_catalog_header_and_rows(workbook) -> None:
    ws = workbook[CATALOG_SHEET]
    assert [c.value for c in ws[1]] == HEADERS
    assert ws.max_row == 4
    assert ws.max_column == len(HEADERS)
    assert [ws.cell(row=r, column=2).value for r in range(2, 5)] == ["Alpha", "Beta", "Gamma"]
    assert ws.cell(row=4, column=9).value == "Нет"
    assert ws.cell(row=2, column=9).value == "Да"
    assert ws.cell(row=2, column=8).value == 5


def test_catalog_styling(workbook) -> None:
    ws = workbook[CATALOG_SHEET]
    for cell in ws[1]:
        assert cell.font.bold is True
        assert cell.font.color.rgb.endswith("FFFFFF")
        assert cell.fill.fgColor.rgb.endswith("1F3864")
        assert cell.alignment.horizontal == "center"
    assert ws.freeze_panes == "A2"
    assert ws.auto_filter.ref == "A1:J4"
    # зебра: чётная строка данных (3) закрашена, нечётная (2) — нет
    assert ws.cell(row=3, column=2).fill.fgColor.rgb.endswith("EEF3FA")
    assert ws.cell(row=2, column=2).fill.fgColor.rgb not in ("FFEEF3FA", "00EEF3FA")


def test_number_formats_and_hyperlinks(workbook) -> None:
    ws = workbook[CATALOG_SHEET]
    assert ws["D2"].number_format == PRICE_FORMAT
    assert "★" in ws["F2"].number_format
    assert ws["J2"].hyperlink is not None
    assert ws["J2"].hyperlink.target == BOOKS[0].url
    assert ws["J2"].value == BOOKS[0].url


def test_column_widths(workbook) -> None:
    ws = workbook[CATALOG_SHEET]
    widths = {k: v.width for k, v in ws.column_dimensions.items()}
    assert widths["B"] >= 20
    assert widths["J"] <= 80
    assert all(w > 0 for w in widths.values())


def test_summary_kpis(workbook) -> None:
    ws = workbook[SUMMARY_SHEET]
    kpis = {ws.cell(row=r, column=1).value: ws.cell(row=r, column=2).value for r in range(4, 12)}
    assert kpis["Всего книг"] == 3
    assert kpis["Средняя цена"] == 20.0
    assert kpis["Минимальная цена"] == 10.0
    assert kpis["Максимальная цена"] == 30.0
    assert kpis["Книг в наличии"] == 2
    assert kpis["Экземпляров на складе"] == 7
    assert kpis["Средний рейтинг"] == 3.0
    assert kpis["Категорий"] == 2
    assert ws["B5"].number_format == PRICE_FORMAT


def test_summary_category_breakdown(workbook) -> None:
    ws = workbook[SUMMARY_SHEET]
    rows = list(ws.iter_rows(values_only=True))
    header_idx = next(i for i, r in enumerate(rows) if r[0] == "Категория")
    assert rows[header_idx][:6] == (
        "Категория",
        "Книг",
        "Средняя цена",
        "Мин. цена",
        "Макс. цена",
        "Средний рейтинг",
    )
    table = {r[0]: r[1:6] for r in rows[header_idx + 1 :]}
    assert table["Travel"] == (2, 15.0, 10.0, 20.0, 4.0)
    assert table["Poetry"] == (1, 30.0, 30.0, 30.0, 1.0)
    assert table["Итого"] == (3, 20.0, 10.0, 30.0, 3.0)
    header_cell = ws.cell(row=header_idx + 1, column=1)
    assert header_cell.font.bold and header_cell.fill.fgColor.rgb.endswith("1F3864")


@pytest.mark.parametrize("prefix", ["=", "+", "-", "@", "\t", "\r"])
def test_sanitize_prefixes(prefix: str) -> None:
    assert sanitize_cell(prefix + "cmd|' /C calc'!A0") == "'" + prefix + "cmd|' /C calc'!A0"


@pytest.mark.parametrize("value", ["Normal title", "", "A=B", 5, 1.5, None])
def test_sanitize_keeps_safe_values(value: object) -> None:
    assert sanitize_cell(value) == value


def test_formula_injection_in_workbook(tmp_path: Path) -> None:
    evil = [
        book(title='=HYPERLINK("http://evil","x")', category="+SUM(1,2)", url="javascript:alert(1)"),
        book(title="@cmd", category="-2+3"),
    ]
    wb = load_workbook(export_books(evil, tmp_path / "evil.xlsx"))
    ws = wb[CATALOG_SHEET]
    assert ws["B2"].value.startswith("'=") and ws["B2"].data_type == "s"
    assert ws["C2"].value == "'+SUM(1,2)"
    assert ws["J2"].value == "javascript:alert(1)" or ws["J2"].value.startswith("'")
    assert ws["J2"].hyperlink is None
    assert ws["B3"].value == "'@cmd"
    assert ws["C3"].value == "'-2+3"
    summary = wb[SUMMARY_SHEET]
    cats = [c.value for c in summary["A"] if isinstance(c.value, str)]
    assert "'+SUM(1,2)" in cats and "'-2+3" in cats


def test_empty_export(tmp_path: Path) -> None:
    wb = load_workbook(export_books([], tmp_path / "empty.xlsx"))
    ws = wb[CATALOG_SHEET]
    assert ws.max_row == 1
    assert ws.auto_filter.ref == "A1:J1"
    assert wb[SUMMARY_SHEET]["B4"].value == 0


def test_creates_parent_directory(tmp_path: Path) -> None:
    path = export_books(BOOKS, tmp_path / "nested" / "dir" / "out.xlsx")
    assert path.exists()
