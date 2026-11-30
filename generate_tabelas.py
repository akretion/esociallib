#!/usr/bin/env python3
# Copyright 2026 Akretion - Raphaël Valyi <raphael.valyi@akretion.com.br>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Generate the eSocial reference tables (Tab. 01..30) as CSV.

Source of truth: the official "Tabelas" page of the eSocial technical
documentation, versioned per NT exactly like the XSDs we vendor:

    https://www.gov.br/esocial/pt-br/documentacao-tecnica/
        leiautes-esocial-versao-s-1-3-nt-08-2026/tabelas.html

Why this page and not the Kmee CSVs or a spreadsheet: it is the published text
of the layout we generate the bindings from, it carries the validity period
(INÍCIO/TÉRMINO) of every code — which is what makes S-1010/S-1005 events
parseable months later — and it is versioned by the same NT as
`esociallib/esocial/schemas/v_s_01_03_00/`.

Usage::

    python generate_tabelas.py            # fetch + (re)write the CSVs
    python generate_tabelas.py --check    # regenerate in a tmp dir and diff

Nothing is scraped at runtime: the CSVs are committed, this script only
refreshes them when a new NT lands.
"""

from __future__ import annotations

import argparse
import csv
import io
import re
import sys
import urllib.request
from pathlib import Path

from lxml import html

ROOT = Path(__file__).parent
SCHEMA_VERSION_DIR = "v_s_01_03_00"
DEFAULT_URL = (
    "https://www.gov.br/esocial/pt-br/documentacao-tecnica/"
    "leiautes-esocial-versao-s-1-3-nt-08-2026/tabelas.html"
)
OUT_DIR = ROOT / "esociallib" / "esocial" / "tabelas" / SCHEMA_VERSION_DIR

HEADING = re.compile(r"^Tabela\s+(\d{2})\s*-\s*(.+)$")


def slugify(value: str) -> str:
    value = (
        value.replace("ç", "c")
        .replace("Ç", "C")
        .replace("ã", "a")
        .replace("á", "a")
        .replace("é", "e")
        .replace("í", "i")
        .replace("ó", "o")
        .replace("ú", "u")
        .replace("â", "a")
        .replace("ê", "e")
        .replace("ô", "o")
    )
    value = re.sub(r"[^a-zA-Z0-9]+", "_", value).strip("_").lower()
    return re.sub(r"_+", "_", value)


def fetch(url: str) -> str:
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(request, timeout=90) as response:  # noqa: S310
        return response.read().decode("utf-8", errors="replace")


def table_rows(table: html.HtmlElement) -> list[list[str]]:
    """(header, rows) of an official table, expanding the rowspan GRUPO column.

    The page marks a group ("Empregado e Trabalhador Temporário") with a
    ``rowspan`` on the first cell of the group's first row, so the following
    rows come one cell short: that cell is forward-filled, which is what a CSV
    consumer needs to filter by group.
    """
    header: list[str] = []
    for row in table.findall(".//thead/tr"):
        cells = [
            re.sub(r"\s+", " ", (c.text_content() or "")).strip() for c in row.findall("td")
        ]
        if len(cells) > len(header):
            header = cells
    if not header:  # title-only header: take the widest thead row
        for row in table.findall(".//thead/tr"):
            cells = [
                re.sub(r"\s+", " ", (c.text_content() or "")).strip()
                for c in row.findall("th")
            ]
            if len(cells) > len(header):
                header = cells

    width = len(header)
    rows: list[list[str]] = []
    group = ""
    for tr in table.findall(".//tbody/tr"):
        cells = [
            re.sub(r"\s+", " ", (c.text_content() or "")).strip()
            for c in tr.findall("td")
        ]
        if not cells or all(cell in {"", "...", "…"} for cell in cells):
            continue
        if len(cells) == width - 1:
            cells = [group, *cells]
        elif len(cells) < width - 1:
            continue
        if cells[0] and cells[0] not in {"...", "…"}:
            group = cells[0]
        rows.append(cells[:width])
    return header, rows


def parse(document: str) -> dict[str, tuple[str, list[list[str]]]]:
    """Map ``tab_NN`` -> (official title, [header, *rows])."""
    tree = html.fromstring(document)
    tables: dict[str, tuple[str, list[list[str]]]] = {}
    for table in tree.iter("table"):
        identifier = (table.get("id") or "").strip()
        if not re.fullmatch(r"\d{2}", identifier):
            continue
        title_cell = table.find(".//thead//th")
        title = re.sub(r"\s+", " ", (title_cell.text_content() or "")).strip()
        match = HEADING.match(title)
        if not match:
            continue
        header, rows = table_rows(table)
        if not header or not rows:
            continue
        tables[f"tab_{match.group(1)}"] = (match.group(2).strip(), [header, *rows])
    return tables


def write_csvs(tables: dict[str, tuple[str, list[list[str]]]], out_dir: Path) -> list[str]:
    out_dir.mkdir(parents=True, exist_ok=True)
    written = []
    index = []
    for key in sorted(tables):
        title, rows = tables[key]
        name = f"{key}_{slugify(title)[:60]}.csv"
        buffer = io.StringIO()
        writer = csv.writer(buffer, lineterminator="\n")
        writer.writerows(rows)
        (out_dir / name).write_text(buffer.getvalue(), encoding="utf-8")
        written.append(name)
        index.append((name, title, len(rows) - 1))
        # drop the files of a previous run that carried the same table number
        for stale in out_dir.glob(f"{key}_*.csv"):
            if stale.name != name:
                stale.unlink()
    lines = [
        "# eSocial reference tables",
        "",
        "Generated by `generate_tabelas.py` from the official documentation; do not edit.",
        "",
        f"* source: {DEFAULT_URL}",
        f"* layout: S-1.3 (v_S_01_03_00), same NT as `../schemas/{SCHEMA_VERSION_DIR}/`",
        "",
        "| file | table | rows |",
        "| --- | --- | --- |",
    ]
    lines += [f"| {name} | {title} | {count} |" for name, title, count in index]
    (out_dir / "README.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return written


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default=DEFAULT_URL)
    parser.add_argument("--out", type=Path, default=OUT_DIR)
    parser.add_argument(
        "--check", action="store_true", help="write to a temp dir and diff"
    )
    args = parser.parse_args(argv)

    document = fetch(args.url)
    tables = parse(document)
    if not tables:
        print("no table parsed: the page layout changed", file=sys.stderr)
        return 1

    out_dir = args.out
    if args.check:
        out_dir = Path("/tmp") / "esocial_tabelas_check"
        if out_dir.exists():
            for path in out_dir.iterdir():
                path.unlink()
    written = write_csvs(tables, out_dir)
    print(f"{len(written)} table(s) written to {out_dir}")
    for key in sorted(tables):
        title, rows = tables[key]
        print(f"  {key}: {len(rows) - 1:4d} rows  {title[:70]}")

    if args.check:
        import subprocess

        result = subprocess.run(  # noqa: S603
            ["diff", "-r", str(out_dir), str(OUT_DIR)], capture_output=True, text=True
        )
        if result.returncode:
            print(result.stdout or result.stderr)
            return 1
        print("up to date")
    return 0


if __name__ == "__main__":
    sys.exit(main())
