"""Testes da camada de cota e do transporte HTTP (ASGI direto, sem rede)."""

from __future__ import annotations

import json
from typing import Any

import anyio
import pytest

from mcp_sgs.transporte.cota import CotaAnonimaPorIP, Degrau, MiddlewareCota
from mcp_sgs.transporte.http import ConfigHttp, criar_app


def requisicao(
    app: Any, corpo: bytes, cabecalhos: list[tuple[bytes, bytes]], ip: str = "10.0.0.1"
) -> tuple[int, dict[bytes, bytes], bytes]:
    enviados: list[dict[str, Any]] = []
    entregue = False

    async def receive() -> dict[str, Any]:
        nonlocal entregue
        if not entregue:
            entregue = True
            return {"type": "http.request", "body": corpo, "more_body": False}
        await anyio.sleep(3600)
        return {"type": "http.disconnect"}

    async def send(mensagem: dict[str, Any]) -> None:
        enviados.append(mensagem)

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": "/mcp",
        "raw_path": b"/mcp",
        "query_string": b"",
        "root_path": "",
        "headers": cabecalhos,
        "client": (ip, 5000),
        "server": ("127.0.0.1", 8000),
    }

    async def rodar() -> None:
        with anyio.fail_after(10):
            if hasattr(app, "router"):
                async with app.router.lifespan_context(app):
                    await app(scope, receive, send)
            else:
                await app(scope, receive, send)

    anyio.run(rodar)
    inicio = next(m for m in enviados if m["type"] == "http.response.start")
    corpo_resp = b"".join(m.get("body", b"") for m in enviados if m["type"] == "http.response.body")
    return inicio["status"], dict(inicio.get("headers", [])), corpo_resp


async def app_ok(scope: Any, receive: Any, send: Any) -> None:
    await send({"type": "http.response.start", "status": 200, "headers": []})
    await send({"type": "http.response.body", "body": b"ok"})


def test_cota_por_minuto_e_por_dia() -> None:
    tempo = [0.0]
    cota = CotaAnonimaPorIP(por_minuto=2, por_dia=3, relogio=lambda: tempo[0])
    assert cota.consumir("1.1.1.1", Degrau.ANONIMO).permitido
    assert cota.consumir("1.1.1.1", Degrau.ANONIMO).permitido
    negado = cota.consumir("1.1.1.1", Degrau.ANONIMO)
    assert not negado.permitido and negado.tentar_de_novo_em_s == 61
    assert cota.consumir("2.2.2.2", Degrau.ANONIMO).permitido  # outro IP, outra conta
    tempo[0] = 61.0
    assert cota.consumir("1.1.1.1", Degrau.ANONIMO).permitido
    tempo[0] = 200.0
    assert not cota.consumir("1.1.1.1", Degrau.ANONIMO).permitido  # 3 no dia
    tempo[0] = 86401.0
    assert cota.consumir("1.1.1.1", Degrau.ANONIMO).permitido


def test_degraus_desligados_negam() -> None:
    cota = CotaAnonimaPorIP()
    assert not cota.consumir("1.1.1.1", Degrau.CHAVE_GRATUITA).permitido
    assert not cota.consumir("1.1.1.1", Degrau.PAGO).permitido


def test_ip_nunca_fica_em_claro() -> None:
    cota = CotaAnonimaPorIP()
    cota.consumir("203.0.113.9", Degrau.ANONIMO)
    assert all("203.0.113.9" not in k for k in cota._registros)
    assert CotaAnonimaPorIP().pseudonimo("x") != cota.pseudonimo("x")  # segredo por processo


def test_middleware_devolve_429_com_retry_after() -> None:
    app = MiddlewareCota(app_ok, CotaAnonimaPorIP(por_minuto=1))
    status, cab, _ = requisicao(app, b"", [])
    assert status == 200 and cab[b"x-ratelimit-remaining"] == b"0"
    status, cab, corpo = requisicao(app, b"", [])
    assert status == 429 and b"retry-after" in cab
    assert json.loads(corpo)["erro"] == "limite_de_uso"


def test_middleware_so_confia_em_proxy_quando_configurado() -> None:
    falso = [(b"x-forwarded-for", b"9.9.9.9")]
    sem_proxy = MiddlewareCota(app_ok, CotaAnonimaPorIP(por_minuto=1))
    requisicao(sem_proxy, b"", falso, ip="10.0.0.1")
    assert requisicao(sem_proxy, b"", [(b"x-forwarded-for", b"8.8.8.8")], ip="10.0.0.1")[0] == 429
    com_proxy = MiddlewareCota(app_ok, CotaAnonimaPorIP(por_minuto=1), confiar_proxy=True)
    requisicao(com_proxy, b"", falso, ip="10.0.0.1")
    assert requisicao(com_proxy, b"", [(b"x-forwarded-for", b"8.8.8.8")], ip="10.0.0.1")[0] == 200


INIT = json.dumps(
    {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2025-11-25",
            "capabilities": {},
            "clientInfo": {"name": "teste", "version": "1"},
        },
    }
).encode()
CABECALHOS = [
    (b"content-type", b"application/json"),
    (b"accept", b"application/json, text/event-stream"),
]


@pytest.fixture
def app_http() -> Any:
    return criar_app(ConfigHttp())


def test_http_inicializa_com_host_local(app_http: Any) -> None:
    status, _, corpo = requisicao(app_http._app, INIT, [*CABECALHOS, (b"host", b"127.0.0.1:8000")])
    assert status == 200
    assert json.loads(corpo)["result"]["serverInfo"]["name"] == "mcp-sgs"


@pytest.mark.parametrize(
    "extra",
    [
        [(b"host", b"evil.example:80")],
        [(b"host", b"127.0.0.1:8000"), (b"origin", b"https://evil.example")],
    ],
)
def test_http_recusa_host_ou_origem_estranhos(
    app_http: Any, extra: list[tuple[bytes, bytes]]
) -> None:
    status, _, _ = requisicao(app_http._app, INIT, [*CABECALHOS, *extra])
    assert status in (400, 403, 421)


def test_config_do_ambiente(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MCP_SGS_HOSTS_PERMITIDOS", "sgs.exemplo.org, outro.org")
    monkeypatch.setenv("MCP_SGS_COTA_MINUTO", "5")
    monkeypatch.setenv("MCP_SGS_CONFIAR_PROXY", "1")
    c = ConfigHttp.do_ambiente("0.0.0.0", 9000)  # noqa: S104
    assert c.hosts_permitidos == ["sgs.exemplo.org", "outro.org"]
    assert c.cota_por_minuto == 5 and c.confiar_proxy and c.porta == 9000
