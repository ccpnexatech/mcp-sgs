"""Transporte Streamable HTTP para o conector remoto (fase 2).

Segurança (carta de fundação): TLS na borda (plataforma de hospedagem), validação de
Origin e Host, sem autenticação no degrau anônimo (logo, nenhum token é repassado),
cota por IP antes do núcleo, sem registro de lacunas no servidor remoto.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field

from mcp.server.transport_security import TransportSecuritySettings

from mcp_sgs.nucleo.lacunas import RegistroLacunas
from mcp_sgs.servidor import criar_servidor
from mcp_sgs.transporte.cota import ASGIApp, CotaAnonimaPorIP, MiddlewareCota


def _lista(variavel: str, padrao: list[str]) -> list[str]:
    bruto = os.environ.get(variavel, "")
    itens = [i.strip() for i in bruto.split(",") if i.strip()]
    return itens or padrao


@dataclass(frozen=True)
class ConfigHttp:
    host: str = "127.0.0.1"
    porta: int = 8000
    hosts_permitidos: list[str] = field(
        default_factory=lambda: ["127.0.0.1:*", "localhost:*", "[::1]:*"]
    )
    origens_permitidas: list[str] = field(
        default_factory=lambda: ["http://127.0.0.1:*", "http://localhost:*"]
    )
    cota_por_minuto: int = 30
    cota_por_dia: int = 1000
    confiar_proxy: bool = False

    @classmethod
    def do_ambiente(cls, host: str, porta: int) -> ConfigHttp:
        padrao = cls(host=host, porta=porta)
        return cls(
            host=host,
            porta=porta,
            hosts_permitidos=_lista("MCP_SGS_HOSTS_PERMITIDOS", padrao.hosts_permitidos),
            origens_permitidas=_lista("MCP_SGS_ORIGENS_PERMITIDAS", padrao.origens_permitidas),
            cota_por_minuto=int(os.environ.get("MCP_SGS_COTA_MINUTO", padrao.cota_por_minuto)),
            cota_por_dia=int(os.environ.get("MCP_SGS_COTA_DIA", padrao.cota_por_dia)),
            confiar_proxy=os.environ.get("MCP_SGS_CONFIAR_PROXY") == "1",
        )


def criar_app(config: ConfigHttp) -> ASGIApp:
    servidor = criar_servidor(lacunas=RegistroLacunas(ativo=False))
    seguranca = TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=config.hosts_permitidos,
        allowed_origins=config.origens_permitidas,
    )
    app = servidor.streamable_http_app(
        stateless_http=True,
        json_response=True,
        transport_security=seguranca,
        host=config.host,
    )
    cota = CotaAnonimaPorIP(por_minuto=config.cota_por_minuto, por_dia=config.cota_por_dia)
    return MiddlewareCota(app, cota, confiar_proxy=config.confiar_proxy)


def rodar(config: ConfigHttp) -> None:
    import uvicorn

    uvicorn.run(
        criar_app(config),
        host=config.host,
        port=config.porta,
        proxy_headers=False,
        server_header=False,
        log_level="info",
        access_log=False,  # sem IP em log (privacidade)
    )
