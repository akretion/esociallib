"""Public API of esociallib.

The library is deliberately thin: the generated bindings do the XML work, this
module only maps an event code (``S-2200``) or a root namespace to the right
generated root class, and offers parse / render / validate helpers.
"""

from __future__ import annotations

from pathlib import Path
from typing import TypeVar

from lxml import etree
from xsdata.formats.dataclass.context import XmlContext
from xsdata.formats.dataclass.parsers import XmlParser
from xsdata.formats.dataclass.serializers import XmlSerializer
from xsdata.formats.dataclass.serializers.config import SerializerConfig

from esociallib.esocial.bindings.v_s_01_03_00.registry import (
    BY_NAMESPACE,
    BY_SLUG,
    EVENTS,
    EventSpec,
)

__all__ = [
    "EVENTS",
    "EventSpec",
    "event",
    "event_of",
    "parse",
    "render",
    "render_bytes",
]

T = TypeVar("T")

_context = XmlContext()
_parser = XmlParser(context=_context)
_serializers: dict[bool, XmlSerializer] = {
    pretty: XmlSerializer(
        context=_context,
        config=SerializerConfig(
            xml_declaration=True,
            encoding="UTF-8",
            indent="  " if pretty else None,
        ),
    )
    for pretty in (True, False)
}


def _normalize_code(code: str) -> str:
    """Accept ``S-2200``, ``s-2200``, ``s2200`` or ``2200``."""
    value = code.strip().upper().replace("_", "-").replace(" ", "")
    if value.startswith("S") and value[1:].isdigit():
        value = f"S-{value[1:]}"
    elif value.isdigit():
        value = f"S-{value}"
    return value


def event(code: str) -> EventSpec:
    """Return the :class:`EventSpec` of an event code."""
    key = _normalize_code(code)
    try:
        return EVENTS[key]
    except KeyError:
        raise KeyError(f"unknown eSocial event {code!r}") from None


def event_of(source: str | bytes | Path) -> EventSpec:
    """Return the event spec matching the root namespace of a document."""
    root = _root_element(source)
    namespace = etree.QName(root).namespace
    try:
        return BY_NAMESPACE[namespace]
    except KeyError:
        raise ValueError(f"no eSocial event bound to namespace {namespace!r}") from None


def _root_element(source: str | bytes | Path) -> etree._Element:
    if isinstance(source, Path):
        return etree.parse(str(source)).getroot()
    if isinstance(source, str):
        source = source.encode("utf-8")
    return etree.fromstring(source)


def parse(source: str | bytes | Path, code: str | None = None) -> object:
    """Parse an event XML into its generated root dataclass.

    The event is detected from the root namespace unless ``code`` is given.
    Unsigned documents parse fine: every field is optional in the bindings.
    """
    spec = event(code) if code else event_of(source)
    if isinstance(source, Path):
        return _parser.from_path(source, spec.root_class())
    if isinstance(source, str):
        source = source.encode("utf-8")
    return _parser.from_bytes(source, spec.root_class())


def _namespace_of(obj: object) -> str | None:
    """Return the ``Meta.namespace`` of a generated root class."""
    meta = getattr(type(obj), "Meta", None)
    return getattr(meta, "namespace", None)


def render(obj: object, pretty: bool = True) -> str:
    """Serialize a binding object back to XML.

    The event namespace is emitted as the *default* namespace, as eSocial
    requires (a ``ns0:`` prefix is rejected by the receiving service).
    """
    namespace = _namespace_of(obj)
    ns_map = {None: namespace} if namespace else None
    return _serializers[pretty].render(obj, ns_map=ns_map)


def render_bytes(obj: object, pretty: bool = True) -> bytes:
    """Same as :func:`render`, as UTF-8 bytes (what gets signed/sent)."""
    return render(obj, pretty=pretty).encode("utf-8")
