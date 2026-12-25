"""Smoke-тесты CLI (сеть замокана)."""

from __future__ import annotations

from pathlib import Path

import httpx
import pytest
from openpyxl import load_workbook

from src import cli
from src.http_client import PoliteClient
from tests.test_scraper import client_for, site_handler


@pytest.fixture(autouse=True)
def mock_network(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        cli, "PoliteClient", lambda **kwargs: client_for(site_handler())
    )


def test_cli_default_output(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    assert cli.main(["--max-pages", "2"]) == 0
    wb = load_workbook(tmp_path / "sample_output.xlsx")
    assert wb.sheetnames == ["Каталог книг", "Сводная статистика"]
    assert wb["Каталог книг"].max_row == 41


def test_cli_all_and_output_path(tmp_path: Path) -> None:
    out = tmp_path / "reports" / "all.xlsx"
    assert cli.main(["--all", "--output", str(out), "--delay", "0"]) == 0
    assert load_workbook(out)["Каталог книг"].max_row == 42


def test_cli_category(tmp_path: Path) -> None:
    out = tmp_path / "travel.xlsx"
    assert cli.main(["--category", "Travel", "--output", str(out)]) == 0
    ws = load_workbook(out)["Каталог книг"]
    assert ws.max_row == 12
    assert {ws.cell(row=r, column=3).value for r in range(2, 12)} == {"Travel"}


def test_cli_unknown_category(tmp_path: Path) -> None:
    out = tmp_path / "x.xlsx"
    assert cli.main(["--category", "Nope", "--output", str(out)]) == 2
    assert not out.exists()


def test_cli_network_failure(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def failing(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503)

    monkeypatch.setattr(cli, "PoliteClient", lambda **kwargs: client_for(failing))
    assert cli.main(["--output", str(tmp_path / "x.xlsx"), "--retries", "1"]) == 1


@pytest.mark.parametrize(
    "argv",
    [["--max-pages", "0"], ["--max-pages", "abc"], ["--delay", "-1"], ["--all", "--max-pages", "2"]],
)
def test_cli_invalid_args(argv: list[str]) -> None:
    with pytest.raises(SystemExit) as info:
        cli.main(argv)
    assert info.value.code == 2


def test_help(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as info:
        cli.main(["--help"])
    assert info.value.code == 0
    out = capsys.readouterr().out
    for flag in ("--max-pages", "--all", "--category", "--output", "--delay"):
        assert flag in out


def test_polite_client_is_real_class() -> None:
    assert PoliteClient.__name__ == "PoliteClient"
