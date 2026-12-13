"""Adaptador das expectativas de mercado (boletim Focus) na API Olinda do BCB. Fase 3.

Desligado por padrão: o servidor só registra a ferramenta com ``MCP_SGS_FOCUS=1``.
Domínio: ``https://olinda.bcb.gov.br`` (ADR 0008). Indicadores numa lista fechada,
para que nenhum texto do usuário entre no filtro OData.

Recursos lidos: expectativas anuais (ADR 0008), inflação 12 meses à frente e Selic
por reunião do Copom (ADR 0015).

As expectativas são opinião de mercado coletada pelo BCB, não estatística oficial
do indicador: toda resposta diz isso.
"""

from __future__ import annotations

import json
import re
import time
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any, Literal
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
URL_ODATA = f"https://{HOST_OLINDA}/olinda/servico/Expectativas/versao/v1/odata"
URL_ANUAIS = f"{URL_ODATA}/ExpectativasMercadoAnuais"
URL_INFLACAO_12_MESES = f"{URL_ODATA}/ExpectativasMercadoInflacao12Meses"
URL_SELIC = f"{URL_ODATA}/ExpectativasMercadoSelic"
NOME_FONTE_FOCUS = "Banco Central do Brasil, Sistema de Expectativas de Mercado (Focus)"
LICENCA_FOCUS = "ODbL-1.0 (Portal de Dados Abertos do BCB)"
MAX_LINHAS = 1000

IndicadorFocus = Literal["IPCA", "IGP-M", "PIB Total", "Selic", "Câmbio"]
INDICADORES: tuple[str, ...] = ("IPCA", "IGP-M", "PIB Total", "Selic", "Câmbio")
IndicadorInflacao12Meses = Literal["IPCA", "IGP-M"]
INDICADORES_12_MESES: tuple[str, ...] = ("IPCA", "IGP-M")
PADRAO_REUNIAO = re.compile(r"^R[1-8]/(19|20)\d{2}$")

AVISO_EXPECTATIVA = (
    "Expectativas de mercado (mediana dos respondentes do Focus), não o valor oficial do indicador."
)
AVISO_BASE_CALCULO = "baseCalculo 0: respostas dos últimos 30 dias."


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


class ExpectativaInflacao12Meses(BaseModel):
    model_config = ConfigDict(frozen=True)

    indicador: str
    data: date = Field(description="Data da coleta.")
    suavizada: bool = Field(description="True: série suavizada (padrão do BCB no boletim).")
    mediana: Decimal | None
    media: Decimal | None
    minimo: Decimal | None
    maximo: Decimal | None
    respondentes: int | None


class RespostaFocusInflacao12Meses(BaseModel):
    model_config = ConfigDict(frozen=True)

    indicador: str
    expectativas: list[ExpectativaInflacao12Meses]
    fonte: str
    url: str
    consultado_em: datetime
    licenca: str
    avisos: list[str]


class ExpectativaSelicReuniao(BaseModel):
    model_config = ConfigDict(frozen=True)

    data: date = Field(description="Data da coleta.")
    reuniao: str = Field(description="Reunião do Copom no formato do BCB, ex.: R1/2027.")
    mediana: Decimal | None = Field(description="Meta Selic esperada ao fim da reunião, % a.a.")
    media: Decimal | None
    minimo: Decimal | None
    maximo: Decimal | None
    respondentes: int | None


class RespostaFocusSelic(BaseModel):
    model_config = ConfigDict(frozen=True)

    reuniao: str | None
    expectativas: list[ExpectativaSelicReuniao]
    ultima_coleta: date | None = Field(description="Data da coleta mais recente no período.")
    trajetoria_ultima_coleta: list[ExpectativaSelicReuniao] = Field(
        description="Mediana por reunião na coleta mais recente, em ordem cronológica."
    )
    fonte: str
    url: str
    consultado_em: datetime
    licenca: str
    avisos: list[str]


def _filtro_datas(inicio: date, fim: date) -> str:
    return f"Data ge '{inicio:%Y-%m-%d}' and Data le '{fim:%Y-%m-%d}'"


def _url(base: str, filtro: str) -> str:
    return (
        f"{base}?$format=json&$top={MAX_LINHAS}&$orderby=Data%20asc"
        f"&$filter={quote(filtro, safe='')}"
    )


