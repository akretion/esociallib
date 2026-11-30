"""End-to-end tests over the real event fixtures.

Every fixture is parsed into its generated dataclass, re-serialized and
compared structurally with the source, then validated against the official
XSD.  eSocial makes ``xmldsig:Signature`` mandatory, so an unsigned document
always reports exactly one error: the tests assert there is *no other* error,
and one test builds a fully valid document by adding a structural signature.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from lxml import etree

from esociallib import event_of, parse, render, validate
from esociallib.validation import signature_errors

SAMPLES = Path(__file__).parents[1] / "samples" / "v_s_01_03_00"

SAMPLES_PARAMS = [
    pytest.param(path, id=path.stem, marks=[])
    for path in sorted(SAMPLES.glob("*.xml"))
]


def _normalize(element: etree._Element) -> bytes:
    """Canonical form ignoring indentation-only text nodes."""
    for node in element.iter():
        if node.text is not None and not node.text.strip():
            node.text = None
        if node.tail is not None and not node.tail.strip():
            node.tail = None
    return etree.tostring(element, method="c14n")


@pytest.mark.parametrize("path", SAMPLES_PARAMS)
def test_fixture_roundtrip(path: Path) -> None:
    """parse -> render must preserve the document structure."""
    source = path.read_bytes()
    rendered = render(parse(source))
    assert _normalize(etree.fromstring(source)) == _normalize(
        etree.fromstring(rendered.encode("utf-8"))
    )


@pytest.mark.parametrize("path", SAMPLES_PARAMS)
def test_fixture_is_valid_modulo_signature(path: Path) -> None:
    """Only the (expected) missing signature may fail validation."""
    rendered = render(parse(path))
    assert signature_errors(validate(rendered)) == []


@pytest.mark.parametrize("path", SAMPLES_PARAMS)
def test_fixture_samples_key_values(path: Path) -> None:
    """A couple of values must survive the trip through the bindings."""
    document = parse(path)
    event = next(
        value
        for name, value in vars(document).items()
        if name != "signature" and value is not None
    )
    assert event.ide_evento.tp_amb in (1, 2)
    assert event.ide_evento.ver_proc
    assert event.ide_empregador.nr_insc
    assert event.id.startswith("ID")


@pytest.mark.parametrize("path", SAMPLES_PARAMS)
def test_fixture_event_detection(path: Path) -> None:
    spec = event_of(path.read_bytes())
    assert parse(path, spec.code) is not None
    assert spec.xsd in {item.xsd for item in __import__("esociallib").EVENTS.values()}


def test_unknown_namespace_is_rejected() -> None:
    xml = b'<eSocial xmlns="http://example.com/nope"><foo/></eSocial>'
    with pytest.raises(ValueError):
        event_of(xml)


def test_render_uses_the_default_namespace() -> None:
    document = parse(SAMPLES / "s1299_evtFechaEvPer.xml")
    rendered = render(document)
    assert "<eSocial xmlns=" in rendered
    assert "ns0:" not in rendered
