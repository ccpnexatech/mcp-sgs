"""Interface Fonte e modelos do núcleo.

Cada fonte de dados é um adaptador da interface :class:`Fonte`. O núcleo não sabe
nada de MCP: recebe código e período e devolve observações com proveniência.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field


class ErroFonte(Exception):
    """Falha ao consultar a fonte (rede, formato inesperado, limite excedido)."""


class PeriodoInvalido(ValueError):
    """Período pedido é inválido (início depois do fim, datas no futuro etc.)."""


class Observacao(BaseModel):
    """Um ponto da série: data de referência e valor exato (Decimal, nunca float)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    data: date
    valor: Decimal | None = Field(description="Valor oficial; None quando a fonte não traz valor.")
    data_fim: date | None = Field(
        default=None,
        description="Fim do período de referência, quando a fonte informa (ex.: poupança).",
    )


class Proveniencia(BaseModel):
    """De onde veio o dado. Acompanha toda resposta."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    fonte: str = Field(description="Nome da fonte oficial.")
    codigo: int = Field(description="Código da série na fonte.")
    urls: tuple[str, ...] = Field(description="URLs consultadas (uma por janela de paginação).")
    consultado_em: datetime = Field(description="Momento (UTC) em que a fonte foi consultada.")
    licenca: str = Field(description="Licença dos dados.")
    do_cache: bool = Field(default=False, description="True se veio do cache local.")


class ResultadoSerie(BaseModel):
    """Observações de uma série num período, com proveniência."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    codigo: int
    inicio: date
    fim: date
    observacoes: tuple[Observacao, ...]
    proveniencia: Proveniencia


class Fonte(Protocol):
    """Contrato de toda fonte de dados."""

    def obter(self, codigo: int, inicio: date, fim: date) -> ResultadoSerie:
        """Devolve as observações de ``codigo`` entre ``inicio`` e ``fim`` (inclusive)."""
        ...
