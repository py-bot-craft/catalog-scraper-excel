"""Тесты HTTP-клиента: повторы, таймауты, User-Agent (сеть замокана)."""

from __future__ import annotations

import httpx
import pytest

from src.http_client import DEFAULT_USER_AGENT, FetchError, PoliteClient

URL = "https://books.toscrape.com/"


class Recorder:
    def __init__(self, outcomes: list[object]) -> None:
        self.outcomes = list(outcomes)
        self.calls: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.calls.append(request)
        outcome = self.outcomes.pop(0) if len(self.outcomes) > 1 else self.outcomes[0]
        if isinstance(outcome, Exception):
            raise outcome
        assert isinstance(outcome, int)
        return httpx.Response(outcome, content="<html>£ ok</html>".encode())


def make_client(recorder: Recorder, sleeps: list[float], **kwargs: object) -> PoliteClient:
    return PoliteClient(
        transport=httpx.MockTransport(recorder),
        sleep=sleeps.append,
        delay=0,
        backoff_base=0.5,
        **kwargs,  # type: ignore[arg-type]
    )


def test_success_first_try_and_utf8() -> None:
    rec, sleeps = Recorder([200]), []
    with make_client(rec, sleeps) as client:
        assert client.get_html(URL) == "<html>£ ok</html>"
    assert len(rec.calls) == 1
    assert sleeps == []


def test_user_agent_header() -> None:
    rec, sleeps = Recorder([200]), []
    with make_client(rec, sleeps) as client:
        client.get_html(URL)
    ua = rec.calls[0].headers["User-Agent"]
    assert ua == DEFAULT_USER_AGENT
    assert "demo1-books-scraper" in ua


@pytest.mark.parametrize("status", [429, 500, 502, 503, 504])
def test_retries_on_retryable_status(status: int) -> None:
    rec, sleeps = Recorder([status, status, 200]), []
    with make_client(rec, sleeps) as client:
        assert "ok" in client.get_html(URL)
    assert len(rec.calls) == 3
    assert sleeps == [0.5, 1.0]  # экспоненциальная пауза


def test_retries_on_network_errors() -> None:
    rec = Recorder([httpx.ConnectTimeout("timeout"), httpx.ConnectError("boom"), 200])
    sleeps: list[float] = []
    with make_client(rec, sleeps) as client:
        client.get_html(URL)
    assert len(rec.calls) == 3
    assert sleeps == [0.5, 1.0]


def test_gives_up_after_max_retries() -> None:
    rec, sleeps = Recorder([503]), []
    with make_client(rec, sleeps, max_retries=3) as client, pytest.raises(FetchError) as info:
        client.get_html(URL)
    assert len(rec.calls) == 4
    assert sleeps == [0.5, 1.0, 2.0]
    assert "HTTP 503" in str(info.value)


def test_network_error_exhausted() -> None:
    rec, sleeps = Recorder([httpx.ReadTimeout("slow")]), []
    with make_client(rec, sleeps, max_retries=1) as client, pytest.raises(FetchError):
        client.get_html(URL)
    assert len(rec.calls) == 2


@pytest.mark.parametrize("status", [400, 403, 404])
def test_no_retry_on_client_errors(status: int) -> None:
    rec, sleeps = Recorder([status]), []
    with make_client(rec, sleeps) as client, pytest.raises(FetchError):
        client.get_html(URL)
    assert len(rec.calls) == 1
    assert sleeps == []


def test_retry_after_header_respected() -> None:
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(429, headers={"Retry-After": "7"})
        return httpx.Response(200, text="ok")

    sleeps: list[float] = []
    with PoliteClient(
        transport=httpx.MockTransport(handler), sleep=sleeps.append, delay=0
    ) as client:
        assert client.get_html(URL) == "ok"
    assert sleeps == [7.0]


def test_timeouts_are_explicit() -> None:
    with PoliteClient(connect_timeout=2.0, read_timeout=9.0, delay=0) as client:
        timeout = client._client.timeout
    assert timeout.connect == 2.0
    assert timeout.read == 9.0


def test_polite_delay_between_requests(monkeypatch: pytest.MonkeyPatch) -> None:
    clock = {"t": 100.0}
    monkeypatch.setattr("src.http_client.time.monotonic", lambda: clock["t"])
    sleeps: list[float] = []
    rec = Recorder([200])
    with PoliteClient(
        transport=httpx.MockTransport(rec), sleep=sleeps.append, delay=1.0
    ) as client:
        client.get_html(URL)
        clock["t"] += 0.25
        client.get_html(URL)
    assert sleeps == [pytest.approx(0.75)]
