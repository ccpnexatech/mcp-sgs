"""Adaptador do SGS (api.bcb.gov.br): consulta por código e período com paginação.

Restrições da API (vigentes desde 26/03/2025): cada consulta por período cobre no
máximo 10 anos. Este adaptador divide períodos longos em janelas e junta o resultado.

Regras de rede da carta de fundação: só ``https://api.bcb.gov.br``, timeout de 30 s,
até 3 tentativas e limite de requisições por minuto.
"""

from __future__ import annotations

import json
import threading
import time
import urllib.error
import urllib.request
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Protocol
from urllib.parse import urlencode, urlsplit

from mcp_sgs import __version__
from mcp_sgs.nucleo.fonte import (
    ErroFonte,
    Observacao,
    PeriodoInvalido,
    Proveniencia,
    ResultadoSerie,
)

HOST_PERMITIDO = "api.bcb.gov.br"
URL_BASE = f"https://{HOST_PERMITIDO}/dados/serie/bcdata.sgs.{{codigo}}/dados"
NOME_FONTE = "Banco Central do Brasil, Sistema Gerenciador de Séries Temporais (SGS)"
LICENCA = "ODbL-1.0 (Open Database License)"
ANOS_POR_JANELA = 10
TIMEOUT_S = 30.0
TENTATIVAS = 3
LIMITE_POR_MINUTO = 30
TAMANHO_MAXIMO_RESPOSTA = 20 * 1024 * 1024  # 20 MiB
DATA_MINIMA = date(1900, 1, 1)


@dataclass(frozen=True)
class RespostaHttp:
    status: int
    corpo: bytes


class ClienteHttp(Protocol):
    """Faz um GET e devolve status e corpo. Permite testes sem rede."""

    def get(self, url: str, timeout: float) -> RespostaHttp: ...


class _SemRedirecionamento(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args: object, **kwargs: object) -> None:
        return None


class ClienteUrllib:
    """Cliente HTTP da biblioteca padrão. Não segue redirecionamentos.

    Só acessa os hosts permitidos (padrão: a API do SGS). Domínio novo exige ADR.
    """

    def __init__(
        self,
        hosts_permitidos: frozenset[str] = frozenset({HOST_PERMITIDO}),
        tamanho_maximo: int = TAMANHO_MAXIMO_RESPOSTA,
        aceita: str = "application/json",
    ) -> None:
        self._opener = urllib.request.build_opener(_SemRedirecionamento())
        self._hosts = hosts_permitidos
        self._tamanho_maximo = tamanho_maximo
        self._aceita = aceita

    def get(self, url: str, timeout: float) -> RespostaHttp:
        partes = urlsplit(url)
        if partes.scheme != "https" or partes.hostname not in self._hosts:
            raise ErroFonte(f"Domínio não permitido: {partes.hostname}")
        pedido = urllib.request.Request(  # noqa: S310 (esquema e host verificados acima)
            url,
            headers={"Accept": self._aceita, "User-Agent": f"mcp-sgs/{__version__}"},
        )
        try:
            with self._opener.open(pedido, timeout=timeout) as resposta:
                corpo = resposta.read(self._tamanho_maximo + 1)
                return RespostaHttp(status=resposta.status, corpo=corpo)
        except urllib.error.HTTPError as erro:
            return RespostaHttp(status=erro.code, corpo=erro.read(64 * 1024))


class LimitadorPorMinuto:
    """Janela deslizante: no máximo ``limite`` chamadas em 60 segundos."""

    def __init__(
        self,
        limite: int = LIMITE_POR_MINUTO,
        relogio: Callable[[], float] = time.monotonic,
        dormir: Callable[[float], None] = time.sleep,
    ) -> None:
        self._limite = limite
        self._relogio = relogio
        self._dormir = dormir
        self._chamadas: deque[float] = deque()
        self._trava = threading.Lock()

    def aguardar(self) -> None:
        with self._trava:
            agora = self._relogio()
            while self._chamadas and agora - self._chamadas[0] >= 60.0:
                self._chamadas.popleft()
            if len(self._chamadas) >= self._limite:
                espera = 60.0 - (agora - self._chamadas[0])
                self._dormir(espera)
                agora = self._relogio()
                self._chamadas.popleft()
            self._chamadas.append(agora)


def _somar_anos(dia: date, anos: int) -> date:
    try:
        return dia.replace(year=dia.year + anos)
    except ValueError:  # 29 de fevereiro
        return dia.replace(year=dia.year + anos, day=28)


def janelas(inicio: date, fim: date, anos: int = ANOS_POR_JANELA) -> list[tuple[date, date]]:
    """Divide [inicio, fim] em janelas consecutivas de no máximo ``anos`` anos."""
    if inicio > fim:
        raise PeriodoInvalido("A data inicial é posterior à data final.")
    resultado: list[tuple[date, date]] = []
    atual = inicio
    while atual <= fim:
        limite = _somar_anos(atual, anos) - timedelta(days=1)
        fim_janela = min(limite, fim)
        resultado.append((atual, fim_janela))
        atual = fim_janela + timedelta(days=1)
    return resultado


