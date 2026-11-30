from __future__ import annotations

from dataclasses import dataclass, field

__NAMESPACE__ = (
    "http://www.esocial.gov.br/servicos/empregador/lote/eventos/envio/v1_1_0"
)


@dataclass(kw_only=True)
class EnviarLoteEventos:
    class Meta:
        namespace = "http://www.esocial.gov.br/servicos/empregador/lote/eventos/envio/v1_1_0"

    lote_eventos: None | EnviarLoteEventos.LoteEventos = field(
        default=None,
        metadata={
            "name": "loteEventos",
            "type": "Element",
        },
    )

    @dataclass(kw_only=True)
    class LoteEventos:
        any_element: None | object = field(
            default=None,
            metadata={
                "type": "Wildcard",
                "namespace": "##any",
            },
        )


@dataclass(kw_only=True)
class EnviarLoteEventosResponse:
    class Meta:
        namespace = "http://www.esocial.gov.br/servicos/empregador/lote/eventos/envio/v1_1_0"

    enviar_lote_eventos_result: (
        None | EnviarLoteEventosResponse.EnviarLoteEventosResult
    ) = field(
        default=None,
        metadata={
            "name": "EnviarLoteEventosResult",
            "type": "Element",
        },
    )

    @dataclass(kw_only=True)
    class EnviarLoteEventosResult:
        any_element: None | object = field(
            default=None,
            metadata={
                "type": "Wildcard",
                "namespace": "##any",
            },
        )


@dataclass(kw_only=True)
class ServicoEnviarLoteEventosEnviarLoteEventosInput:
    class Meta:
        name = "Envelope"
        namespace = "http://schemas.xmlsoap.org/soap/envelope/"

    body: ServicoEnviarLoteEventosEnviarLoteEventosInput.Body = field(
        metadata={
            "name": "Body",
            "type": "Element",
        }
    )

    @dataclass(kw_only=True)
    class Body:
        enviar_lote_eventos: EnviarLoteEventos = field(
            metadata={
                "name": "EnviarLoteEventos",
                "type": "Element",
                "namespace": "http://www.esocial.gov.br/servicos/empregador/lote/eventos/envio/v1_1_0",
            }
        )


@dataclass(kw_only=True)
class ServicoEnviarLoteEventosEnviarLoteEventosOutput:
    class Meta:
        name = "Envelope"
        namespace = "http://schemas.xmlsoap.org/soap/envelope/"

    body: ServicoEnviarLoteEventosEnviarLoteEventosOutput.Body = field(
        metadata={
            "name": "Body",
            "type": "Element",
        }
    )

    @dataclass(kw_only=True)
    class Body:
        enviar_lote_eventos_response: None | EnviarLoteEventosResponse = field(
            default=None,
            metadata={
                "name": "EnviarLoteEventosResponse",
                "type": "Element",
                "namespace": "http://www.esocial.gov.br/servicos/empregador/lote/eventos/envio/v1_1_0",
            },
        )
        fault: (
            None | ServicoEnviarLoteEventosEnviarLoteEventosOutput.Body.Fault
        ) = field(
            default=None,
            metadata={
                "name": "Fault",
                "type": "Element",
            },
        )

        @dataclass(kw_only=True)
        class Fault:
            faultcode: str = field(
                metadata={
                    "type": "Element",
                    "namespace": "",
                }
            )
            faultstring: str = field(
                metadata={
                    "type": "Element",
                    "namespace": "",
                }
            )
            faultactor: None | str = field(
                default=None,
                metadata={
                    "type": "Element",
                    "namespace": "",
                },
            )
            detail: None | str = field(
                default=None,
                metadata={
                    "type": "Element",
                    "namespace": "",
                },
            )


class ServicoEnviarLoteEventosEnviarLoteEventos:
    uri = "#WsEnviarLoteEventos_policy"
    style = "document"
    location = "endereco_ambiente_acessar_envio"
    transport = "http://schemas.xmlsoap.org/soap/http"
    soap_action = "http://www.esocial.gov.br/servicos/empregador/lote/eventos/envio/v1_1_0/ServicoEnviarLoteEventos/EnviarLoteEventos"
    input = ServicoEnviarLoteEventosEnviarLoteEventosInput
    output = ServicoEnviarLoteEventosEnviarLoteEventosOutput
