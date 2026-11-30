# Copyright 2026 Akretion - Raphaël Valyi <raphael.valyi@akretion.com.br>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Access to the eSocial reference tables (Tab. 01..30).

The CSVs live in ``esociallib/esocial/tabelas/v_s_01_03_00/`` and are generated
from the official documentation by ``generate_tabelas.py`` (see that script for
the provenance, and for why the validity periods matter).

Every row keeps the official columns (``GRUPO``, ``CÓDIGO``, ``DESCRIÇÃO``,
``INÍCIO``, ``TÉRMINO``, ...), so nothing is lost in translation::

    from esociallib import tabelas

    tabelas.codes("01")        # {'101', '102', ...}
    tabelas.rows("19")[0]      # {'CÓDIGO': '01', 'DESCRIÇÃO': 'Rescisão com ...'}
    tabelas.dates_valid_on("03", "1000", "2026-03")   # the nature in force
"""

from __future__ import annotations

from datetime import date
from functools import lru_cache
from pathlib import Path

VERSION = "v_s_01_03_00"
"""Layout version the tables were extracted from (same NT as the XSDs)."""

DIR = Path(__file__).parent / "esocial" / "tabelas" / VERSION


def path(number: str | int) -> Path:
    """Path of the CSV of a table (``"01"``, ``1``, ``"1"``)."""
    key = f"tab_{int(number):02d}"
    matches = sorted(DIR.glob(f"{key}_*.csv"))
    if not matches:
        raise KeyError(f"unknown eSocial table {number!r} (looked in {DIR})")
    return matches[0]


@lru_cache(maxsize=None)
def rows(number: str | int) -> list[dict[str, str]]:
    """Rows of a table as dicts keyed by the official column names."""
    import csv

    with path(number).open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def codes(number: str | int, column: str = "CÓDIGO") -> set[str]:
    """Codes of a table, as strings (leading zeros preserved)."""
    return {row[column] for row in rows(number) if row.get(column)}


def _to_date(value: str) -> date | None:
    value = (value or "").strip()
    if not value or value in {"-", "…", "..."}:
        return None
    day, month, year = value.split("/")
    return date(int(year), int(month), int(day))


def dates_valid_on(number: str | int, code: str, period: str) -> list[dict[str, str]]:
    """Rows of ``code`` whose INÍCIO/TÉRMINO window contains ``period``.

    ``period`` is ``AAAA-MM`` (the eSocial ``perApur``/``iniValid`` shape): a
    table can carry the same code twice with different windows (e.g. natRubr
    1017 before and after 2026), so picking by period, never by code alone.
    """
    year, month = (int(part) for part in period.split("-"))
    reference = date(year, month, 1)
    result = []
    for row in rows(number):
        if row.get("CÓDIGO") != str(code):
            continue
        start = _to_date(row.get("INÍCIO", ""))
        end = _to_date(row.get("TÉRMINO", ""))
        if (start is None or start <= reference) and (end is None or reference <= end):
            result.append(row)
    return result
