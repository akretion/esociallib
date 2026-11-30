# Copyright 2026 Akretion - Raphaël Valyi <raphael.valyi@akretion.com.br>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""SOAP transport for the eSocial lote services (proof of concept).

The contract is SOAP 1.1 document/literal over mutual TLS (see
``comunicacao.py`` for where the WSDLs come from and why the ``grupo`` of a lote
matters). This module only does the two operations a company needs:

* ``Transmissao.enviar(lote_xml)``    -> protocolo do lote
* ``Transmissao.consultar(protocolo)``-> per-event results

HTTP is delegated to `brazil-fiscal-client` when it is installed: it already
knows how to mount the PKCS#12 adapter on a session and how to retry the 5xx,
and it is the same code path the fiscal documents use. It is imported lazily so
the bindings stay usable without it (and the Odoo module does not have to depend
on it until someone wants to transmit).

The SOAP body is the ``<eSocial>`` document we already build in Python
(``comunicacao.lote``) — no re-serialization of the signed XML, therefore no
risk of invalidating a signature.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from lxml import etree

from esociallib.comunicacao import DIR, ENDPOINTS, PATHS

SOAP11: str = "http://schemas.xmlsoap.org/soap/envelope/"
XSI: str = "http://www.w3.org/2001/XMLSchema-instance"

# soapAction of each operation, as declared by the WSDLs (wsaw:Action)
ACTIONS: dict[str, str] = {
    "enviar": (
        "http://www.esocial.gov.br/servicos/empregador/lote/eventos/envio/v1_1_0"
        "/ServicoEnviarLoteEventos/EnviarLoteEventos"
    ),
    "consultar": (
        "http://www.esocial.gov.br/servicos/empregador/lote/eventos/consulta/v1_1_0"
        "/ServicoConsultarLoteEventos/ConsultarLoteEventos"
    ),
}


def _namespace(xsd: str) -> str:
    """targetNamespace of a vendored XSD (single source: the schema itself)."""
    path = Path(DIR) / xsd
    return etree.parse(str(path)).getroot().get("targetNamespace")


def soap_envelope(body: bytes | str, action: str) -> bytes:
    """Wrap an ``<eSocial>`` document in a SOAP 1.1 envelope."""
    if isinstance(body, str):
        body = body.encode()
    inner = etree.fromstring(body)
    envelope = etree.Element(f"{{{SOAP11}}}Envelope", nsmap={"soapenv": SOAP11})
    header = etree.SubElement(envelope, f"{{{SOAP11}}}Header")
    etree.SubElement(header, "Action", nsmap={None: ACTIONS[action]}).text = ACTIONS[
        action
    ]
    soap_body = etree.SubElement(envelope, f"{{{SOAP11}}}Body")
    soap_body.append(inner)
    return etree.tostring(envelope, xml_declaration=True, encoding="UTF-8")


def consulta_document(protocolo: str, tp_insc: str, nr_insc: str) -> bytes:
    """The ``consultaLoteEventos`` request for a lote protocol."""
    ns = _namespace("XSD/LoteEventos/Consulta/ConsultaLoteEventos-v1_0_0.xsd")
    root = etree.Element(f"{{{ns}}}eSocial", nsmap={None: ns})
    consulta = etree.SubElement(root, f"{{{ns}}}consultaLoteEventos")
    etree.SubElement(consulta, f"{{{ns}}}protocoloEnvio").text = protocolo
    return etree.tostring(root, xml_declaration=True, encoding="UTF-8")


@dataclass
class EventoResult:
    """One ``retornoEvento`` of a processed lote."""

    event_id: str
    recibo: str = ""
    cd_resposta: str = ""
    desc_resposta: str = ""


@dataclass
class LoteResult:
    """Status of a lote, either just received or processed."""

    cd_resposta: str = ""
    desc_resposta: str = ""
    protocolo: str = ""
    dh_recepcao: str = ""
    ocorrencias: list[str] = field(default_factory=list)
    eventos: list[EventoResult] = field(default_factory=list)
    raw: bytes = b""

    @property
    def accepted(self) -> bool:
        """True when the gateway took the lote (eSocial answers 2xx).

        The families: 2xx received/accepted, 3xx layout (not retryable), 4xx
        business rule (not retryable, fix the data), 5xx server side (retry).
        """
        return self.cd_resposta.startswith("2")


def _local(element) -> str:
    return etree.QName(element).localname


def _child(node, name: str):
    """First direct child with this local name (namespaces ignored)."""
    if node is None:
        return None
    for child in node:
        if _local(child) == name:
            return child
    return None


def _path(node, *names: str):
    """Descend by local name, ignoring namespaces."""
    current = node
    for name in names:
        current = _child(current, name)
        if current is None:
            return None
    return current


def _text(node, *names: str) -> str:
    found = _path(node, *names)
    return (found.text or "").strip() if found is not None else ""


