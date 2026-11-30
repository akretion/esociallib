# Copyright 2026 Akretion - Raphaël Valyi <raphael.valyi@akretion.com.br>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""The reference tables (Tab. 01..30) generated from the official documentation.

They are committed data, so the tests are about their shape and about the codes
the bindings actually reference: a table with a ragged row or a lost validity
period silently breaks S-1010/S-1005 events months later.
"""

from __future__ import annotations

import csv
from pathlib import Path

import pytest

TABELAS = Path(__file__).parents[1] / "esociallib" / "esocial" / "tabelas" / "v_s_01_03_00"
CSVS = sorted(TABELAS.glob("tab_*.csv"))


def read(name: str) -> tuple[list[str], list[list[str]]]:
    with (TABELAS / name).open(encoding="utf-8", newline="") as handle:
        rows = list(csv.reader(handle))
    return rows[0], rows[1:]


def test_all_tables_are_present():
    # eSocial has no Tabela 16 (skipped in the official documentation)
    numbers = {path.name[:6] for path in CSVS}
    expected = {f"tab_{n:02d}" for n in range(1, 31)} - {"tab_16"}
    assert numbers == expected


def test_readme_lists_every_table():
    readme = (TABELAS / "README.md").read_text(encoding="utf-8")
    for path in CSVS:
        assert path.name in readme


@pytest.mark.parametrize("path", CSVS, ids=[p.stem[:6] for p in CSVS])
def test_table_is_rectangular(path: Path):
    with path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.reader(handle))
    header, body = rows[0], rows[1:]
    assert header and all(cell.strip() for cell in header)
    assert body, f"{path.name} has no data"
    for line, row in enumerate(body, start=2):
        assert len(row) == len(header), f"{path.name}:{line} has {len(row)} cells"


def test_categorias_de_trabalhadores():
    header, rows = read("tab_01_categorias_de_trabalhadores.csv")
    assert header[:3] == ["GRUPO", "CÓDIGO", "DESCRIÇÃO"]
    codes = {row[1] for row in rows}
    # the everyday CLT employee, the apprentice and the domestic worker
    assert {"101", "103", "104"} <= codes
    by_code = {row[1]: row for row in rows}
    assert by_code["101"][0] == "Empregado e Trabalhador Temporário"  # rowspan filled
    assert by_code["101"][2].startswith("Empregado - Geral")


def test_natureza_das_rubricas():
    _header, rows = read("tab_03_natureza_das_rubricas_da_folha_de_pagamento.csv")
    by_code = {}
    for row in rows:
        by_code.setdefault(row[0], []).append(row)
    assert "1000" in by_code  # salário
    assert "5001" in by_code  # 13º salário
    # 1017 keeps two validity periods (before/after 2026): that is the reason to
    # parse the official page instead of a spreadsheet snapshot
    periods = {row[3] for row in by_code["1017"]}
    assert {"01/01/2014", "01/01/2026"} <= periods


def test_motivos_de_desligamento():
    _header, rows = read("tab_19_motivos_de_desligamento.csv")
    codes = {row[0] for row in rows}
    assert {"01", "02", "30"} <= codes  # justa causa, sem justa causa, fim de contrato


def test_tipos_de_lotacao_e_classificacao():
    _h, lotacao = read("tab_10_tipos_de_lotacao_tributaria.csv")
    _h, classificacao = read("tab_08_classificacao_tributaria.csv")
    assert lotacao and classificacao
    # codes are numeric strings: leading zeros must survive the CSV round trip
    assert any(row[0].startswith("0") for row in lotacao)
