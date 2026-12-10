"""End to end on fixtures: live competition analysis (nothing kept) and the persistent raw loads."""

from pathlib import Path

import pytest
from typer.testing import CliRunner

from lumen import competition
from lumen.cli import app
from lumen.config import get_settings

runner = CliRunner()


def _files(root: Path) -> list[Path]:
    return [p for p in root.rglob("*") if p.is_file()] if root.exists() else []


def test_offline_competition_keeps_nothing_on_disk(isolated_settings: Path, tmp_path: Path) -> None:
    scratch_before = set(Path(competition.tempfile.gettempdir()).glob("lumen-places-*"))

    run = competition.run_competition(get_settings(), offline=True)

    assert len(run.competitors) == 28, "places outside the census area must not be returned"
    assert all(c["place_id"] != "fixture-place-outside" for c in run.competitors)
    assert run.report.studio is None  # no own studio configured in tests
    assert not _files(isolated_settings), "the analysis must not write Google content to the data dir"
    leftover = set(Path(competition.tempfile.gettempdir()).glob("lumen-places-*")) - scratch_before
    assert not leftover, "the temporary warehouse must be deleted"


def test_failed_census_keeps_nothing(isolated_settings: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import httpx

    calls = {"n": 0}

    def failing_after_two(_path: Path) -> httpx.MockTransport:
        def handler(request: httpx.Request) -> httpx.Response:
            calls["n"] += 1
            if calls["n"] <= 2:
                return httpx.Response(200, json={"places": [{"id": f"p{calls['n']}"}]})
            return httpx.Response(429)

        return httpx.MockTransport(handler)

    monkeypatch.setattr(competition, "fixture_transport", failing_after_two)
    with pytest.raises(competition.CompetitionError, match="nothing was kept"):
        competition.run_competition(get_settings(), offline=True)
    assert not _files(isolated_settings)


def test_competition_report_cli_offline(isolated_settings: Path) -> None:
    result = runner.invoke(app, ["competition", "report", "--offline", "--no-open"])
    assert result.exit_code == 0, result.output
    assert "Report ->" in result.output
    assert not _files(isolated_settings)


def test_live_competition_without_key_fails_clearly(isolated_settings: Path) -> None:
    result = runner.invoke(app, ["competition", "report", "--no-open"])
    assert result.exit_code == 1
    assert "LUMEN_GOOGLE_MAPS_API_KEY" in result.output


def test_plan_calls_nothing(isolated_settings: Path) -> None:
    result = runner.invoke(app, ["competition", "plan"])
    assert result.exit_code == 0
    assert "Worst case" in result.output
    assert not _files(isolated_settings)


def test_load_without_raw_files_fails(isolated_settings: Path) -> None:
    result = runner.invoke(app, ["warehouse", "load"])
    assert result.exit_code == 1


def test_offline_refuses_a_non_demo_data_dir(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("LUMEN_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.delenv("LUMEN_PSEUDONYM_KEY", raising=False)
    get_settings.cache_clear()
    try:
        for command in (["bookings", "extract", "--offline"], ["dane", "extract", "--offline"]):
            result = runner.invoke(app, command)
            assert result.exit_code == 2
            assert "demo" in result.output
        assert not (tmp_path / "data").exists()
    finally:
        get_settings.cache_clear()
