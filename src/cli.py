"""Командная строка: ``python -m src --max-pages 3``."""

from __future__ import annotations

import argparse
import logging
import sys
from collections.abc import Sequence

from src.excel_export import export_books
from src.http_client import FetchError, PoliteClient
from src.scraper import BASE_URL, CategoryNotFoundError, scrape

logger = logging.getLogger("books_scraper")


def _positive_int(value: str) -> int:
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("значение должно быть >= 1")
    return number


def _non_negative_float(value: str) -> float:
    number = float(value)
    if number < 0:
        raise argparse.ArgumentTypeError("значение должно быть >= 0")
    return number


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m src",
        description="Парсер каталога books.toscrape.com с экспортом в красивый Excel.",
    )
    pages = parser.add_mutually_exclusive_group()
    pages.add_argument(
        "--max-pages",
        type=_positive_int,
        default=5,
        help="сколько страниц каталога обойти (по умолчанию 5, по 20 книг на странице)",
    )
    pages.add_argument("--all", action="store_true", help="обойти все страницы каталога")
    parser.add_argument("--category", help="только одна категория, например 'Travel'")
    parser.add_argument(
        "--output", default="sample_output.xlsx", help="путь к итоговому .xlsx"
    )
    parser.add_argument(
        "--delay",
        type=_non_negative_float,
        default=0.3,
        help="минимальная пауза между запросами в секундах (по умолчанию 0.3)",
    )
    parser.add_argument("--retries", type=int, default=3, help="число повторов при 429/5xx")
    parser.add_argument(
        "--no-details",
        action="store_true",
        help="не открывать страницы книг (быстрее, но без категории и остатков)",
    )
    parser.add_argument("--base-url", default=BASE_URL, help=argparse.SUPPRESS)
    parser.add_argument("-v", "--verbose", action="store_true", help="подробный лог")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        datefmt="%H:%M:%S",
    )
    max_pages = None if args.all else args.max_pages
    try:
        with PoliteClient(delay=args.delay, max_retries=max(0, args.retries)) as client:
            result = scrape(
                client,
                max_pages=max_pages,
                category=args.category,
                base_url=args.base_url,
                with_details=not args.no_details,
            )
    except CategoryNotFoundError as exc:
        logger.error("%s", exc)
        return 2
    except FetchError as exc:
        logger.error("Ошибка загрузки: %s", exc)
        return 1

    if not result.books:
        logger.error("Книги не найдены — файл не создан.")
        return 1

    path = export_books(result.books, args.output)
    logger.info(
        "Готово: %d книг со %d страниц каталога, HTTP-запросов: %d. Файл: %s",
        len(result.books),
        result.pages_visited,
        client.requests_made,
        path,
    )
    if result.detail_errors:
        logger.warning("Страниц книг с ошибкой загрузки: %d", result.detail_errors)
    return 0


if __name__ == "__main__":
    sys.exit(main())
