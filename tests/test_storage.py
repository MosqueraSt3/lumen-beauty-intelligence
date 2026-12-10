from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest

from lumen.storage import new_run_id, write_jsonl


def test_run_id_is_sortable_and_unique() -> None:
    moment = datetime(2026, 12, 1, 6, 0, tzinfo=UTC)
    a, b = new_run_id(moment), new_run_id(moment)
    assert a.startswith("20261201T060000Z-")
    assert a != b


def _write(raw: Path, records: list[dict[str, object]], run_id: str = "run-1") -> Path:
    return write_jsonl(
        records, raw_dir=raw, source="s", dataset="d", run_id=run_id, ingest_date="2026-12-01"
    ).path


def test_writes_partitioned_jsonl_without_temp_files(tmp_path: Path) -> None:
    path = _write(tmp_path, [{"a": 1}, {"a": "ñ"}])

    assert path == tmp_path / "s" / "d" / "ingest_date=2026-12-01" / "run-1.jsonl"
    assert path.read_text(encoding="utf-8").splitlines() == ['{"a": 1}', '{"a": "ñ"}']
    assert not list(path.parent.glob("*.tmp"))


def test_never_overwrites_a_raw_file(tmp_path: Path) -> None:
    _write(tmp_path, [{"a": 1}])
    with pytest.raises(FileExistsError):
        _write(tmp_path, [{"a": 2}])


def test_empty_runs_leave_nothing_behind(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="No records"):
        _write(tmp_path, [])
    assert not list(tmp_path.rglob("*.jsonl*"))


def test_a_failing_run_leaves_no_temp_file(tmp_path: Path) -> None:
    def records() -> Iterator[dict[str, object]]:
        yield {"a": 1}
        raise RuntimeError("boom")

    with pytest.raises(RuntimeError):
        _write(tmp_path, records())  # type: ignore[arg-type]
    assert not list(tmp_path.rglob("*.tmp"))
