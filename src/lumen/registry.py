"""Registry of Google Place IDs: the only Google Maps Platform data Lumen keeps (ADR 0006).

Google's Places API policies forbid storing Places content (names, ratings, addresses, reviews…) but exempt
the place ID. The registry records which places the census has found and when, using our own dates only.
"""

from __future__ import annotations

import csv
import os
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from pathlib import Path

FIELDS = ("place_id", "first_seen_on", "last_seen_on")


@dataclass(frozen=True, slots=True)
class Entry:
    place_id: str
    first_seen_on: date
    last_seen_on: date


def read(path: Path) -> dict[str, Entry]:
    if not path.exists():
        return {}
    with path.open(newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        if tuple(reader.fieldnames or ()) != FIELDS:
            raise ValueError(f"{path}: expected columns {FIELDS}, found {reader.fieldnames}")
        return {
            row["place_id"]: Entry(
                row["place_id"],
                date.fromisoformat(row["first_seen_on"]),
                date.fromisoformat(row["last_seen_on"]),
            )
            for row in reader
        }


def update(path: Path, place_ids: Iterable[str], seen_on: date) -> dict[str, Entry]:
    """Add newly seen IDs and refresh ``last_seen_on``. Writes atomically; returns the full registry."""
    entries = read(path)
    for place_id in place_ids:
        if not place_id:
            continue
        current = entries.get(place_id)
        entries[place_id] = Entry(
            place_id,
            current.first_seen_on if current else seen_on,
            max(seen_on, current.last_seen_on) if current else seen_on,
        )
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".csv.tmp")
    with tmp.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(FIELDS)
        for entry in sorted(entries.values(), key=lambda e: e.place_id):
            writer.writerow([entry.place_id, entry.first_seen_on.isoformat(), entry.last_seen_on.isoformat()])
        fh.flush()
        os.fsync(fh.fileno())
    tmp.replace(path)
    return entries
