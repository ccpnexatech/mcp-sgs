"""Fonte falsa para testes sem rede."""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal

from mcp_sgs.nucleo.fonte import Observacao, Proveniencia, ResultadoSerie

AGORA = datetime(2026, 12, 9, 12, 0, tzinfo=UTC)


def mensal(inicio: date, valores: list[str | None]) -> list[Observacao]:
    resultado = []
    for i, v in enumerate(valores):
        m = inicio.month - 1 + i
        resultado.append(
            Observacao(
                data=date(inicio.year + m // 12, m % 12 + 1, 1),
                valor=None if v is None else Decimal(v),
            )
        )
    return resultado


class FonteFalsa:
    def __init__(self, dados: dict[int, list[Observacao]]) -> None:
        self.dados = dados
        self.pedidos: list[tuple[int, date, date]] = []

    def obter(self, codigo: int, inicio: date, fim: date) -> ResultadoSerie:
        self.pedidos.append((codigo, inicio, fim))
        obs = tuple(o for o in self.dados.get(codigo, []) if inicio <= o.data <= fim)
        return ResultadoSerie(
            codigo=codigo,
            inicio=inicio,
            fim=fim,
            observacoes=obs,
            proveniencia=Proveniencia(
                fonte="SGS (falso)",
                codigo=codigo,
                urls=(f"https://api.bcb.gov.br/dados/serie/bcdata.sgs.{codigo}/dados",),
                consultado_em=AGORA,
                licenca="ODbL-1.0",
            ),
        )
