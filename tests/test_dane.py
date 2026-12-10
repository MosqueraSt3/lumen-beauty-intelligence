"""DANE extractor against a miniature workbook with the official layout."""

from pathlib import Path

import pytest
from openpyxl import Workbook

from lumen.sources.dane import DaneConfig, _as_int, download, extract_population

SHEET = "PobMunicipalxÁreaSexoEdad"


def _age_label(sex: str, age: int) -> str:
    if age == 100:
        return f"{sex} 100 años y más"
    return f"{sex} {age} año" if age == 1 else f"{sex} {age} años"


def _workbook(path: Path, *, ages: int = 101) -> Path:
    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = SHEET
    ws.append(["PROYECCIONES DE POBLACIÓN"])
    ws.append(["DP", "DPNOM", "MPIO", "DPMP", "AÑO", "ÁREA GEOGRÁFICA", "TOTAL", None, None, "HOMBRES"])
    header = [None] * 6 + ["Total", "Hombres", "Mujeres"]
    header += [_age_label("Hombres", a) for a in range(ages)]
    header += [_age_label("Mujeres", a) for a in range(ages)]
    header += [f"Total {a} años" for a in range(ages)]
    ws.append(header)
    for code, name in (("73001", "Ibagué"), ("05001", "Medellín")):
        for area in ("Cabecera Municipal", "Total"):
            male = list(range(ages))
            female = [a * 2 for a in range(ages)]
            ws.append(
                ["73", "Tolima", code, name, 2026, area, sum(male) + sum(female), sum(male), sum(female)]
                + male
                + female
                + [m + f for m, f in zip(male, female, strict=True)]
            )
    wb.save(path)
    return path


CONFIG = DaneConfig(url="https://www.dane.gov.co/x.xlsx", sheet=SHEET, municipalities=("73001",))


def test_extracts_only_configured_municipalities_in_long_format(tmp_path: Path) -> None:
    rows = list(extract_population(_workbook(tmp_path / "d.xlsx"), CONFIG))

    assert {r["municipality_code"] for r in rows} == {"73001"}
    assert len(rows) == 2 * 2 * 101  # areas x sexes x ages
    women_25 = next(r for r in rows if r["sex"] == "female" and r["age"] == 25 and r["area"] == "Total")
    assert women_25["population"] == 50
    assert any(r["age"] == 1 for r in rows), "the singular '1 año' column must be read"
    assert max(r["age"] for r in rows) == 100


def test_layout_changes_fail_loudly(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="202"):
        list(extract_population(_workbook(tmp_path / "d.xlsx", ages=50), CONFIG))


def test_cells_must_be_whole_numbers() -> None:
    assert _as_int(None, "x") == 0
    assert _as_int(12.0, "x") == 12
    with pytest.raises(ValueError, match="whole number"):
        _as_int(1.5, "x")
    with pytest.raises(TypeError):
        _as_int(True, "x")


def test_config_validates_municipality_codes(tmp_path: Path) -> None:
    path = tmp_path / "dane.toml"
    path.write_text('[source]\nurl="u"\nsheet="s"\n[filter]\nmunicipalities=["Ibagué"]\n', encoding="utf-8")
    with pytest.raises(ValueError, match="DIVIPOLA"):
        DaneConfig.load(path)


def test_download_only_from_dane(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match=r"dane\.gov\.co"):
        download("https://example.com/file.xlsx", tmp_path / "f.xlsx")
