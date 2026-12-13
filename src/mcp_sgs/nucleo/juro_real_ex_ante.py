"""Juro real ex-ante: meta Selic vigente contra a inflação esperada para 12 meses (Focus).

Fase 3 (ADR 0015). Só existe quando o Focus está ligado. Cálculo pela equação de
Fisher, nunca por subtração:

    real = [(1 + selic / 100) / (1 + ipca_12m / 100) - 1] x 100

A meta Selic é a taxa vigente na data, não a taxa esperada para os 12 meses seguintes;
analistas costumam usar o swap DI de 360 dias, que embute a trajetória esperada da
Selic. Por isso a resposta chama o resultado de aproximação e diz qual taxa usou.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal, localcontext
from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field

from mcp_sgs.nucleo.fonte import ErroFonte, PeriodoInvalido, Proveniencia
from mcp_sgs.nucleo.servico import ServicoSeries

CODIGO_META_SELIC = 432
JANELA_DIAS = 14
_UM = Decimal(1)
_CEM = Decimal(100)
_DUAS_CASAS = Decimal("0.01")

FORMULA = "[(1 + meta_selic / 100) / (1 + ipca_esperado_12m / 100) - 1] x 100 (Fisher)"


class _Expectativa(Protocol):
    @property
    def data(self) -> date: ...
    @property
    def mediana(self) -> Decimal | None: ...
    @property
    def respondentes(self) -> int | None: ...


class _RespostaInflacao(Protocol):
    @property
    def expectativas(self) -> Sequence[_Expectativa]: ...
    @property
    def url(self) -> str: ...
    @property
    def fonte(self) -> str: ...
    @property
    def licenca(self) -> str: ...
    @property
    def consultado_em(self) -> datetime: ...


class FonteInflacaoEsperada(Protocol):
    def inflacao_12_meses(
        self, indicador: str = "IPCA", inicio: date | None = None, fim: date | None = None
    ) -> _RespostaInflacao: ...


class FonteFocusCitada(BaseModel):
    model_config = ConfigDict(frozen=True)

    fonte: str
    url: str
    consultado_em: datetime
    licenca: str


class RespostaJuroRealExAnte(BaseModel):
    model_config = ConfigDict(frozen=True)

    data_referencia: date = Field(description="Data pedida (ou hoje).")
    meta_selic: Decimal = Field(description="Meta Selic vigente, % a.a. (SGS 432).")
    data_meta_selic: date
    ipca_esperado_12_meses: Decimal = Field(
        description="Mediana do Focus para o IPCA dos 12 meses seguintes, % (suavizada)."
    )
    data_coleta_focus: date
    respondentes_focus: int | None
    juro_real_ex_ante: Decimal = Field(description="Taxa real ex-ante, % a.a., duas casas.")
    formula: str
    proveniencia_sgs: list[Proveniencia]
    proveniencia_focus: FonteFocusCitada
    avisos: list[str]
    como_citar: str


def taxa_real(nominal: Decimal, inflacao: Decimal) -> Decimal:
    """Fisher com duas casas decimais (ROUND_HALF_UP)."""
    with localcontext() as ctx:
        ctx.prec = 28
        real = ((_UM + nominal / _CEM) / (_UM + inflacao / _CEM) - _UM) * _CEM
        return real.quantize(_DUAS_CASAS, rounding=ROUND_HALF_UP)


def calcular_juro_real_ex_ante(
    servico: ServicoSeries, focus: FonteInflacaoEsperada, data: date | None = None
) -> RespostaJuroRealExAnte:
    hoje = servico.hoje()
    referencia = min(data or hoje, hoje)
    inicio = referencia - timedelta(days=JANELA_DIAS)
    if referencia < date(2001, 11, 1):
        raise PeriodoInvalido("O Focus de inflação 12 meses começa em novembro de 2001.")

    selic = servico.obter(CODIGO_META_SELIC, inicio, referencia)
    pontos = [p for p in selic.observacoes if p.valor is not None]
    if not pontos:
        raise ErroFonte("O SGS não trouxe a meta Selic (432) nos 14 dias até a data pedida.")
    ultimo_selic = pontos[-1]
    assert ultimo_selic.valor is not None  # filtrado acima  # noqa: S101

    expectativas = focus.inflacao_12_meses("IPCA", inicio, referencia)
    validas = [e for e in expectativas.expectativas if e.mediana is not None]
    if not validas:
        raise ErroFonte(
            "O Focus não trouxe expectativa de IPCA 12 meses nos 14 dias até a data pedida."
        )
    ultima = max(validas, key=lambda e: e.data)
    assert ultima.mediana is not None  # filtrado acima  # noqa: S101

    real = taxa_real(ultimo_selic.valor, ultima.mediana)
    avisos = [
        "A inflação esperada é expectativa de mercado (mediana do Focus), não dado oficial.",
        "Aproximação: usa a meta Selic vigente na data como taxa nominal de 12 meses. O "
        "mercado costuma usar o swap DI de 360 dias, que embute os cortes ou altas "
        "esperados; com a Selic em trajetória, os dois números diferem.",
        "Cálculo pela equação de Fisher, não pela subtração simples.",
    ]
    if (referencia - ultima.data).days > 7:
        avisos.append(f"A coleta do Focus usada é de {ultima.data:%d/%m/%Y}, mais de 7 dias antes.")
    citacao = (
        f"Juro real ex-ante de {real}% a.a. em {referencia:%d/%m/%Y}: meta Selic de "
        f"{ultimo_selic.valor}% a.a. (Banco Central do Brasil, SGS 432) e IPCA esperado de "
        f"{ultima.mediana}% em 12 meses (Banco Central do Brasil, Focus, coleta de "
        f"{ultima.data:%d/%m/%Y}). Cálculo do mcp-sgs pela equação de Fisher."
    )
    return RespostaJuroRealExAnte(
        data_referencia=referencia,
        meta_selic=ultimo_selic.valor,
        data_meta_selic=ultimo_selic.data,
        ipca_esperado_12_meses=ultima.mediana,
        data_coleta_focus=ultima.data,
        respondentes_focus=ultima.respondentes,
        juro_real_ex_ante=real,
        formula=FORMULA,
        proveniencia_sgs=list(selic.proveniencia),
        proveniencia_focus=FonteFocusCitada(
            fonte=expectativas.fonte,
            url=expectativas.url,
            consultado_em=expectativas.consultado_em,
            licenca=expectativas.licenca,
        ),
        avisos=avisos,
        como_citar=citacao,
    )
