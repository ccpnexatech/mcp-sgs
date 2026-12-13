"""Regras de tributação da renda fixa (PF) lidas de catalogo/tributacao.yaml.

As alíquotas são dado com lei e vigência, não código (ADR 0014): uma mudança de
lei muda o arquivo, revisado como o catálogo.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from functools import cache
from importlib import resources
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator


class FaixaIR(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    ate_dias: int | None = Field(description="Prazo máximo da faixa, inclusive; null = acima.")
    aliquota: Decimal


class RegraIR(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    descricao: str
    vigente_desde: date
    fonte: str
    url: str
    faixas: tuple[FaixaIR, ...]

    @model_validator(mode="after")
    def _faixas_crescentes(self) -> RegraIR:
        limites = [f.ate_dias for f in self.faixas]
        if limites[-1] is not None or any(x is None for x in limites[:-1]):
            raise ValueError("Só a última faixa de IR pode ser aberta (ate_dias: null).")
        fechados = [x for x in limites if x is not None]
        if fechados != sorted(fechados):
            raise ValueError("Faixas de IR fora de ordem.")
        return self


class RegraIOF(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    descricao: str
    vigente_desde: date
    fonte: str
    url: str
    percentuais: tuple[int, ...] = Field(min_length=29, max_length=29)


class Isencao(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    produto: Literal["lci_lca", "poupanca"]
    descricao: str
    fonte: str
    url: str


class Pendencia(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    descricao: str
    url: str
    conferido_em: date


class RevisaoTributacao(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    status: Literal["pendente", "revisada"]
    por: str | None = None


class Tributacao(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    versao: int
    ir_regressivo: RegraIR
    iof_regressivo: RegraIOF
    isencoes_pf: tuple[Isencao, ...]
    pendencias: tuple[Pendencia, ...] = ()
    revisao: RevisaoTributacao

    def aliquota_ir(self, dias_corridos: int) -> Decimal:
        for faixa in self.ir_regressivo.faixas:
            if faixa.ate_dias is None or dias_corridos <= faixa.ate_dias:
                return faixa.aliquota
        raise AssertionError("inalcançável: a última faixa é aberta")  # pragma: no cover

    def percentual_iof(self, dias_corridos: int) -> int:
        """Percentual do rendimento devido de IOF; zero a partir de 30 dias."""
        if dias_corridos <= 0:
            return 0
        tabela = self.iof_regressivo.percentuais
        return tabela[dias_corridos - 1] if dias_corridos <= len(tabela) else 0

    def isencao(self, produto: str) -> Isencao | None:
        return next((i for i in self.isencoes_pf if i.produto == produto), None)


def _texto() -> str:
    empacotado = resources.files("mcp_sgs").joinpath("catalogo", "tributacao.yaml")
    if empacotado.is_file():
        return empacotado.read_text(encoding="utf-8")
    return (Path(__file__).resolve().parents[3] / "catalogo" / "tributacao.yaml").read_text(
        encoding="utf-8"
    )


def ler_tributacao(texto: str) -> Tributacao:
    return Tributacao.model_validate(yaml.safe_load(texto))


@cache
def tributacao_padrao() -> Tributacao:
    return ler_tributacao(_texto())
