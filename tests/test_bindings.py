"""The generated bindings must stay in sync with the vendored XSD package."""

from __future__ import annotations

import importlib
import re
from pathlib import Path

import pytest

from esociallib import EVENTS
from esociallib.api import BY_NAMESPACE
from esociallib.validation import SCHEMA_DIR

EVENT_XSDS = sorted(SCHEMA_DIR.glob("evt*.xsd"))


def test_the_schema_package_is_complete() -> None:
    """50 events + the chameleon tipos + the signature schema."""
    assert len(EVENT_XSDS) == 50
    assert (SCHEMA_DIR / "tipos.xsd").exists()
    assert (SCHEMA_DIR / "xmldsig-core-schema.xsd").exists()


def test_every_event_xsd_has_a_binding() -> None:
    bound = {spec.xsd for spec in EVENTS.values()}
    assert bound == {xsd.name for xsd in EVENT_XSDS}


def test_event_codes_are_unique_and_well_formed() -> None:
    assert len(EVENTS) == 50
    assert all(re.fullmatch(r"S-\d{4}", code) for code in EVENTS)


@pytest.mark.parametrize("code", sorted(EVENTS))
def test_root_class_matches_the_schema_namespace(code: str) -> None:
    """Each generated root must declare the namespace of its own XSD."""
    spec = EVENTS[code]
    root = spec.root_class()
    assert root.Meta.namespace == spec.namespace
    assert root.Meta.name == "eSocial"
    assert BY_NAMESPACE[spec.namespace] is spec


def test_no_event_root_shares_the_generic_name() -> None:
    """Without the class substitution 50 classes would all be named ESocial."""
    names = {spec.class_name for spec in EVENTS.values()}
    assert len(names) == len(EVENTS)
    assert "ESocial" not in names


def test_chameleon_tipos_types_are_not_degraded_to_str() -> None:
    """Regression guard for the one-run-for-every-event generation bug.

    ``tipos.xsd`` has no target namespace and is included by every event
    schema.  When all events are generated in a single xsdata run, xsdata
    deduplicates the chameleon types across namespaces and every reference
    falls back to ``str``: ``ideEvento``/``ideEmpregador`` become plain
    strings and the binding silently stops being a model of the schema.
    """
    bindings = Path(__file__).parents[1] / "esociallib" / "esocial" / "bindings"
    offenders = []
    for module in bindings.rglob("*.py"):
        text = module.read_text(encoding="utf-8")
        if "ide_evento: str = field(" in text or "ide_empregador: str = field(" in text:
            offenders.append(module.name)
    assert not offenders, f"chameleon tipos types degraded to str: {offenders}"


def test_every_generated_module_imports() -> None:
    for spec in EVENTS.values():
        module = importlib.import_module(spec.module)
        assert getattr(module, spec.class_name)
