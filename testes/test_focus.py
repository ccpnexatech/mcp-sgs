"""Testes do adaptador Focus (fase 3), sem rede."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime
from decimal import Decimal
from urllib.parse import unquote, urlsplit

import pytest

from mcp_sgs.fontes.focus import FonteFocus, interpretar_anuais, montar_url_anuais
from mcp_sgs.fontes.sgs import ClienteUrllib, LimitadorPorMinuto, RespostaHttp
from mcp_sgs.nucleo.fonte import ErroFonte, PeriodoInvalido

CORPO = json.dumps(
    {
        "value": [
            {
                "Indicador": "IPCA",
                "IndicadorDetalhe": None,
                "Data": "2025-01-03",
                "DataReferencia": "2025",
                "Media": 4.9567,
                "Mediana": 4.96,
                "DesvioPadrao": 0.3,
                "Minimo": 4.1,
                "Maximo": 6.0,
                "numeroRespondentes": 150,
                "baseCalculo": 0,
            }
        ]
    }
).encode()


class Cliente:
    def __init__(self, respostas: list[RespostaHttp]) -> None:
        self.respostas = respostas
        self.urls: list[str] = []

    def get(self, url: str, timeout: float) -> RespostaHttp:
        self.urls.append(url)
        return self.respostas.pop(0)


def fonte(cliente: Cliente) -> FonteFocus:
    return FonteFocus(
        cliente,
        LimitadorPorMinuto(1000),
        agora=lambda: datetime(2026, 12, 9, tzinfo=UTC),
        dormir=lambda _s: None,
    )


def test_url_com_filtro_fechado() -> None:
    url = montar_url_anuais("IPCA", 2025, date(2025, 1, 1), date(2025, 1, 31))
    partes = urlsplit(url)
    assert partes.hostname == "olinda.bcb.gov.br"
    filtro = unquote(partes.query)
    assert "Indicador eq 'IPCA' and DataReferencia eq '2025' and baseCalculo eq 0" in filtro
    with pytest.raises(PeriodoInvalido):
        montar_url_anuais("IPCA' or 1 eq 1", 2025, date(2025, 1, 1), date(2025, 1, 2))


def test_interpretar_usa_decimal_exato() -> None:
    linha = interpretar_anuais(CORPO)[0]
    assert linha.mediana == Decimal("4.96") and linha.media == Decimal("4.9567")
    assert linha.data == date(2025, 1, 3) and linha.respondentes == 150
    with pytest.raises(ErroFonte):
        interpretar_anuais(b'{"oi": 1}')


def test_anuais_com_retentativa_e_avisos() -> None:
    cliente = Cliente([RespostaHttp(503, b""), RespostaHttp(200, CORPO)])
    r = fonte(cliente).anuais("IPCA", 2025, date(2025, 1, 1), date(2025, 1, 31))
    assert len(r.expectativas) == 1 and len(cliente.urls) == 2
    assert any("não o valor oficial" in a for a in r.avisos)


def test_cliente_padrao_so_fala_com_olinda() -> None:
    with pytest.raises(ErroFonte, match="Domínio"):
        ClienteUrllib(frozenset({"olinda.bcb.gov.br"})).get("https://api.bcb.gov.br/x", 1.0)
