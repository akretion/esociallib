# Copyright 2026 Akretion - Raphaël Valyi <raphael.valyi@akretion.com.br>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""The eSocial lote (batch envelope) and the web service contract.

Transmission is **SOAP 1.1**, `document`/`literal`, over HTTPS with **mutual TLS**
— the service policy says it out loud:
``<sp:HttpsToken RequireClientCertificate="true"/>``. There is no REST API.

The four services, from the official "Pacote de Comunicação v1.6" (the WSDLs and
the envelope XSDs are vendored in ``esocial/comunicacao/v1_6_alfa/`` because the
live ``?wsdl`` endpoints require a client certificate to answer):

==============================  ========================================  ============================
service                          operation                                WSDL
==============================  ========================================  ============================
``WsEnviarLoteEventos``          ``EnviarLoteEventos``                    ``LoteEventos/...-v1_1_0``
``WsConsultarLoteEventos``       ``ConsultarLoteEventos``                 ``LoteEventos/...-v1_1_0``
``WsSolicitarDownloadEventos``   ``SolicitarDownloadEventosPorNrRecibo``  ``Eventos/...-v1_0_0``
                                 ``SolicitarDownloadEventosPorId``
``WsConsultarIdentificadores``   ``ConsultarIdentificadoresEventos*``     ``Eventos/...-v1_0_0``
==============================  ========================================  ============================

The WSDL leaves the address as the literal placeholder
``endereco_ambiente_acessar_envio``: the real base is per environment, see
``ENDPOINTS``. Production is ``webservices.esocial.gov.br``; the restricted
(homologation) environment is ``webservices.producaorestrita.esocial.gov.br``
and it is where events must be proved first.

A lote carries 1..50 events of the same employer, each already signed::

    from esociallib import render, sign
    from esociallib.comunicacao import lote, validate_lote

    payload = lote([sign(render(doc), cert, key) for doc in docs], "1", "12345678000199")
    assert validate_lote(payload) == []
