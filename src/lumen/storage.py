"""Raw (bronze) storage: immutable JSON Lines files, one per run, partitioned by ingestion date.

Nothing here is ever updated in place. The warehouse is rebuilt from these files, so any model can be
recomputed from scratch and every number can be traced back to the API response it came from.
"""

from __future__ import annotations

import json
import os
import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


def new_run_id(now: datetime | None = None) -> str:
    moment = now or datetime.now(UTC)
    return f"{moment:%Y%m%dT%H%M%SZ}-{uuid.uuid4().hex[:8]}"


@dataclass(frozen=True, slots=True)
class WriteResult:
    path: Path
    records: int


def write_jsonl(
    records: Iterable[dict[str, Any]],
    *,
    raw_dir: Path,
    source: str,
    dataset: str,
    run_id: str,
    ingest_date: str,
    allow_empty: bool = False,
) -> WriteResult:
    """Write ``records`` to ``raw/<source>/<dataset>/ingest_date=<date>/<run_id>.jsonl`` atomically.

    The file is written to a temporary name and renamed at the end, so a crashed run never leaves a
    half-written file that the warehouse would load. ``allow_empty`` is for table snapshots, where an
    empty table is a valid result; for API pulls an empty run is an error.
    """
    target_dir = raw_dir / source / dataset / f"ingest_date={ingest_date}"
    target_dir.mkdir(parents=True, exist_ok=True)
    final_path = target_dir / f"{run_id}.jsonl"
    if final_path.exists():
        raise FileExistsError(f"Refusing to overwrite raw file {final_path}")
    tmp_path = final_path.with_suffix(".jsonl.tmp")

    count = 0
    try:
        with tmp_path.open("w", encoding="utf-8") as fh:
            for record in records:
                fh.write(json.dumps(record, ensure_ascii=False, sort_keys=True, default=str))
                fh.write("\n")
                count += 1
            fh.flush()
            os.fsync(fh.fileno())
    except BaseException:
        tmp_path.unlink(missing_ok=True)
        raise

    if count == 0 and not allow_empty:
        tmp_path.unlink()
        raise ValueError("No records to write; the run produced nothing")
    tmp_path.rename(final_path)
    return WriteResult(path=final_path, records=count)
