from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from tenacity import wait_none

from lumen.config import Settings, get_settings
from lumen.sources.google_places import PlacesClient

FIXTURE = Path(__file__).parent / "fixtures" / "google_places_ibague_fictional.json"


@pytest.fixture(autouse=True)
def _no_retry_wait(monkeypatch: pytest.MonkeyPatch) -> None:
    """Retries keep their logic but skip the exponential back-off, so tests stay fast."""
    monkeypatch.setattr(PlacesClient._post.retry, "wait", wait_none())  # type: ignore[attr-defined]


@pytest.fixture
def isolated_settings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    """Point the pipeline at a temporary data dir and never read the developer's .env."""
    # `make` exports .env; tests must never see real keys, passwords or the studio's IDs.
    for name in [n for n in os.environ if n.startswith("LUMEN_")]:
        monkeypatch.delenv(name)
    monkeypatch.setenv("LUMEN_DATA_DIR", str(tmp_path / "demo"))
    monkeypatch.setitem(Settings.model_config, "env_file", None)
    get_settings.cache_clear()
    yield tmp_path / "demo"
    get_settings.cache_clear()
