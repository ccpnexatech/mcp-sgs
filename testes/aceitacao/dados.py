"""Dados de entrada dos cenários de aceitação.

- ``ipca_gravado``: respostas reais da API do SGS (433 e 13522, 2023-2024) guardadas em
  ``testes/referencias``. Servem para conferir cálculos contra o número oficial.
- ``mercado_sintetico``: séries ilustrativas até 12/2026 para o painel e o histórico do
  Copom. Os valores não são oficiais; só a forma (datas, periodicidade, mudanças de
  meta em reuniões da agenda) importa para os cenários.
"""

from __future__ import annotations

import json
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

from mcp_sgs.fontes.sgs import interpretar
from mcp_sgs.nucleo.fonte import Observacao
from testes.falsos import mensal

REFERENCIAS = Path(__file__).parents[1] / "referencias"


def carregar_referencia(nome: str) -> list[Observacao]:
    doc = json.loads((REFERENCIAS / nome).read_text(encoding="utf-8"))
    return interpretar(json.dumps(doc["dados"]).encode())


def ipca_gravado() -> dict[int, list[Observacao]]:
    return {
        433: carregar_referencia("sgs-433-2023-2024.json"),
        13522: carregar_referencia("sgs-13522-2023-2024.json"),
    }


def _dias_uteis(inicio: date, fim: date) -> list[date]:
    dias = []
    dia = inicio
    while dia <= fim:
        if dia.weekday() < 5:
            dias.append(dia)
        dia += timedelta(days=1)
    return dias


# Meta Selic ilustrativa: (primeiro dia de vigência, meta % a.a.). As mudanças de 2026
# caem no dia seguinte a reuniões da agenda curada (28/01 e 18/03/2026).
META_SELIC: tuple[tuple[date, str], ...] = (
    (date(2023, 11, 1), "12.25"),
    (date(2024, 2, 1), "11.25"),
    (date(2024, 5, 9), "10.50"),
    (date(2024, 9, 19), "10.75"),
    (date(2024, 12, 12), "12.25"),
    (date(2025, 6, 19), "15.00"),
    (date(2026, 1, 29), "14.75"),
    (date(2026, 3, 19), "14.50"),
)


def meta_selic(ate: date) -> list[Observacao]:
    resultado = []
    for dia in _dias_uteis(META_SELIC[0][0], ate):
        valor = next(v for inicio, v in reversed(META_SELIC) if inicio <= dia)
        resultado.append(Observacao(data=dia, valor=Decimal(valor)))
    return resultado


def mercado_sintetico(hoje: date) -> dict[int, list[Observacao]]:
    ontem = hoje - timedelta(days=3)  # último dia útil publicado
    diarios = _dias_uteis(date(2026, 11, 1), ontem)
    return {
        432: meta_selic(ontem),
        1178: [Observacao(data=d, valor=Decimal("14.40")) for d in diarios],
        12: [Observacao(data=d, valor=Decimal("0.053400")) for d in diarios],
        433: mensal(date(2024, 12, 1), ["0.40"] * 24),  # até 11/2026
        13522: mensal(date(2025, 12, 1), ["4.60"] * 12),  # até 11/2026
        4390: mensal(date(2024, 12, 1), ["1.15"] * 24),
        1: [Observacao(data=d, valor=Decimal("5.4321")) for d in diarios],
    }
