"""Camada de cota entre a porta HTTP e o núcleo (fase 2).

Degraus previstos na carta: anônimo (limite por IP), chave gratuita e pago. Só o
degrau anônimo está ligado. Os outros existem como nomes para que a interface não
mude quando forem ativados com demanda revelada.

Privacidade: o IP nunca é guardado em claro. A contagem usa um HMAC do IP com um
segredo aleatório por processo, que some quando o processo reinicia. Nada é gravado
em disco.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import threading
import time
from collections import deque
from collections.abc import Awaitable, Callable, MutableMapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Protocol

Scope = MutableMapping[str, Any]
Message = MutableMapping[str, Any]
Receive = Callable[[], Awaitable[Message]]
Send = Callable[[Message], Awaitable[None]]
ASGIApp = Callable[[Scope, Receive, Send], Awaitable[None]]


class Degrau(StrEnum):
    ANONIMO = "anonimo"
    CHAVE_GRATUITA = "chave_gratuita"  # fase 4, desligado
    PAGO = "pago"  # só com demanda revelada, desligado


@dataclass(frozen=True)
class Decisao:
    permitido: bool
    restante_minuto: int
    restante_dia: int
    tentar_de_novo_em_s: int = 0


class Cota(Protocol):
    def consumir(self, identidade: str, degrau: Degrau) -> Decisao: ...


class CotaAnonimaPorIP:
    """Janela deslizante por minuto e por dia, em memória."""

    def __init__(
        self,
        por_minuto: int = 30,
        por_dia: int = 1000,
        relogio: Callable[[], float] = time.monotonic,
    ) -> None:
        self._por_minuto = por_minuto
        self._por_dia = por_dia
        self._relogio = relogio
        self._segredo = secrets.token_bytes(32)
        self._registros: dict[str, deque[float]] = {}
        self._trava = threading.Lock()

    def pseudonimo(self, ip: str) -> str:
        return hmac.new(self._segredo, ip.encode(), hashlib.sha256).hexdigest()[:32]

    def consumir(self, identidade: str, degrau: Degrau) -> Decisao:
        if degrau != Degrau.ANONIMO:
            return Decisao(False, 0, 0)
        chave = self.pseudonimo(identidade)
        agora = self._relogio()
        with self._trava:
            fila = self._registros.setdefault(chave, deque())
            while fila and agora - fila[0] >= 86400:
                fila.popleft()
            no_minuto = sum(1 for t in fila if agora - t < 60)
            if len(fila) >= self._por_dia:
                return Decisao(False, 0, 0, int(86400 - (agora - fila[0])) + 1)
            if no_minuto >= self._por_minuto:
                primeiro = next(t for t in fila if agora - t < 60)
                return Decisao(
                    False, 0, self._por_dia - len(fila), int(60 - (agora - primeiro)) + 1
                )
            fila.append(agora)
            if len(self._registros) > 100_000:  # proteção de memória
                self._limpar(agora)
            return Decisao(True, self._por_minuto - no_minuto - 1, self._por_dia - len(fila))

    def _limpar(self, agora: float) -> None:
        for chave in [k for k, f in self._registros.items() if not f or agora - f[-1] >= 86400]:
            del self._registros[chave]


class MiddlewareCota:
    """Middleware ASGI: aplica a cota antes de qualquer requisição chegar ao MCP.

    ``confiar_proxy`` só deve ser ligado atrás de um proxy que reescreve
    ``X-Forwarded-For`` (ex.: plataforma de hospedagem); senão o cliente falsifica o IP.
    """

    def __init__(self, app: ASGIApp, cota: Cota, confiar_proxy: bool = False) -> None:
        self._app = app
        self._cota = cota
        self._confiar_proxy = confiar_proxy

    def _ip(self, scope: Scope) -> str:
        if self._confiar_proxy:
            for nome, valor in scope.get("headers", []):
                if nome == b"x-forwarded-for":
                    return str(valor.decode("latin-1").split(",")[0].strip())
        cliente = scope.get("client")
        return str(cliente[0]) if cliente else "desconhecido"

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return
        decisao = self._cota.consumir(self._ip(scope), Degrau.ANONIMO)
        if not decisao.permitido:
            corpo = json.dumps(
                {
                    "erro": "limite_de_uso",
                    "mensagem": "Limite de uso anônimo atingido. Tente de novo mais tarde "
                    "ou rode o mcp-sgs localmente (sem limite).",
                    "tentar_de_novo_em_s": decisao.tentar_de_novo_em_s,
                },
                ensure_ascii=False,
            ).encode()
            await send(
                {
                    "type": "http.response.start",
                    "status": 429,
                    "headers": [
                        (b"content-type", b"application/json; charset=utf-8"),
                        (b"retry-after", str(decisao.tentar_de_novo_em_s).encode()),
                    ],
                }
            )
            await send({"type": "http.response.body", "body": corpo})
            return

        async def enviar_com_cabecalhos(mensagem: Message) -> None:
            if mensagem["type"] == "http.response.start":
                cabecalhos = list(mensagem.get("headers", []))
                cabecalhos.append((b"x-ratelimit-remaining", str(decisao.restante_minuto).encode()))
                mensagem["headers"] = cabecalhos
            await send(mensagem)

        await self._app(scope, receive, enviar_com_cabecalhos)
