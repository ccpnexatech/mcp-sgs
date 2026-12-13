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


# --- ADR 0015: inflação 12 meses e Selic por reunião do Copom -------------------

CORPO_12M = json.dumps(
    {
        "value": [
            {
                "Indicador": "IPCA",
                "Data": "2026-12-04",
                "Suavizada": "S",
                "Media": 4.12,
                "Mediana": 4.1,
                "DesvioPadrao": 0.4,
                "Minimo": 3.2,
                "Maximo": 5.0,
                "numeroRespondentes": 80,
                "baseCalculo": 0,
            }
        ]
    }
).encode()

CORPO_SELIC = json.dumps(
    {
        "value": [
            {
                "Indicador": "Selic",
                "Data": "2026-12-04",
                "Reuniao": "R2/2027",
                "Mediana": 13.5,
                "Media": 13.48,
                "Minimo": 12.75,
                "Maximo": 14.0,
                "numeroRespondentes": 90,
                "baseCalculo": 0,
            },
            {
                "Indicador": "Selic",
                "Data": "2026-12-04",
                "Reuniao": "R1/2027",
                "Mediana": 14.0,
                "Media": 13.9,
                "Minimo": 13.5,
                "Maximo": 14.25,
                "numeroRespondentes": 92,
                "baseCalculo": 0,
            },
            {
                "Indicador": "Selic",
                "Data": "2026-11-27",
                "Reuniao": "R1/2027",
                "Mediana": 14.25,
                "Media": 14.1,
                "Minimo": 13.5,
                "Maximo": 14.5,
                "numeroRespondentes": 91,
                "baseCalculo": 0,
            },
        ]
    }
).encode()


def test_url_inflacao_12_meses_suavizada_e_fechada() -> None:
    from mcp_sgs.fontes.focus import montar_url_inflacao_12_meses

    url = montar_url_inflacao_12_meses("IPCA", date(2026, 11, 1), date(2026, 12, 1))
    partes = urlsplit(url)
    assert partes.path.endswith("/ExpectativasMercadoInflacao12Meses")
    filtro = unquote(partes.query)
    assert "Indicador eq 'IPCA' and Suavizada eq 'S' and baseCalculo eq 0" in filtro
    with pytest.raises(PeriodoInvalido):
        montar_url_inflacao_12_meses("PIB Total", date(2026, 1, 1), date(2026, 1, 2))


def test_url_selic_valida_reuniao() -> None:
    from mcp_sgs.fontes.focus import montar_url_selic

    url = montar_url_selic(date(2026, 12, 1), date(2026, 12, 9), "R1/2027")
    filtro = unquote(urlsplit(url).query)
    assert "Indicador eq 'Selic' and baseCalculo eq 0" in filtro
    assert "Reuniao eq 'R1/2027'" in filtro
    for ruim in ("R9/2027", "R1/27", "R1/2027' or 1 eq 1", "r1/2027"):
        with pytest.raises(PeriodoInvalido):
            montar_url_selic(date(2026, 12, 1), date(2026, 12, 9), ruim)


def test_inflacao_12_meses_decimal_e_avisos() -> None:
    cliente = Cliente([RespostaHttp(200, CORPO_12M)])
    r = fonte(cliente).inflacao_12_meses("IPCA")
    linha = r.expectativas[0]
    assert linha.mediana == Decimal("4.1") and linha.suavizada and linha.respondentes == 80
    assert any("não o valor oficial" in a for a in r.avisos)
    filtro = unquote(urlsplit(cliente.urls[0]).query)
    assert "Data ge '2026-11-09' and Data le '2026-12-09'" in filtro


def test_selic_trajetoria_da_ultima_coleta_em_ordem() -> None:
    cliente = Cliente([RespostaHttp(200, CORPO_SELIC)])
    r = fonte(cliente).selic_por_reuniao()
    assert r.ultima_coleta == date(2026, 12, 4)
    assert [e.reuniao for e in r.trajetoria_ultima_coleta] == ["R1/2027", "R2/2027"]
    assert r.trajetoria_ultima_coleta[0].mediana == Decimal("14.0")
    assert len(r.expectativas) == 3
    assert any("série 432" in a for a in r.avisos)


def test_selic_formato_inesperado() -> None:
    from mcp_sgs.fontes.focus import interpretar_selic

    with pytest.raises(ErroFonte):
        interpretar_selic(b'{"value": [{"Data": "2026-12-04", "Reuniao": "xx"}]}')
    with pytest.raises(ErroFonte):
        interpretar_selic(b'{"value": {}}')
