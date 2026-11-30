# Copyright 2026 Akretion - Raphaël Valyi <raphael.valyi@akretion.com.br>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""SOAP transport: envelope shape and return parsing (no network).

The transport itself needs an A1 certificate and the gateway, so what is proven
here is what can be proven offline: the SOAP 1.1 envelope carries the signed
lote unchanged, and a real return envelope is read into codes + protocol +
per-event receipts.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from lxml import etree

from esociallib import parse, render, sign
from esociallib.comunicacao import lote
from esociallib.transmissao import (
    ACTIONS,
    Transmissao,
    consulta_document,
    parse_response,
    soap_envelope,
)

SAMPLES = Path(__file__).parents[1] / "samples" / "v_s_01_03_00"


def _lote(certificate) -> bytes:
    cert_pem, key_pem = certificate
    signed = sign(render(parse(SAMPLES / "s1000_evtInfoEmpregador.xml")), cert_pem, key_pem)
    return lote([signed], "1", "12345678000199", codes=["S-1000"])


def _text_of(root, *names):
    current = root
    for name in names:
        current = next(
            child for child in current if etree.QName(child).localname == name
        )
    return current


def test_envelope_wraps_the_lote_untouched(certificate):
    payload = _lote(certificate)
    envelope = soap_envelope(payload, "enviar")
    root = etree.fromstring(envelope)
    body = root.find("{http://schemas.xmlsoap.org/soap/envelope/}Body")
    assert body is not None and len(body) == 1
    # the signed document goes in whole and untouched (re-serializing it would
    # invalidate the signature): same root, same lote, signature still there
    inner_root = body[0]
    assert etree.QName(inner_root).localname == "eSocial"
    assert inner_root.get("xmlns") or etree.QName(inner_root).namespace
    assert _text_of(inner_root, "envioLoteEventos").get("grupo") == "1"
    serialized = etree.tostring(inner_root)
    assert b"Signature" in serialized
    assert b"ID100000000000000" in serialized


def test_envelope_has_the_soapaction_of_the_wsdl(certificate):
    envelope = soap_envelope(_lote(certificate), "enviar")
    assert ACTIONS["enviar"].encode() in envelope
    header = etree.fromstring(envelope).find(
        "{http://schemas.xmlsoap.org/soap/envelope/}Header"
    )
    assert header is not None and len(header) == 1


def test_consulta_document_uses_the_schema_namespace():
    document = consulta_document("1.1.0000000000000000001", "1", "12345678000199")
    root = etree.fromstring(document)
    assert etree.QName(root).localname == "eSocial"
    assert etree.QName(root).namespace  # the XSD declares the namespace
    consulta = root[0]
    assert etree.QName(consulta).localname == "consultaLoteEventos"
    assert b"protocoloEnvio" in document


RETORNO_ENVIO = """<eSocial xmlns="http://www.esocial.gov.br/schema/lote/eventos/envio/retornoEnvio/v1_1_0">
  <retornoEnvioLoteEventos>
    <status>
      <cdResposta>201</cdResposta>
      <descResposta>Lote de eventos recebido com sucesso.</descResposta>
    </status>
    <dadosRecepcaoLote>
      <dhRecepcao>2026-11-30T03:20:00.000</dhRecepcao>
      <versaoAplicativoRecepcao>1.0.0</versaoAplicativoRecepcao>
      <protocoloEnvio>1.1.0000000000000002026</protocoloEnvio>
    </dadosRecepcaoLote>
  </retornoEnvioLoteEventos>
</eSocial>
"""

RETORNO_PROCESSAMENTO = """<eSocial xmlns="http://www.esocial.gov.br/schema/lote/eventos/envio/retornoProcessamento/v1_3_0">
  <retornoProcessamentoLoteEventos>
    <status>
      <cdResposta>201</cdResposta>
      <descResposta>Lote processado.</descResposta>
    </status>
    <dadosRecepcaoLote>
      <protocoloEnvio>1.1.0000000000000002026</protocoloEnvio>
    </dadosRecepcaoLote>
    <dadosProcessamentoLote>
      <retornoEventos>
        <evento Id="ID1123456780001992026113012000000001">
          <retornoEvento>
            <dadosRecibo><recibo>1.1.0000000000000000001</recibo></dadosRecibo>
            <status>
              <cdResposta>201</cdResposta>
              <descResposta>Evento recebido.</descResposta>
            </status>
          </retornoEvento>
        </evento>
        <evento Id="ID1123456780001992026113012000000002">
          <retornoEvento>
            <status>
              <cdResposta>301</cdResposta>
              <descResposta>Erro na validação do XML.</descResposta>
            </status>
          </retornoEvento>
        </evento>
      </retornoEventos>
    </dadosProcessamentoLote>
  </retornoProcessamentoLoteEventos>
</eSocial>
"""


def test_parse_retorno_envio():
    result = parse_response(RETORNO_ENVIO)
    assert result.cd_resposta == "201"
    assert result.protocolo == "1.1.0000000000000002026"
    assert result.dh_recepcao.startswith("2026-11-30")
    assert result.accepted


def test_parse_retorno_processamento_per_event():
    result = parse_response(RETORNO_PROCESSAMENTO)
    assert result.protocolo == "1.1.0000000000000002026"
    assert len(result.eventos) == 2
    assert result.eventos[0].recibo == "1.1.0000000000000000001"
    assert result.eventos[0].cd_resposta == "201"
    # a schema error is not retryable: only 4xx/5xx are
    assert result.eventos[1].cd_resposta == "301"
    assert "Erro na validação" in result.eventos[1].desc_resposta


def test_parse_response_accepts_a_soap_body():
    envelope = (
        b'<soapenv:Envelope xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/">'
        b"<soapenv:Body>" + RETORNO_ENVIO.encode() + b"</soapenv:Body></soapenv:Envelope>"
    )
    assert parse_response(envelope).protocolo == "1.1.0000000000000002026"


def test_unknown_ambiente_is_rejected():
    with pytest.raises(ValueError, match="ambiente"):
        Transmissao(ambiente="homologacao")


def test_urls_point_to_the_restricted_environment_by_default():
    client = Transmissao(ambiente="restrita", fake_certificate=True)
    assert "producaorestrita" in client.url_envio
    assert client.url_envio.endswith("WsEnviarLoteEventos.svc")
    assert client.url_consulta.endswith("WsConsultarLoteEventos.svc")