def parse_response(xml: bytes | str) -> LoteResult:
    """Read a ``retornoEnvio`` or ``retornoProcessamento`` envelope.

    Namespaces are ignored on purpose: the gateway answers with the layout
    version of the moment (and the published ConsultaLoteEventos XSD even
    declares a surprising targetNamespace), while we only need the codes, the
    protocol and the per-event receipts.
    """
    if isinstance(xml, str):
        xml = xml.encode()
    root = etree.fromstring(xml)
    if _local(root) == "Envelope":
        body = _child(root, "Body")
        root = _child(body, "eSocial") if body is not None else None
        if root is None:
            return LoteResult()

    result = LoteResult(raw=xml)
    retorno = None
    for child in root if root is not None else []:
        if _local(child) in {
            "retornoEnvioLoteEventos",
            "retornoProcessamentoLoteEventos",
        }:
            retorno = child
            break
    if retorno is None:
        return result

    result.cd_resposta = _text(retorno, "status", "cdResposta")
    result.desc_resposta = _text(retorno, "status", "descResposta")
    result.protocolo = _text(retorno, "dadosRecepcaoLote", "protocoloEnvio")
    result.dh_recepcao = _text(retorno, "dadosRecepcaoLote", "dhRecepcao")

    ocorrencias = _path(retorno, "ocorrencias") or _path(
        retorno, "dadosProcessamentoLote", "ocorrencias"
    )
    for ocorrencia in ocorrencias if ocorrencias is not None else []:
        codigo = _text(ocorrencia, "codigo")
        descricao = _text(ocorrencia, "descricao")
        result.ocorrencias.append(f"{codigo}: {descricao}".strip(": "))

    eventos = _path(retorno, "dadosProcessamentoLote", "retornoEventos")
    for evento in eventos if eventos is not None else []:
        if _local(evento) != "evento":
            continue
        entry = EventoResult(event_id=(evento.get("Id") or "").strip())
        entry.recibo = _text(evento, "retornoEvento", "dadosRecibo", "recibo")
        entry.cd_resposta = _text(evento, "retornoEvento", "status", "cdResposta")
        entry.desc_resposta = _text(evento, "retornoEvento", "status", "descResposta")
        result.eventos.append(entry)
    return result


class Transmissao:
    """Send an envelope to production or to the restricted environment.

    ``pkcs12_data``/``pkcs12_password`` are the A1 certificate of the employer
    (the same e-CNPJ as the fiscal documents). ``fake_certificate=True`` lets the
    transport be exercised without a certificate (nothing is trusted, but the
    plumbing and the parsing are the real ones).
    """

    def __init__(
        self,
        ambiente: str = "restrita",
        pkcs12_data: bytes | None = None,
        pkcs12_password: str = "",
        fake_certificate: bool = False,
        timeout: float = 30.0,
        verify_ssl: bool = False,
    ):
        if ambiente not in ENDPOINTS:
            raise ValueError(f"unknown ambiente {ambiente!r}: {sorted(ENDPOINTS)}")
        self.ambiente = ambiente
        self.pkcs12_data = pkcs12_data
        self.pkcs12_password = pkcs12_password
        self.fake_certificate = fake_certificate
        self.timeout = timeout
        self.verify_ssl = verify_ssl

    @property
    def url_envio(self) -> str:
        return ENDPOINTS[self.ambiente] + PATHS["enviar"]

    @property
    def url_consulta(self) -> str:
        return ENDPOINTS[self.ambiente] + PATHS["consultar"]

    def _client(self):
        """(client, session) of brazil-fiscal-client, or (None, None)."""
        if not self.pkcs12_data and not self.fake_certificate:
            return None, None
        try:
            from brazil_fiscal_client.fiscal_client import FiscalClient
        except ImportError:
            return None, None
        client = FiscalClient(
            ambiente="2" if self.ambiente == "restrita" else "1",
            versao="1.1.0",
            pkcs12_data=self.pkcs12_data or b"",
            pkcs12_password=self.pkcs12_password,
            verify_ssl=self.verify_ssl,
            timeout=self.timeout,
            fake_certificate=self.fake_certificate,
            soap12_envelope=False,
        )
        return client, getattr(client, "session", None)

    def _post(self, url: str, payload: bytes) -> bytes:
        """POST the SOAP envelope.

        With `brazil-fiscal-client` we reuse its session/PKCS#12 mounting; it
        exposes no ``send_raw`` yet, so ``_post`` (its raw-body entry point) is
        used deliberately instead of duplicating the adapter logic here.
        """
        client, session = self._client()
        if client is not None:
            return client._post(  # noqa: SLF001 - see the docstring above
                url, data=payload.decode("utf-8"), headers=self._headers()
            )
        import requests

        response = requests.post(
            url,
            data=payload,
            headers=self._headers(),
            timeout=self.timeout,
            verify=self.verify_ssl,
            cert=(
                (self.pkcs12_data, self.pkcs12_password)
                if self.pkcs12_data
                else None
            ),
        )
        response.raise_for_status()
        return response.content

    def _headers(self) -> dict[str, str]:
        return {
            "Content-Type": "text/xml; charset=utf-8",
            "SOAPAction": ACTIONS["enviar"],
        }

    def enviar(self, lote_xml: bytes | str) -> LoteResult:
        payload = soap_envelope(lote_xml, "enviar")
        return parse_response(self._post(self.url_envio, payload))

    def consultar(self, protocolo: str, tp_insc: str = "1", nr_insc: str = "") -> LoteResult:
        document = consulta_document(protocolo, tp_insc, nr_insc)
        payload = soap_envelope(document, "consultar")
        headers = self._headers()
        headers["SOAPAction"] = ACTIONS["consultar"]
        client, _session = self._client()
        if client is not None:
            response = client._post(  # noqa: SLF001
                self.url_consulta, data=payload.decode("utf-8"), headers=headers
            )
        else:
            import requests

            raw = requests.post(
                self.url_consulta,
                data=payload,
                headers=headers,
                timeout=self.timeout,
                verify=self.verify_ssl,
            )
            raw.raise_for_status()
            response = raw.content
        return parse_response(response)