def montar_url_anuais(indicador: str, ano: int, inicio: date, fim: date) -> str:
    if indicador not in INDICADORES:
        raise PeriodoInvalido(f"Indicador fora da lista: {indicador!r}.")
    if not 1990 <= ano <= 2100:
        raise PeriodoInvalido("Ano de referência inválido.")
    filtro = (
        f"Indicador eq '{indicador}' and DataReferencia eq '{ano}' and baseCalculo eq 0"
        f" and {_filtro_datas(inicio, fim)}"
    )
    return _url(URL_ANUAIS, filtro)


def montar_url_inflacao_12_meses(indicador: str, inicio: date, fim: date) -> str:
    """Inflação esperada para os próximos 12 meses, série suavizada, baseCalculo 0."""
    if indicador not in INDICADORES_12_MESES:
        raise PeriodoInvalido(f"Indicador fora da lista: {indicador!r}.")
    filtro = (
        f"Indicador eq '{indicador}' and Suavizada eq 'S' and baseCalculo eq 0"
        f" and {_filtro_datas(inicio, fim)}"
    )
    return _url(URL_INFLACAO_12_MESES, filtro)


def validar_reuniao(reuniao: str) -> str:
    if not PADRAO_REUNIAO.match(reuniao):
        raise PeriodoInvalido("Reunião no formato R<n>/<ano>, ex.: R1/2027 (n de 1 a 8).")
    return reuniao


def montar_url_selic(inicio: date, fim: date, reuniao: str | None = None) -> str:
    """Meta Selic esperada por reunião do Copom, baseCalculo 0."""
    filtro = f"Indicador eq 'Selic' and baseCalculo eq 0 and {_filtro_datas(inicio, fim)}"
    if reuniao is not None:
        filtro += f" and Reuniao eq '{validar_reuniao(reuniao)}'"
    return _url(URL_SELIC, filtro)


def ordem_reuniao(reuniao: str) -> tuple[int, int]:
    """Chave cronológica de 'R3/2027' -> (2027, 3)."""
    numero, ano = reuniao[1:].split("/")
    return int(ano), int(numero)


def _decimal(valor: object) -> Decimal | None:
    if valor is None:
        return None
    if isinstance(valor, Decimal):
        return valor
    return Decimal(str(valor))


def _linhas(corpo: bytes) -> list[dict[str, Any]]:
    if len(corpo) > TAMANHO_MAXIMO_RESPOSTA:
        raise ErroFonte("Resposta da Olinda maior que o limite de segurança.")
    try:
        dados = json.loads(corpo, parse_float=Decimal)
        linhas = dados["value"]
    except (ValueError, KeyError, TypeError) as erro:
        raise ErroFonte("Formato inesperado na resposta da Olinda (Focus).") from erro
    if not isinstance(linhas, list):
        raise ErroFonte("Formato inesperado na resposta da Olinda (Focus).")
    return linhas


def _inteiro(valor: object) -> int | None:
    return None if valor is None else int(str(valor))


def interpretar_inflacao_12_meses(corpo: bytes) -> list[ExpectativaInflacao12Meses]:
    try:
        return [
            ExpectativaInflacao12Meses(
                indicador=str(linha["Indicador"]),
                data=date.fromisoformat(str(linha["Data"])[:10]),
                suavizada=str(linha["Suavizada"]) == "S",
                mediana=_decimal(linha.get("Mediana")),
                media=_decimal(linha.get("Media")),
                minimo=_decimal(linha.get("Minimo")),
                maximo=_decimal(linha.get("Maximo")),
                respondentes=_inteiro(linha.get("numeroRespondentes")),
            )
            for linha in _linhas(corpo)
        ]
    except (ValueError, KeyError, TypeError) as erro:
        raise ErroFonte("Formato inesperado na resposta da Olinda (Focus).") from erro


def interpretar_selic(corpo: bytes) -> list[ExpectativaSelicReuniao]:
    try:
        resultado = []
        for linha in _linhas(corpo):
            reuniao = str(linha["Reuniao"])
            if not PADRAO_REUNIAO.match(reuniao):
                raise ValueError(reuniao)
            resultado.append(
                ExpectativaSelicReuniao(
                    data=date.fromisoformat(str(linha["Data"])[:10]),
                    reuniao=reuniao,
                    mediana=_decimal(linha.get("Mediana")),
                    media=_decimal(linha.get("Media")),
                    minimo=_decimal(linha.get("Minimo")),
                    maximo=_decimal(linha.get("Maximo")),
                    respondentes=_inteiro(linha.get("numeroRespondentes")),
                )
            )
        return resultado
    except (ValueError, KeyError, TypeError) as erro:
        raise ErroFonte("Formato inesperado na resposta da Olinda (Focus).") from erro


