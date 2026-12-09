"""Testes do adaptador SIDRA (fase 4), sem rede."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from decimal import Decimal

import pytest

from mcp_sgs.fontes.sgs import LimitadorPorMinuto, RespostaHttp
from mcp_sgs.fontes.sidra import FonteSidra, interpretar, montar_url
from mcp_sgs.nucleo.fonte import ErroFonte, PeriodoInvalido

CABECALHO = {
    "NC": "Nível Territorial (Código)",
    "MN": "Unidade de Medida",
    "V": "Valor",
    "D1C": "Brasil (Código)",
    "D2C": "Mês (Código)",
    "D2N": "Mês",
    "D3C": "Variável (Código)",
    "D3N": "Variável",
}
CORPO = json.dumps(
    [
        CABECALHO,
        {
            "NC": "1",
            "MN": "%",
            "V": "0.42",
            "D1C": "1",
            "D2C": "202401",
            "D2N": "janeiro 2024",
            "D3C": "63",
            "D3N": "IPCA - Variação mensal",
        },
        {
            "NC": "1",
            "MN": "%",
            "V": "...",
            "D1C": "1",
            "D2C": "202402",
            "D2N": "fevereiro 2024",
            "D3C": "63",
            "D3N": "IPCA - Variação mensal",
        },
    ]
).encode()


class Cliente:
    def __init__(self, r: RespostaHttp) -> None:
        self.r = r

    def get(self, url: str, timeout: float) -> RespostaHttp:
        return self.r


def test_url_so_com_digitos() -> None:
    assert montar_url(1737, 63, "202401", "202412") == (
        "https://apisidra.ibge.gov.br/values/t/1737/n1/all/v/63/p/202401-202412"
    )
    for args in [
        (1737, 63, "2024", "202412"),
        (1737, 63, "2024/x", "2025"),
        (1737, 63, "2025", "2024"),
        (0, 63, "2024", "2024"),
    ]:
        with pytest.raises(PeriodoInvalido):
            montar_url(*args)


def test_interpretar_preserva_simbolos() -> None:
    nome, unidade, valores = interpretar(CORPO)
    assert nome == "IPCA - Variação mensal" and unidade == "%"
    assert valores[0].valor == Decimal("0.42") and valores[0].periodo == "202401"
    assert valores[1].valor is None and valores[1].simbolo == "..."
    with pytest.raises(ErroFonte):
        interpretar(b'[{"a": 1}]')


def test_obter() -> None:
    fonte = FonteSidra(
        Cliente(RespostaHttp(200, CORPO)),
        LimitadorPorMinuto(1000),
        agora=lambda: datetime(2026, 12, 9, tzinfo=UTC),
        dormir=lambda _s: None,
    )
    r = fonte.obter(1737, 63, "202401", "202402")
    assert len(r.valores) == 2 and r.url.startswith("https://apisidra.ibge.gov.br/")
