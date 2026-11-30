"""Normalise the vendor fixtures so they validate against the current XSD.

The fixtures under ``samples/`` derive from the Unimake sample package
(``uninfe/modelos.php?p=eSocial``, S-1.3).  They are structurally faithful but
two kinds of values do not satisfy the *current* NT 08/2026 schemas:

1. the Unimake generator leaked type names as values
   (``<cpfTrab>cpfTrab1</cpfTrab>``, ``<cep>cep1</cep>``) — detected here by the
   ``<TypeName><counter>`` shape and replaced with a conforming value;
2. a few optional fields carry values that the layout has since tightened
   (e.g. ``nrRecibo`` must match ``1.\\d{1}\\.\\d{19}``).

Only the text of those leaf elements changes; the element structure, order and
attributes stay exactly as published.  Every replacement is listed in the
``PLACEHOLDERS``/``OVERRIDES`` tables, so the edit is mechanical and auditable.

Run it after dropping new fixtures in::

    python samples/fix_samples.py          # rewrite in place
    python samples/fix_samples.py --check   # fail if something would change
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

SAMPLES = Path(__file__).parent / "v_s_01_03_00"

# value used when the vendor leaked the *type name* into the element text
PLACEHOLDERS: dict[str, str] = {
    "nrRecibo": "1.2.0000000000000000001",
    "nrInsc": "12345678000199",
    "nrInscTomador": "12345678000199",
    "cpfTrab": "12345678901",
    "cpfDep": "12345678901",
    "cpfAnt": "12345678901",
    "cpfBenef": "12345678901",
    "cpfCnpjIdeBenef": "12345678901",
    "paisNascto": "105",
    "paisNac": "105",
    "paisResidExt": "105",
    "cep": "01310100",
    "codMunic": "3550308",
    "CBOCargo": "252105",
    "CBOFuncao": "252105",
    "cnpjCednt": "12345678000199",
    "cnpjOrig": "12345678000199",
    "cnpjInstEnsino": "12345678000199",
    "cnpjAgntInteg": "12345678000199",
    "codMotAfast": "01",
}

# Context-dependent repairs: the same element name legitimately uses different
# types in different places (``nrInsc`` is a CNPJ here, a CPF there), so these
# are pinned to the exact literal value found in the vendor sample.
LITERAL_FIXES: dict[str, list[tuple[str, str]]] = {
    "s1260_evtComProd.xml": [
        # ideProdutor/nrInsc is a CPF (11 digits), not the 14-digit CNPJ
        ("<nrInsc>12345678000199</nrInsc>", "<nrInsc>12345678901</nrInsc>"),
    ],
    "s2300_evtTSVInicio.xml": [
        # nrRecibo: 1 + '.' + digit + '.' + 19 digits = 23 chars
        ("<nrRecibo>1.2.00000000000000000001</nrRecibo>",
         "<nrRecibo>1.2.0000000000000000001</nrRecibo>"),
        # cnpjOrig is a TS_cnpj: 14 digits
        ("<cnpjOrig>12345678</cnpjOrig>", "<cnpjOrig>12345678000199</cnpjOrig>"),
    ],
}

PLACEHOLDER_VALUE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*\d+$")

# fields where a too-short run of digits is just as broken as a leaked type name
NUMERIC_FIELDS = frozenset(
    {
        "codMunic",
        "cep",
        "cpfTrab",
        "cpfDep",
        "cpfAnt",
        "nrInsc",
        "CBOCargo",
        "CBOFuncao",
        "paisNascto",
        "paisNac",
    }
)
ELEMENT = re.compile(
    r"<(?P<tag>(?:[\w.-]+:)?(?P<name>[\w.-]+))>(?P<value>[^<]*)</(?P=tag)>"
)


def normalise(text: str) -> str:
    """Replace leaked type-name values by schema-conforming ones."""

    def repl(match: re.Match[str]) -> str:
        name, value, tag = match.group("name"), match.group("value"), match.group("tag")
        if name not in PLACEHOLDERS:
            return match.group(0)
        leaked_name = bool(PLACEHOLDER_VALUE.match(value.strip()))
        too_short = (
            name in NUMERIC_FIELDS
            and value.strip().isdigit()
            and len(value.strip()) < len(PLACEHOLDERS[name])
        )
        if leaked_name or too_short:
            return f"<{tag}>{PLACEHOLDERS[name]}</{tag}>"
        return match.group(0)

    return ELEMENT.sub(repl, text)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)

    changed: list[str] = []
    for path in sorted(SAMPLES.glob("*.xml")):
        original = path.read_text(encoding="utf-8-sig")
        updated = normalise(original)
        for old, new in LITERAL_FIXES.get(path.name, []):
            updated = updated.replace(old, new)
        if updated != original:
            changed.append(path.name)
            if not args.check:
                path.write_text(updated, encoding="utf-8")
    print(f"{len(changed)} fixture(s) {'would change' if args.check else 'rewritten'}")
    for name in changed:
        print(f"  {name}")
    return 1 if (args.check and changed) else 0


if __name__ == "__main__":
    sys.exit(main())
