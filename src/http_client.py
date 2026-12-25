"""Вежливый HTTP-клиент: таймауты, повторы с экспоненциальной паузой, User-Agent."""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from types import TracebackType
from typing import Self

import httpx

from src import __version__

logger = logging.getLogger(__name__)

DEFAULT_USER_AGENT = (
    "demo1-books-scraper/" + __version__ + " "
    "(portfolio demo; polite scraper for books.toscrape.com)"
)
RETRY_STATUSES = frozenset({429, 500, 502, 503, 504})


class FetchError(RuntimeError):
    """Не удалось получить страницу после всех попыток."""


class PoliteClient:
    """Обёртка над ``httpx.Client`` с повторами и паузой между запросами."""

    def __init__(
        self,
        *,
        connect_timeout: float = 5.0,
        read_timeout: float = 15.0,
        max_retries: int = 3,
        backoff_base: float = 0.5,
        delay: float = 0.3,
        user_agent: str = DEFAULT_USER_AGENT,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.max_retries = max(0, max_retries)
        self.backoff_base = backoff_base
        self.delay = max(0.0, delay)
        self._sleep = sleep
        self._last_request_at: float | None = None
        self.requests_made = 0
        self._client = httpx.Client(
            headers={"User-Agent": user_agent, "Accept": "text/html,application/xhtml+xml"},
            timeout=httpx.Timeout(
                connect=connect_timeout,
                read=read_timeout,
                write=read_timeout,
                pool=connect_timeout,
            ),
            follow_redirects=True,
            transport=transport,
        )

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()

    def close(self) -> None:
        self._client.close()

    def _respect_delay(self) -> None:
        if self.delay <= 0 or self._last_request_at is None:
            return
        elapsed = time.monotonic() - self._last_request_at
        if elapsed < self.delay:
            self._sleep(self.delay - elapsed)

    def _retry_wait(self, attempt: int, response: httpx.Response | None) -> float:
        if response is not None:
            retry_after = response.headers.get("Retry-After", "")
            if retry_after.isdigit():
                return min(float(retry_after), 60.0)
        return self.backoff_base * (2**attempt)

    def get_html(self, url: str) -> str:
        """GET страницы с повторами на 429/5xx и сетевых ошибках."""
        last_error = "неизвестная ошибка"
        for attempt in range(self.max_retries + 1):
            self._respect_delay()
            response: httpx.Response | None = None
            try:
                self.requests_made += 1
                response = self._client.get(url)
                self._last_request_at = time.monotonic()
            except httpx.TransportError as exc:  # таймауты, обрывы соединения, DNS
                self._last_request_at = time.monotonic()
                last_error = f"{type(exc).__name__}: {exc}"
            else:
                if response.status_code == 200:
                    # Сайт отдаёт UTF-8; не даём httpx угадывать кодировку.
                    return response.content.decode("utf-8", errors="replace")
                last_error = f"HTTP {response.status_code}"
                if response.status_code not in RETRY_STATUSES:
                    raise FetchError(f"{url}: {last_error}")
            if attempt < self.max_retries:
                wait = self._retry_wait(attempt, response)
                logger.warning(
                    "Повтор %d/%d для %s через %.1f с (%s)",
                    attempt + 1,
                    self.max_retries,
                    url,
                    wait,
                    last_error,
                )
                self._sleep(wait)
        raise FetchError(f"{url}: {last_error} (попыток: {self.max_retries + 1})")
