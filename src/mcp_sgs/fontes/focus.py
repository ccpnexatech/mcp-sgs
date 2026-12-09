"""Adaptador das expectativas de mercado (boletim Focus) na API Olinda do BCB. Fase 3.

Desligado por padrão: o servidor só registra a ferramenta com ``MCP_SGS_FOCUS=1``.
Domínio: ``https://olinda.bcb.gov.br`` (ADR 0008). Indicadores numa lista fechada,
para que nenhum texto do usuário entre no filtro OData.

As expectativas são opinião de mercado coletada pelo BCB, não estatística oficial
do indicador: toda resposta diz isso.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Literal
from urllib.parse import quote

from pydantic import BaseModel, ConfigDict, Field

from mcp_sgs.fontes.sgs import (
    TAMANHO_MAXIMO_RESPOSTA,
    TENTATIVAS,
    TIMEOUT_S,
    ClienteHttp,
    ClienteUrllib,
    LimitadorPorMinuto,
)
from mcp_sgs.nucleo.fonte import ErroFonte, PeriodoInvalido

HOST_OLINDA = "olinda.bcb.gov.br"
URL_ANUAIS = (
    f"https://{HOST_OLINDA}/olinda/servico/Expectativas/versao/v1/odata/ExpectativasMercadoAnuais"
)
NOME_FONTE_FOCUS = "Banco Central do Brasil, Sistema de Expectativas de Mercado (Focus)"
LICENCA_FOCUS = "ODbL-1.0 (Portal de Dados Abertos do BCB)"
MAX_LINHAS = 1000

IndicadorFocus = Literal["IPCA", "IGP-M", "PIB Total", "Selic", "Câmbio"]
INDICADORES: tuple[str, ...] = ("IPCA", "IGP-M", "PIB Total", "Selic", "Câmbio")


class ExpectativaAnual(BaseModel):
    model_config = ConfigDict(frozen=True)

    indicador: str
    data: date = Field(description="Data da coleta (semana do boletim).")
    ano_referencia: int
    mediana: Decimal | None
    media: Decimal | None
    minimo: Decimal | None
    maximo: Decimal | None
    respondentes: int | None


class RespostaFocus(BaseModel):
    model_config = ConfigDict(frozen=True)

    indicador: str
    ano_referencia: int
    expectativas: list[ExpectativaAnual]
    fonte: str
    url: str
    consultado_em: datetime
    licenca: str
    avisos: list[str]


def montar_url_anuais(indicador: str, ano: int, inicio: date, fim: date) -> str:
    if indicador not in INDICADORES:
        raise PeriodoInvalido(f"Indicador fora da lista: {indicador!r}.")
    if not 1990 <= ano <= 2100:
        raise PeriodoInvalido("Ano de referência inválido.")
    filtro = (
        f"Indicador eq '{indicador}' and DataReferencia eq '{ano}' and baseCalculo eq 0"
        f" and Data ge '{inicio:%Y-%m-%d}' and Data le '{fim:%Y-%m-%d}'"
    )
    return (
        f"{URL_ANUAIS}?$format=json&$top={MAX_LINHAS}&$orderby=Data%20asc"
        f"&$filter={quote(filtro, safe='')}"
    )


def _decimal(valor: object) -> Decimal | None:
    if valor is None:
        return None
    if isinstance(valor, Decimal):
        return valor
    return Decimal(str(valor))


def interpretar_anuais(corpo: bytes) -> list[ExpectativaAnual]:
    if len(corpo) > TAMANHO_MAXIMO_RESPOSTA:
        raise ErroFonte("Resposta da Olinda maior que o limite de segurança.")
    try:
        dados = json.loads(corpo, parse_float=Decimal)
        linhas = dados["value"]
        return [
            ExpectativaAnual(
                indicador=str(linha["Indicador"]),
                data=date.fromisoformat(str(linha["Data"])[:10]),
                ano_referencia=int(linha["DataReferencia"]),
                mediana=_decimal(linha.get("Mediana")),
                media=_decimal(linha.get("Media")),
                minimo=_decimal(linha.get("Minimo")),
                maximo=_decimal(linha.get("Maximo")),
                respondentes=(
                    int(linha["numeroRespondentes"])
                    if linha.get("numeroRespondentes") is not None
                    else None
                ),
            )
            for linha in linhas
        ]
    except (ValueError, KeyError, TypeError) as erro:
        raise ErroFonte("Formato inesperado na resposta da Olinda (Focus).") from erro


class FonteFocus:
    def __init__(
        self,
        cliente: ClienteHttp | None = None,
        limitador: LimitadorPorMinuto | None = None,
        agora: Callable[[], datetime] = lambda: datetime.now(UTC),
        dormir: Callable[[float], None] = time.sleep,
    ) -> None:
        self._cliente = cliente or ClienteUrllib(frozenset({HOST_OLINDA}))
        self._limitador = limitador or LimitadorPorMinuto()
        self._agora = agora
        self._dormir = dormir

    def anuais(
        self, indicador: str, ano: int, inicio: date | None = None, fim: date | None = None
    ) -> RespostaFocus:
        agora = self._agora()
        fim = min(fim or agora.date(), agora.date())
        inicio = inicio or date(fim.year, 1, 1)
        if inicio > fim:
            raise PeriodoInvalido("A data inicial é posterior à data final.")
        url = montar_url_anuais(indicador, ano, inicio, fim)
        ultimo = "erro desconhecido"
        for tentativa in range(TENTATIVAS):
            if tentativa:
                self._dormir(2.0**tentativa)
            self._limitador.aguardar()
            try:
                resposta = self._cliente.get(url, TIMEOUT_S)
            except OSError as erro:
                ultimo = f"falha de rede ({type(erro).__name__})"
                continue
            if resposta.status == 200:
                linhas = interpretar_anuais(resposta.corpo)
                avisos = [
                    "Expectativas de mercado (mediana dos respondentes do Focus), não o valor "
                    "oficial do indicador.",
                    "baseCalculo 0: respostas dos últimos 30 dias.",
                ]
                if len(linhas) >= MAX_LINHAS:
                    avisos.append(f"Resultado cortado em {MAX_LINHAS} linhas; reduza o período.")
                return RespostaFocus(
                    indicador=indicador,
                    ano_referencia=ano,
                    expectativas=linhas,
                    fonte=NOME_FONTE_FOCUS,
                    url=url,
                    consultado_em=agora,
                    licenca=LICENCA_FOCUS,
                    avisos=avisos,
                )
            if resposta.status in (429, 500, 502, 503, 504):
                ultimo = f"HTTP {resposta.status}"
                continue
            raise ErroFonte(f"A Olinda recusou a consulta (HTTP {resposta.status}).")
        raise ErroFonte(f"A Olinda não respondeu após {TENTATIVAS} tentativas: {ultimo}.")
