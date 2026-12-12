"""Weekly content ideas: the brief carries no money or keys, the CLI never reaches Claude in tests."""

import json
import shutil
from datetime import date
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from lumen.cli import CONTENT_FIXTURE, app
from lumen.content import ideas as ideas_mod
from lumen.content.brief import build_brief
from lumen.content.ideas import IDEAS_SCHEMA, TRENDS_SCHEMA, ClaudeError, generate
from lumen.reports.content import render_html

DEMO_SERVING = Path(__file__).parents[1] / "dashboard" / "demo" / "serving"
WEEK = date(2026, 12, 12)
runner = CliRunner()


def _fixture() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(CONTENT_FIXTURE.read_text(encoding="utf-8"))
    return data


def test_brief_has_no_money_and_no_keys() -> None:
    brief = build_brief(DEMO_SERVING, WEEK)
    text = json.dumps(brief, ensure_ascii=False, default=str).lower()

    for word in ("revenue", "margin", "commission", "price", "cost", "client_key", "staff_key", "$"):
        assert word not in text, f"{word!r} must not reach the brief sent to Claude"
    assert brief["week_of"] == "2026-12-12"
    assert brief["audience"]["women_15_64"] == sum(r["women"] for r in brief["audience"]["women_by_age"])
    assert len(brief["timing"]["slow_days"]) == 2
    assert brief["rules"], "the publishing rules travel with every brief"


def test_brief_upcoming_window(tmp_path: Path) -> None:
    serving = tmp_path / "serving"
    shutil.copytree(DEMO_SERVING, serving)
    far = build_brief(serving, date(2027, 1, 20))
    assert all(u["campaign_end"] >= "2027-01-20" for u in far["upcoming"])
    assert all(u["campaign_start"] <= "2027-03-03" for u in far["upcoming"])


def test_brief_requires_the_serving_layer(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        build_brief(tmp_path, WEEK)


def test_generate_searches_the_web_only_for_trends() -> None:
    fixture = _fixture()
    calls: list[tuple[str, tuple[str, ...]]] = []

    def fake(prompt: str, schema: dict[str, Any], tools: tuple[str, ...]) -> dict[str, Any]:
        calls.append((prompt, tools))
        answer: dict[str, Any] = fixture["trends"] if schema is TRENDS_SCHEMA else fixture["ideas"]
        return answer

    brief = build_brief(DEMO_SERVING, WEEK)
    trends, ideas = generate(brief, fake)

    assert [tools for _, tools in calls] == [("WebSearch", "WebFetch"), ()]
    assert '"cross_sell_gaps"' in calls[1][0], "the ideas prompt carries the brief"
    assert "Tendencia ficticia 1" in calls[1][0], "the ideas prompt carries the trends"
    assert len(ideas["ideas"]) == 5 and trends["trends"]


def test_generate_rejects_a_short_answer() -> None:
    fixture = _fixture()

    def short(_prompt: str, schema: dict[str, Any], _tools: tuple[str, ...]) -> dict[str, Any]:
        if schema is IDEAS_SCHEMA:
            return {"ideas": fixture["ideas"]["ideas"][:2]}
        answer: dict[str, Any] = fixture["trends"]
        return answer

    with pytest.raises(ClaudeError):
        generate(build_brief(DEMO_SERVING, WEEK), short)


def test_generate_rejects_trends_without_sources() -> None:
    fixture = _fixture()
    unsourced = {"trends": [{**t, "sources": ["Sin fuente"]} for t in fixture["trends"]["trends"]]}

    def fake(_prompt: str, schema: dict[str, Any], _tools: tuple[str, ...]) -> dict[str, Any]:
        answer: dict[str, Any] = unsourced if schema is TRENDS_SCHEMA else fixture["ideas"]
        return answer

    with pytest.raises(ClaudeError, match="web source"):
        generate(build_brief(DEMO_SERVING, WEEK), fake)


def test_missing_claude_cli_fails_clearly(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ideas_mod.shutil, "which", lambda _name: None)
    with pytest.raises(ClaudeError, match="not on PATH"):
        ideas_mod.claude_cli_runner("sonnet")


def test_report_escapes_model_text() -> None:
    fixture = _fixture()
    idea = {**fixture["ideas"]["ideas"][0], "title": "<script>alert(1)</script>"}
    trend = {**fixture["trends"]["trends"][0], "sources": ["javascript:alert(1)"]}
    html = render_html(build_brief(DEMO_SERVING, WEEK), {"trends": [trend]}, {"ideas": [idea]})

    assert "<script>alert" not in html
    assert 'href="javascript:' not in html
    assert "Gancho (3 s)" in html


def test_content_cli_offline(isolated_settings: Path) -> None:
    shutil.copytree(DEMO_SERVING, isolated_settings / "serving")

    result = runner.invoke(app, ["content", "ideas", "--offline", "--week-of", "2026-12-12"])

    assert result.exit_code == 0, result.output
    assert (isolated_settings / "reports" / "contenido_2026-12-12.html").exists()
    saved = sorted(p.name for p in (isolated_settings / "content" / "2026-12-12").iterdir())
    assert saved == ["brief.json", "ideas.json", "trends.json"]


def test_content_cli_without_serving_fails(isolated_settings: Path) -> None:
    result = runner.invoke(app, ["content", "ideas", "--offline"])
    assert result.exit_code == 1
    assert "lumen export serving" in result.output
