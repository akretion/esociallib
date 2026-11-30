# Copyright 2026 Akretion - Raphaël Valyi <raphael.valyi@akretion.com.br>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""The lote envelope and the web service contract (SOAP 1.1 + mTLS)."""

from __future__ import annotations

from pathlib import Path

import pytest

from esociallib import parse, render, sign
from esociallib.comunicacao import (
    ENDPOINTS,
    MAX_EVENTS,
    endpoint,
    lote,
    validate_lote,
    wsdl,
)

SAMPLES = Path(__file__).parents[1] / "samples" / "v_s_01_03_00"


def _signed(name: str, certificate) -> bytes:
    cert_pem, key_pem = certificate
    return sign(render(parse(SAMPLES / name)), cert_pem, key_pem)


def test_lote_is_valid_for_one_signed_event(certificate):
    payload = lote([_signed("s1000_evtInfoEmpregador.xml", certificate)], "1", "12345678000199")
    assert validate_lote(payload) == []
    assert b"envioLoteEventos" in payload
    assert b"ideTransmissor" in payload


def test_lote_rejects_duplicate_ids(certificate):
    """xs:ID must be unique: the XSD catches it, we should say it clearly."""
    once = _signed("s1000_evtInfoEmpregador.xml", certificate)
    with pytest.raises(ValueError, match="duplicate"):
        lote([once, once], "1", "12345678000199")


def test_lote_limits(certificate):
    event = _signed("s3000_evtExclusao.xml", certificate)
    with pytest.raises(ValueError):
        lote([], "1", "12345678000199")
    with pytest.raises(ValueError):
        lote([event] * (MAX_EVENTS + 1), "1", "12345678000199")


def test_transmitter_defaults_to_the_employer(certificate):
    payload = lote([_signed("s3000_evtExclusao.xml", certificate)], "1", "12345678000199")
    assert payload.count(b"12345678000199") == 2  # ideEmpregador + ideTransmissor
    other = lote(
        [_signed("s3000_evtExclusao.xml", certificate)],
        "1",
        "12345678000199",
        transmissor=("1", "98765432000199"),
    )
    assert b"98765432000199" in other


def test_endpoints_and_wsdls_are_vendored():
    assert endpoint("enviar", "producao").startswith("https://")
    assert "producaorestrita" in endpoint("enviar", "restrita")
    for service in ("enviar", "consultar", "download", "identificadores"):
        assert wsdl(service).exists(), service
    assert set(ENDPOINTS) == {"producao", "restrita"}