"""

from __future__ import annotations

from pathlib import Path
from typing import Final, Iterable

from lxml import etree

VERSION: Final = "v1_6_alfa"
DIR: Final = Path(__file__).parent / "esocial" / "comunicacao" / VERSION

NS: Final = "http://www.esocial.gov.br/schema/lote/eventos/envio/v1_1_1"
MAX_EVENTS: Final = 50
"""eSocial accepts 1..50 events per lote."""

ENDPOINTS: Final = {
    "producao": (
        "https://webservices.esocial.gov.br/servicos/empregador"
    ),
    "restrita": (
        "https://webservices.producaorestrita.esocial.gov.br/servicos/empregador"
    ),
}

PATHS: Final = {
    "enviar": "/enviarloteeventos/WsEnviarLoteEventos.svc",
    "consultar": "/consultarloteeventos/WsConsultarLoteEventos.svc",
    "download": "/solicitardownloadeventos/WsSolicitarDownloadEventos.svc",
    "identificadores": "/consultaridentificadoreseventos/WsConsultarIdentificadoresEventos.svc",
}


def endpoint(service: str, environment: str = "restrita") -> str:
    """HTTPS URL of a service (``enviar``, ``consultar``, ``download``, ``identificadores``)."""
    return ENDPOINTS[environment] + PATHS[service]


def wsdl(name: str) -> Path:
    """Path of a vendored WSDL (``enviar``, ``consultar``, ``download``, ``identificadores``)."""
    matches = {
        "enviar": "WSDL/LoteEventos/WsEnviarLoteEventos-v1_1_0.wsdl",
        "consultar": "WSDL/LoteEventos/WsConsultarLoteEventos-v1_1_0.wsdl",
        "download": "WSDL/Eventos/WsSolicitarDownloadEventos-v1_0_0.wsdl",
        "identificadores": (
            "WSDL/Eventos/WsConsultarIdentificadoresEventos-v1_0_0.wsdl"
        ),
    }
    try:
        return DIR / matches[name]
    except KeyError:
        raise KeyError(f"unknown service {name!r}: {sorted(matches)}") from None


LOTE_GROUPS: Final = {
    1: "Eventos de tabela (S-1000..S-1099)",
    2: "Eventos não periódicos (S-2190..S-2418)",
    3: "Eventos periódicos (S-1200..S-1299)",
}
"""A lote carries events of ONE group only (the ``grupo`` attribute of the XSD,
whose semantics come from the MOD): the gateway rejects a mixed lote."""


def lote_group(code: str) -> int | None:
    """eSocial lote group of an event (``None`` when it is not derivable).

    S-3000 (exclusão) inherits the group of the event it excludes, and the
    totalizers are *received*, not sent: for those the caller passes ``grupo``
    explicitly rather than us guessing.
    """
    number = int(code.replace("S-", ""))
    if 1000 <= number <= 1099:
        return 1
    if 2190 <= number <= 2499:
        return 2
    if 1100 <= number <= 2099:
        return 3
    return None


def _q(tag: str) -> str:
    return f"{{{NS}}}{tag}"


def lote(
    events: Iterable[bytes | str],
    tp_insc: str,
    nr_insc: str,
    transmissor: tuple[str, str] | None = None,
    grupo: int | None = None,
    codes: Iterable[str] | None = None,
) -> bytes:
    """Wrap already-signed events in the ``envioLoteEventos`` envelope.

    Each event keeps its own ``Id`` (the ``evt`` attribute the schema requires);
    the ``evento`` wrapper repeats it, which is what the gateway correlates the
    receipts with.
    """
    events = [
        event.encode() if isinstance(event, str) else event for event in events
    ]
    if not 1 <= len(events) <= MAX_EVENTS:
        raise ValueError(f"a lote carries 1..{MAX_EVENTS} events, got {len(events)}")

    if grupo is None:
        if codes is None:
            raise ValueError(
                "pass `codes` (the event codes, e.g. ['S-1000']) or `grupo`: "
                "a lote must be homogeneous and S-3000 has no group of its own"
            )
        groups = {lote_group(code) for code in codes}
        if None in groups or len(groups) != 1:
            raise ValueError(
                f"cannot derive one lote group from {list(codes)}: pass `grupo`"
            )
        grupo = groups.pop()
    if grupo not in LOTE_GROUPS:
        raise ValueError(f"invalid lote grupo {grupo}: {sorted(LOTE_GROUPS)}")

    root = etree.Element(_q("eSocial"), nsmap={None: NS})
    envio = etree.SubElement(root, _q("envioLoteEventos"))
    envio.set("grupo", str(grupo))
    empregador = etree.SubElement(envio, _q("ideEmpregador"))
    etree.SubElement(empregador, _q("tpInsc")).text = str(tp_insc)
    etree.SubElement(empregador, _q("nrInsc")).text = nr_insc
    # ideTransmissor is MANDATORY in the envelope (v1_1_1): when the employer
    # transmits directly, the transmitter is the employer itself.
    tp_transmissor, nr_transmissor = transmissor or (tp_insc, nr_insc)
    node = etree.SubElement(envio, _q("ideTransmissor"))
    etree.SubElement(node, _q("tpInsc")).text = str(tp_transmissor)
    etree.SubElement(node, _q("nrInsc")).text = nr_transmissor

    identifiers = [_event_id(etree.fromstring(payload)) for payload in events]
    if len(set(identifiers)) != len(identifiers):
        raise ValueError("duplicate Id in the lote: xs:ID must be unique")

    eventos = etree.SubElement(envio, _q("eventos"))
    for payload in events:
        inner = etree.fromstring(payload)
        identifier = _event_id(inner)
        evento = etree.SubElement(eventos, _q("evento"))
        evento.set("Id", identifier)
        evento.append(inner)
    return etree.tostring(root, xml_declaration=True, encoding="UTF-8")


def _event_id(document: etree._Element) -> str:
    """The ``Id`` of the event (on ``evtXxx`` or, if absent, on the root)."""
    for element in document.iter():
        identifier = element.get("Id")
        if identifier:
            return identifier
    raise ValueError("the event has no Id attribute: sign it before batching")


def validate_lote(xml: bytes | str) -> list[str]:
    """Validate a lote against the official envelope XSD (returns the errors)."""
    if isinstance(xml, str):
        xml = xml.encode()
    schema = etree.XMLSchema(
        etree.parse(str(DIR / "XSD/LoteEventos/Envio/EnvioLoteEventos-v1_1_1.xsd"))
    )
    document = etree.fromstring(xml)
    schema.validate(document)
    return [str(error) for error in schema.error_log]
