"""Экспорт собранных книг в оформленный .xlsx (openpyxl)."""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from src.models import Book

CATALOG_SHEET = "Каталог книг"
SUMMARY_SHEET = "Сводная статистика"

NAVY = "1F3864"
ZEBRA = "EEF3FA"
LIGHT = "D9E1F2"
PRICE_FORMAT = "£#,##0.00"
RATING_FORMAT = '0" ★"'

FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")

HEADERS = [
    "№",
    "Название",
    "Категория",
    "Цена",
    "Валюта",
    "Рейтинг",
    "Наличие",
    "Кол-во на складе",
    "В наличии",
    "Ссылка",
]
MIN_WIDTHS = [5, 20, 14, 10, 8, 9, 12, 12, 10, 20]
MAX_WIDTHS = [8, 60, 24, 14, 10, 12, 28, 18, 12, 80]

_thin = Side(style="thin", color="BFBFBF")
BORDER = Border(left=_thin, right=_thin, top=_thin, bottom=_thin)
HEADER_FONT = Font(bold=True, color="FFFFFF")
HEADER_FILL = PatternFill("solid", fgColor=NAVY)
HEADER_ALIGN = Alignment(horizontal="center", vertical="center", wrap_text=True)
LINK_FONT = Font(color="0563C1", underline="single")


def sanitize_cell(value: object) -> object:
    """Защита от formula injection: опасный первый символ (в т.ч. после пробелов/переносов) экранируется апострофом."""
    if isinstance(value, str) and (
        value.startswith(("=", "+", "-", "@", "\t", "\r", "\n"))
        or value.lstrip(" \t\r\n").startswith(("=", "+", "-", "@"))
    ):
        return "'" + value
    return value


def _style_header(ws: Worksheet, row: int, columns: int) -> None:
    for col in range(1, columns + 1):
        cell = ws.cell(row=row, column=col)
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL
        cell.alignment = HEADER_ALIGN
        cell.border = BORDER
    ws.row_dimensions[row].height = 30


def _fit_columns(
    ws: Worksheet, columns: int, min_widths: list[int], max_widths: list[int]
) -> None:
    for col in range(1, columns + 1):
        longest = 0
        for row in range(1, ws.max_row + 1):
            value = ws.cell(row=row, column=col).value
            if value is None:
                continue
            text = f"{value:.2f}" if isinstance(value, float) else str(value)
            longest = max(longest, len(text))
        width = min(max(longest + 3, min_widths[col - 1]), max_widths[col - 1])
        ws.column_dimensions[get_column_letter(col)].width = width


def write_catalog(ws: Worksheet, books: list[Book]) -> None:
    """Лист «Каталог книг»: одна строка на книгу."""
    ws.append(HEADERS)
    _style_header(ws, 1, len(HEADERS))
    zebra = PatternFill("solid", fgColor=ZEBRA)
    for index, book in enumerate(books, start=1):
        row = index + 1
        values: list[object] = [
            index,
            sanitize_cell(book.title),
            sanitize_cell(book.category),
            book.price,
            sanitize_cell(book.currency),
            book.rating,
            sanitize_cell(book.availability),
            book.in_stock_count,
            "Да" if book.in_stock else "Нет",
            sanitize_cell(book.url),
        ]
        for col, value in enumerate(values, start=1):
            cell = ws.cell(row=row, column=col, value=value)
            cell.border = BORDER
            if index % 2 == 0:
                cell.fill = zebra
        ws.cell(row=row, column=4).number_format = PRICE_FORMAT
        ws.cell(row=row, column=6).number_format = RATING_FORMAT
        for col in (1, 5, 6, 8, 9):
            ws.cell(row=row, column=col).alignment = Alignment(horizontal="center")
        link = ws.cell(row=row, column=10)
        if book.url.startswith(("http://", "https://")):
            link.hyperlink = book.url
            link.font = LINK_FONT

    last_row = max(len(books) + 1, 1)
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(HEADERS))}{last_row}"
    _fit_columns(ws, len(HEADERS), MIN_WIDTHS, MAX_WIDTHS)


