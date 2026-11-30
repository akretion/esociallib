"""Split over-long string literals in generated files into implicit concatenations.

Used because xsdata writes 88-column code and then we inject labels taken from the
leiaute itself (``_binding_type`` dotted paths, selection labels): splitting the
literal keeps the repository's ruff E501 clean without truncating the layout's
own words.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

WIDTH = 88
LITERAL = re.compile(r'"([^"\n]{25,})"')


def split_literal(value: str, budget: int) -> list[str]:
    """Break ``value`` at dots/spaces into chunks of at most ``budget`` chars."""
    separators = "." if "." in value else " "
    parts = value.split(separators)
    chunks: list[str] = []
    current = ""
    for index, part in enumerate(parts):
        separator = separators if index != len(parts) - 1 else ""
        candidate = f"{current}{part}{separator}"
        if current and len(candidate) > budget:
            chunks.append(current)
            current = f"{part}{separator}"
        else:
            current = candidate
    if current:
        chunks.append(current)
    return chunks


def wrap_line(line: str) -> list[str]:
    if len(line) <= WIDTH:
        return [line]
    match = LITERAL.search(line)
    if not match:
        return [line]
    indent = " " * (len(line) - len(line.lstrip()))
    prefix = line[: match.start()]
    suffix = line[match.end() :]
    budget = WIDTH - len(indent) - 4  # room for the quotes and one level up
    chunks = split_literal(match.group(1), budget)
    if len(chunks) < 2:
        return [line]
    inner_indent = f"{indent}    "
    body = [f'{inner_indent}"{chunk}"' for chunk in chunks]
    return [f"{prefix}(", *body, f"{indent}){suffix}"]


def main(paths: list[str]) -> int:
    changed = 0
    for path in map(Path, paths):
        lines = path.read_text(encoding="utf-8").splitlines()
        out: list[str] = []
        for line in lines:
            wrapped = wrap_line(line)
            if len(wrapped) > 1 or wrapped[0] != line:
                changed += 1
            out.extend(wrapped)
        path.write_text("\n".join(out) + "\n", encoding="utf-8")
    print(f"{changed} line(s) wrapped")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
