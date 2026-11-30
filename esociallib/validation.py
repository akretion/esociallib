"""XSD validation against the vendored official eSocial schemas.

The schemas are shipped with the package (``esociallib/esocial/schemas``), so
validation works offline and always matches the bindings: both come from the
same published XSD package.

Note that eSocial differs from the SEFAZ documents here: the event XSD makes
``xmldsig:Signature`` **mandatory**, so an unsigned event never validates.
That is expected: call :func:`validate` on the signed document, or use
:func:`validate` before signing and expect exactly one ``Signature`` error.
"""

from __future__ import annotations

from pathlib import Path
from typing import Final

from lxml import etree

from esociallib.api import event, event_of

SCHEMA_VERSION_DIR: Final = "v_s_01_03_00"
SCHEMA_DIR: Final = (
    Path(__file__).parent / "esocial" / "schemas" / SCHEMA_VERSION_DIR
)

_schemas: dict[str, etree.XMLSchema] = {}

__all__ = ["SCHEMA_DIR", "signature_errors", "validate", "xsd_path"]


def xsd_path(code: str) -> Path:
    """Return the path of the compiled XSD of an event."""
    return SCHEMA_DIR / event(code).xsd


def _schema(code: str) -> etree.XMLSchema:
    key = event(code).code
    if key not in _schemas:
        _schemas[key] = etree.XMLSchema(etree.parse(str(xsd_path(code))))
    return _schemas[key]


def validate(source: str | bytes | Path, code: str | None = None) -> list[str]:
    """Validate an event against its official XSD.

    Returns a list of ``line: message`` strings; an empty list means valid.
    """
    spec = event(code) if code else event_of(source)
    if isinstance(source, Path):
        document = etree.parse(str(source))
    else:
        if isinstance(source, str):
            source = source.encode("utf-8")
        document = etree.fromstring(source)
    schema = _schema(spec.code)
    schema.validate(document)
    return [f"{entry.line}: {entry.message}" for entry in schema.error_log]


def signature_errors(errors: list[str]) -> list[str]:
    """Return the errors that are not the (expected) missing signature."""
    return [error for error in errors if "Signature" not in error]