def montar_url(codigo: int, inicio: date, fim: date) -> str:
    if codigo <= 0:
        raise PeriodoInvalido("O código da série deve ser um inteiro positivo.")
    parametros = urlencode(
        {
            "formato": "json",
            "dataInicial": inicio.strftime("%d/%m/%Y"),
            "dataFinal": fim.strftime("%d/%m/%Y"),
        }
    )
    return f"{URL_BASE.format(codigo=codigo)}?{parametros}"


def interpretar(corpo: bytes) -> list[Observacao]:
    """Converte o JSON do SGS em observações. Falha alto se o formato mudar."""
    if len(corpo) > TAMANHO_MAXIMO_RESPOSTA:
        raise ErroFonte("Resposta do SGS maior que o limite de segurança.")
    try:
        dados = json.loads(corpo)
    except (json.JSONDecodeError, UnicodeDecodeError) as erro:
        raise ErroFonte("O SGS devolveu uma resposta que não é JSON.") from erro
    if not isinstance(dados, list):
        raise ErroFonte("Formato inesperado do SGS: esperava uma lista.")
    observacoes: list[Observacao] = []
    for item in dados:
        if not isinstance(item, dict) or "data" not in item or "valor" not in item:
            raise ErroFonte("Formato inesperado do SGS: item sem 'data' ou 'valor'.")
        try:
            dia = datetime.strptime(str(item["data"]), "%d/%m/%Y").date()
        except ValueError as erro:
            raise ErroFonte(f"Data inválida no SGS: {item['data']!r}") from erro
        bruto = item["valor"]
        valor: Decimal | None
        if bruto is None or str(bruto).strip() == "":
            valor = None
        else:
            try:
                valor = Decimal(str(bruto).strip())
            except InvalidOperation as erro:
                raise ErroFonte(f"Valor inválido no SGS: {bruto!r}") from erro
            if not valor.is_finite():
                raise ErroFonte(f"Valor não finito no SGS: {bruto!r}")
        data_fim = None
        if item.get("dataFim"):
            try:
                data_fim = datetime.strptime(str(item["dataFim"]), "%d/%m/%Y").date()
            except ValueError as erro:
                raise ErroFonte(f"Data final inválida no SGS: {item['dataFim']!r}") from erro
        observacoes.append(Observacao(data=dia, valor=valor, data_fim=data_fim))
    return observacoes


class FonteSGS:
    """Adaptador da API de dados do SGS."""

    def __init__(
        self,
        cliente: ClienteHttp | None = None,
        limitador: LimitadorPorMinuto | None = None,
        agora: Callable[[], datetime] = lambda: datetime.now(UTC),
        dormir: Callable[[float], None] = time.sleep,
    ) -> None:
        self._cliente = cliente or ClienteUrllib()
        self._limitador = limitador or LimitadorPorMinuto()
        self._agora = agora
        self._dormir = dormir

    def obter(self, codigo: int, inicio: date, fim: date) -> ResultadoSerie:
        if inicio < DATA_MINIMA:
            raise PeriodoInvalido(f"A data inicial deve ser posterior a {DATA_MINIMA:%d/%m/%Y}.")
        consultado_em = self._agora()
        if inicio > consultado_em.date():
            raise PeriodoInvalido("A data inicial está no futuro.")
        urls: list[str] = []
        por_data: dict[date, Observacao] = {}
        for ini, fim_janela in janelas(inicio, fim):
            url = montar_url(codigo, ini, fim_janela)
            urls.append(url)
            for obs in self._buscar(url):
                if inicio <= obs.data <= fim:
                    por_data[obs.data] = obs
        return ResultadoSerie(
            codigo=codigo,
            inicio=inicio,
            fim=fim,
            observacoes=tuple(por_data[d] for d in sorted(por_data)),
            proveniencia=Proveniencia(
                fonte=NOME_FONTE,
                codigo=codigo,
                urls=tuple(urls),
                consultado_em=consultado_em,
                licenca=LICENCA,
            ),
        )

    def _buscar(self, url: str) -> list[Observacao]:
        ultimo_erro = "erro desconhecido"
        for tentativa in range(TENTATIVAS):
            if tentativa:
                self._dormir(2.0**tentativa)
            self._limitador.aguardar()
            try:
                resposta = self._cliente.get(url, TIMEOUT_S)
            except ErroFonte:
                raise
            except OSError as erro:  # timeout, DNS, conexão recusada
                ultimo_erro = f"falha de rede ({type(erro).__name__})"
                continue
            if resposta.status == 200:
                return interpretar(resposta.corpo)
            if resposta.status == 404:
                # O SGS responde 404 quando não há valores no período pedido.
                return []
            if resposta.status in (429, 500, 502, 503, 504):
                ultimo_erro = f"HTTP {resposta.status}"
                continue
            raise ErroFonte(f"O SGS recusou a consulta (HTTP {resposta.status}).")
        raise ErroFonte(f"O SGS não respondeu após {TENTATIVAS} tentativas: {ultimo_erro}.")