def _kpi_rows(books: list[Book]) -> list[tuple[str, object, str | None]]:
    prices = [b.price for b in books]
    ratings = [b.rating for b in books]
    total = len(books)
    return [
        ("Всего книг", total, None),
        ("Средняя цена", round(sum(prices) / total, 2) if total else 0, PRICE_FORMAT),
        ("Минимальная цена", min(prices) if prices else 0, PRICE_FORMAT),
        ("Максимальная цена", max(prices) if prices else 0, PRICE_FORMAT),
        ("Книг в наличии", sum(1 for b in books if b.in_stock), None),
        ("Экземпляров на складе", sum(b.in_stock_count or 0 for b in books), None),
        ("Средний рейтинг", round(sum(ratings) / total, 2) if total else 0, "0.00"),
        ("Категорий", len({b.category for b in books}), None),
    ]


def _stats_row(items: list[Book], label: object) -> list[object]:
    prices = [b.price for b in items]
    return [
        label,
        len(items),
        round(sum(prices) / len(prices), 2),
        min(prices),
        max(prices),
        round(sum(b.rating for b in items) / len(items), 2),
    ]


def write_summary(ws: Worksheet, books: list[Book]) -> None:
    """Лист «Сводная статистика»: KPI и разбивка по категориям."""
    ws["A1"] = "Сводная статистика каталога"
    ws["A1"].font = Font(bold=True, size=14, color=NAVY)
    ws.merge_cells("A1:F1")

    ws["A3"] = "Показатель"
    ws["B3"] = "Значение"
    _style_header(ws, 3, 2)
    kpis = _kpi_rows(books)
    for offset, (label, value, fmt) in enumerate(kpis, start=4):
        ws.cell(row=offset, column=1, value=label).border = BORDER
        cell = ws.cell(row=offset, column=2, value=value)
        cell.border = BORDER
        cell.alignment = Alignment(horizontal="center")
        if fmt:
            cell.number_format = fmt

    start = 4 + len(kpis) + 1
    ws.cell(row=start, column=1, value="Разбивка по категориям").font = Font(
        bold=True, size=12, color=NAVY
    )
    header_row = start + 1
    cat_headers = [
        "Категория",
        "Книг",
        "Средняя цена",
        "Мин. цена",
        "Макс. цена",
        "Средний рейтинг",
    ]
    for col, title in enumerate(cat_headers, start=1):
        ws.cell(row=header_row, column=col, value=title)
    _style_header(ws, header_row, len(cat_headers))

    groups: dict[str, list[Book]] = defaultdict(list)
    for book in books:
        groups[book.category].append(book)
    ordered = sorted(groups.items(), key=lambda kv: (-len(kv[1]), kv[0].lower()))

    zebra = PatternFill("solid", fgColor=ZEBRA)
    for i, (category, items) in enumerate(ordered):
        row = header_row + 1 + i
        for col, value in enumerate(_stats_row(items, sanitize_cell(category)), start=1):
            cell = ws.cell(row=row, column=col, value=value)
            cell.border = BORDER
            if i % 2 == 1:
                cell.fill = zebra
            if col in (3, 4, 5):
                cell.number_format = PRICE_FORMAT
            if col == 6:
                cell.number_format = "0.00"
            if col > 1:
                cell.alignment = Alignment(horizontal="center")

    if ordered:
        total_row = header_row + 1 + len(ordered)
        for col, value in enumerate(_stats_row(books, "Итого"), start=1):
            cell = ws.cell(row=total_row, column=col, value=value)
            cell.font = Font(bold=True)
            cell.fill = PatternFill("solid", fgColor=LIGHT)
            cell.border = BORDER
            if col in (3, 4, 5):
                cell.number_format = PRICE_FORMAT
            if col == 6:
                cell.number_format = "0.00"
            if col > 1:
                cell.alignment = Alignment(horizontal="center")

    ws.freeze_panes = "A2"
    _fit_columns(ws, 6, [24, 12, 14, 12, 12, 16], [40, 14, 16, 14, 14, 18])


def _setup_print(ws: Worksheet, repeat_header: bool) -> None:
    """Печать: альбомная ориентация, всё по ширине одной страницы."""
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    if repeat_header:
        ws.print_title_rows = "1:1"


def export_books(books: list[Book], output: str | Path) -> Path:
    """Сохраняет книги в .xlsx с листами каталога и сводной статистики."""
    path = Path(output)
    if path.parent != Path() and not path.parent.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
    wb = Workbook()
    catalog = wb.active
    catalog.title = CATALOG_SHEET
    write_catalog(catalog, books)
    summary = wb.create_sheet(SUMMARY_SHEET)
    write_summary(summary, books)
    _setup_print(catalog, repeat_header=True)
    _setup_print(summary, repeat_header=False)
    wb.save(path)
    return path
