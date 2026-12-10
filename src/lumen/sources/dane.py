"""DANE municipal population projections by area, sex and single year of age (CNPV 2018 base).

The official file is a 130 MB Excel workbook with one row per municipality, year and area and one column per
sex and age ("Mujeres 25 años"). It is downloaded once a year, kept as-is with its SHA-256, and only the
configured municipalities are extracted, reshaped to one row per year, area, sex and age.
"""

from __future__ import annotations

import hashlib
import re
import tomllib
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx
from openpyxl import load_workbook

AGE_COLUMN = re.compile(r"^(Hombres|Mujeres) (\d+) años?\b")  # "1 año", "25 años", "100 años y más"
SEX = {"Hombres": "male", "Mujeres": "female"}


@dataclass(frozen=True, slots=True)
class DaneConfig:
    url: str
    sheet: str
    municipalities: tuple[str, ...]

    @property
    def file_name(self) -> str:
        return self.url.rsplit("/", 1)[-1]

    @classmethod
    def load(cls, path: Path) -> DaneConfig:
        with path.open("rb") as fh:
            raw = tomllib.load(fh)
        municipalities = tuple(str(m) for m in raw["filter"]["municipalities"])
        if not municipalities or not all(re.fullmatch(r"\d{5}", m) for m in municipalities):
            raise ValueError(f"{path}: municipalities must be 5-digit DIVIPOLA codes")
        return cls(url=raw["source"]["url"], sheet=raw["source"]["sheet"], municipalities=municipalities)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download(url: str, target: Path, *, timeout: float = 600.0) -> Path:
    """Stream the file to ``target`` atomically. Only the official DANE host is allowed."""
    if not url.startswith("https://www.dane.gov.co/"):
        raise ValueError("Only files from https://www.dane.gov.co/ are downloaded")
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(target.suffix + ".part")
    with httpx.stream("GET", url, timeout=timeout, follow_redirects=True) as response:
        response.raise_for_status()
        with tmp.open("wb") as fh:
            for chunk in response.iter_bytes(1 << 20):
                fh.write(chunk)
    tmp.replace(target)
    return target


def _as_int(value: object, what: str) -> int:
    """Excel cells can hold anything; population counts and years must be whole numbers."""
    if value is None:
        return 0
    if isinstance(value, bool) or not isinstance(value, int | float | str):
        raise TypeError(f"Unexpected {type(value).__name__} for {what}: {value!r}")
    number = float(value)
    if not number.is_integer():
        raise ValueError(f"{what} is not a whole number: {value!r}")
    return int(number)


def _age_columns(header: tuple[Any, ...]) -> list[tuple[int, str, int]]:
    """(column index, sex, age) for every male/female single-age column; totals are skipped."""
    columns = []
    for index, name in enumerate(header):
        match = AGE_COLUMN.match(str(name or "").strip())
        if match:
            columns.append((index, SEX[match.group(1)], int(match.group(2))))
    if len(columns) != 2 * 101:
        raise ValueError(f"Expected 202 sex x age columns (0 to 100+), found {len(columns)}")
    return columns


def extract_population(path: Path, config: DaneConfig) -> Iterator[dict[str, Any]]:
    """Yield one record per municipality, year, area, sex and age for the configured municipalities."""
    workbook = load_workbook(path, read_only=True)
    try:
        rows = workbook[config.sheet].iter_rows(values_only=True)
        header: tuple[Any, ...] | None = None
        columns: list[tuple[int, str, int]] = []
        wanted = set(config.municipalities)
        for row in rows:
            if header is None:
                if row and str(row[9] or "").startswith("Hombres 0"):
                    header, columns = row, _age_columns(row)
                continue
            if not row or row[2] not in wanted:
                continue
            for index, sex, age in columns:
                yield {
                    "municipality_code": row[2],
                    "municipality": row[3],
                    "department": row[1],
                    "year": _as_int(row[4], "year"),
                    "area": row[5],
                    "sex": sex,
                    "age": age,
                    "population": _as_int(row[index], "population"),
                }
        if header is None:
            raise ValueError("Header row with 'Hombres 0 años' not found; the file layout changed")
    finally:
        workbook.close()
