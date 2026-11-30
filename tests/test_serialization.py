# Copyright 2026 Akretion - Raphaël Valyi <raphael.valyi@akretion.com.br>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Serialization of the events the business module (l10n_br_esocial) ships.

Two different guarantees:

* **construct** an event from the generated dataclasses (not from a parsed
  fixture), render it, and get a document the official XSD accepts — that is
  exactly what the Odoo models will do, field by field;
* each shipped event has a fixture that round-trips and becomes *fully* valid
  once signed (the XSD makes ``Signature`` mandatory, so no unsigned document
  can ever be valid).
"""

from __future__ import annotations

import importlib
import re
from pathlib import Path

import pytest

from esociallib.api import event, event_of, parse, render
from esociallib.assinatura import sign
from esociallib.validation import validate

SAMPLES = Path(__file__).parents[1] / "samples" / "v_s_01_03_00"

# the events wired in l10n_br_esocial, most common first
SHIPPED = [
    ("S-1000", "s1000_evtInfoEmpregador.xml"),
    ("S-1005", "s1005_evtTabEstab.xml"),
    ("S-1010", "s1010_evtTabRubrica.xml"),
    ("S-1020", "s1020_evtTabLotacao.xml"),
    ("S-1070", "s1070_evtTabProcesso.xml"),
    ("S-1200", "s1200_evtRemun.xml"),
    ("S-1210", "s1210_evtPgtos.xml"),
    ("S-1299", "s1299_evtFechaEvPer.xml"),
    ("S-2200", "s2200_evtAdmissao.xml"),
    ("S-2299", "s2299_evtDeslig.xml"),
    ("S-3000", "s3000_evtExclusao.xml"),
]


@pytest.mark.parametrize(("code", "name"), SHIPPED, ids=[c for c, _ in SHIPPED])
def test_shipped_event_roundtrip_then_signed_is_valid(code, name, certificate):
    path = SAMPLES / name
    assert (path).exists(), name
    source = path.read_bytes()
    assert event_of(source) == event(code)

    rendered = render(parse(path))
    errors = validate(rendered)
    # everything but the signature is fine before signing
    assert errors and all("Signature" in error for error in errors), errors

    cert_pem, key_pem = certificate
    signed = sign(rendered, cert_pem, key_pem)
    assert validate(signed) == [], f"{code}: {validate(signed)}"


def test_construct_s3000_field_by_field(certificate):
    """Build the smallest real event from the bindings, as the Odoo model will."""
    module = importlib.import_module(event("S-3000").module)
    root = module.Esocial3000
    document = root(
        evt_exclusao=root.EvtExclusao(
            ide_evento=module.TIdeEventoExclusao(
                tp_amb="2", proc_emi="1", ver_proc="1.0"
            ),
            ide_empregador=module.TIdeEmpregadorExclusao(
                tp_insc="1", nr_insc="12345678000199"
            ),
            info_exclusao=root.EvtExclusao.InfoExclusao(
                tp_evento="S-1200", nr_rec_evt="1.1." + "0" * 19
            ),
            id="ID1123456780001992026113012000000001",
        )
    )
    xml = render(document)
    assert "<tpEvento>S-1200</tpEvento>" in xml
    assert validate(xml)  # only the signature is missing
    cert_pem, key_pem = certificate
    assert validate(sign(xml, cert_pem, key_pem)) == []


def test_render_keeps_the_schema_element_order():
    """The XSD is an xs:sequence: order comes from the dataclass, not the caller."""
    xml = render(parse(SAMPLES / "s3000_evtExclusao.xml"))
    order = [
        tag
        for tag in re.findall(r"<(\w+)>", xml)
        if tag in {"ideEvento", "ideEmpregador", "infoExclusao"}
    ]
    assert order == ["ideEvento", "ideEmpregador", "infoExclusao"]