def interpretar_anuais(corpo: bytes) -> list[ExpectativaAnual]:
    linhas = _linhas(corpo)
    try:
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

    def _periodo(
        self, inicio: date | None, fim: date | None, dias: int | None
    ) -> tuple[datetime, date, date]:
        agora = self._agora()
        fim = min(fim or agora.date(), agora.date())
        if inicio is None:
            inicio = date(fim.year, 1, 1) if dias is None else fim - timedelta(days=dias)
        if inicio > fim:
            raise PeriodoInvalido("A data inicial é posterior à data final.")
        return agora, inicio, fim

    def _buscar(self, url: str) -> bytes:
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
                return resposta.corpo
            if resposta.status in (429, 500, 502, 503, 504):
                ultimo = f"HTTP {resposta.status}"
                continue
            raise ErroFonte(f"A Olinda recusou a consulta (HTTP {resposta.status}).")
        raise ErroFonte(f"A Olinda não respondeu após {TENTATIVAS} tentativas: {ultimo}.")

    @staticmethod
    def _avisos(quantidade: int) -> list[str]:
        avisos = [AVISO_EXPECTATIVA, AVISO_BASE_CALCULO]
        if quantidade >= MAX_LINHAS:
            avisos.append(f"Resultado cortado em {MAX_LINHAS} linhas; reduza o período.")
        return avisos

    def anuais(
        self, indicador: str, ano: int, inicio: date | None = None, fim: date | None = None
    ) -> RespostaFocus:
        agora, inicio, fim = self._periodo(inicio, fim, None)
        url = montar_url_anuais(indicador, ano, inicio, fim)
        linhas = interpretar_anuais(self._buscar(url))
        return RespostaFocus(
            indicador=indicador,
            ano_referencia=ano,
            expectativas=linhas,
            fonte=NOME_FONTE_FOCUS,
            url=url,
            consultado_em=agora,
            licenca=LICENCA_FOCUS,
            avisos=self._avisos(len(linhas)),
        )

    def inflacao_12_meses(
        self, indicador: str = "IPCA", inicio: date | None = None, fim: date | None = None
    ) -> RespostaFocusInflacao12Meses:
        """Inflação esperada para os 12 meses seguintes a cada coleta (suavizada)."""
        agora, inicio, fim = self._periodo(inicio, fim, 30)
        url = montar_url_inflacao_12_meses(indicador, inicio, fim)
        linhas = interpretar_inflacao_12_meses(self._buscar(url))
        avisos = self._avisos(len(linhas))
        avisos.append(
            "Série suavizada: o BCB pondera as expectativas dos meses à frente para formar "
            "o horizonte móvel de 12 meses a partir da data da coleta."
        )
        return RespostaFocusInflacao12Meses(
            indicador=indicador,
            expectativas=linhas,
            fonte=NOME_FONTE_FOCUS,
            url=url,
            consultado_em=agora,
            licenca=LICENCA_FOCUS,
            avisos=avisos,
        )

    def selic_por_reuniao(
        self, reuniao: str | None = None, inicio: date | None = None, fim: date | None = None
    ) -> RespostaFocusSelic:
        """Meta Selic esperada por reunião do Copom, por data de coleta."""
        agora, inicio, fim = self._periodo(inicio, fim, 14)
        url = montar_url_selic(inicio, fim, reuniao)
        linhas = interpretar_selic(self._buscar(url))
        ultima = max((linha.data for linha in linhas), default=None)
        trajetoria = sorted(
            (linha for linha in linhas if linha.data == ultima),
            key=lambda linha: ordem_reuniao(linha.reuniao),
        )
        avisos = self._avisos(len(linhas))
        avisos.append(
            "Mediana da meta Selic esperada ao fim de cada reunião do Copom (R1 é a primeira "
            "reunião do ano). Para a decisão efetiva, consulte a série 432 do SGS."
        )
        return RespostaFocusSelic(
            reuniao=reuniao,
            expectativas=linhas,
            ultima_coleta=ultima,
            trajetoria_ultima_coleta=trajetoria,
            fonte=NOME_FONTE_FOCUS,
            url=url,
            consultado_em=agora,
            licenca=LICENCA_FOCUS,
            avisos=avisos,
        )
