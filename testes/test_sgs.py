"""Testes do adaptador SGS, sem rede (cliente HTTP falso)."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime
from decimal import Decimal
from urllib.parse import parse_qs, urlsplit

import pytest

from mcp_sgs.fontes.sgs import (
    ClienteUrllib,
    FonteSGS,
    LimitadorPorMinuto,
    RespostaHttp,
    interpretar,
    janelas,
    montar_url,
)
from mcp_sgs.nucleo.fonte import ErroFonte, PeriodoInvalido

AGORA = datetime(2026, 12, 9, 12, 0, tzinfo=UTC)


class ClienteFalso:
    def __init__(self, respostas: list[RespostaHttp | Exception]) -> None:
        self.respostas = list(respostas)
        self.urls: list[str] = []

    def get(self, url: str, timeout: float) -> RespostaHttp:
        assert timeout == 30.0
        self.urls.append(url)
        resposta = self.respostas.pop(0)
        if isinstance(resposta, Exception):
            raise resposta
        return resposta


def json_sgs(*pares: tuple[str, str]) -> bytes:
    return json.dumps([{"data": d, "valor": v} for d, v in pares]).encode()


def fonte(cliente: ClienteFalso) -> FonteSGS:
    return FonteSGS(
        cliente=cliente,
        limitador=LimitadorPorMinuto(limite=1000),
        agora=lambda: AGORA,
        dormir=lambda _s: None,
    )


def test_janelas_respeitam_dez_anos() -> None:
    resultado = janelas(date(2000, 1, 1), date(2025, 6, 30))
    assert resultado == [
        (date(2000, 1, 1), date(2009, 12, 31)),
        (date(2010, 1, 1), date(2019, 12, 31)),
        (date(2020, 1, 1), date(2025, 6, 30)),
    ]


def test_janelas_com_29_de_fevereiro() -> None:
    resultado = janelas(date(2004, 2, 29), date(2020, 1, 1))
    assert resultado[0] == (date(2004, 2, 29), date(2014, 2, 27))
    assert resultado[1][0] == date(2014, 2, 28)


def test_janela_unica_e_periodo_invertido() -> None:
    assert janelas(date(2024, 1, 1), date(2024, 1, 1)) == [(date(2024, 1, 1), date(2024, 1, 1))]
    with pytest.raises(PeriodoInvalido):
        janelas(date(2024, 1, 2), date(2024, 1, 1))


def test_montar_url_formato_oficial() -> None:
    url = montar_url(433, date(2024, 1, 1), date(2024, 12, 31))
    partes = urlsplit(url)
    assert (partes.scheme, partes.hostname) == ("https", "api.bcb.gov.br")
    assert partes.path == "/dados/serie/bcdata.sgs.433/dados"
    assert parse_qs(partes.query) == {
        "formato": ["json"],
        "dataInicial": ["01/01/2024"],
        "dataFinal": ["31/12/2024"],
    }


def test_montar_url_rejeita_codigo_invalido() -> None:
    with pytest.raises(PeriodoInvalido):
        montar_url(0, date(2024, 1, 1), date(2024, 1, 2))


def test_interpretar_preserva_valor_exato() -> None:
    obs = interpretar(json_sgs(("01/01/2024", "0.42"), ("01/02/2024", "")))
    assert obs[0].data == date(2024, 1, 1)
    assert obs[0].valor == Decimal("0.42")
    assert obs[1].valor is None


@pytest.mark.parametrize(
    "corpo",
    [
        b"<html>",
        b'{"a": 1}',
        b'[{"data": "2024-01-01", "valor": "1"}]',
        b'[{"data": "01/01/2024"}]',
        b'[{"data": "01/01/2024", "valor": "abc"}]',
        b'[{"data": "01/01/2024", "valor": "NaN"}]',
    ],
)
def test_interpretar_falha_alto_com_formato_inesperado(corpo: bytes) -> None:
    with pytest.raises(ErroFonte):
        interpretar(corpo)


def test_obter_pagina_e_junta_janelas() -> None:
    cliente = ClienteFalso(
        [
            RespostaHttp(200, json_sgs(("01/01/2005", "1.0"))),
            RespostaHttp(200, json_sgs(("01/01/2015", "2.0"), ("01/01/2010", "1.5"))),
        ]
    )
    resultado = fonte(cliente).obter(433, date(2005, 1, 1), date(2016, 1, 1))
    assert len(cliente.urls) == 2
    assert [o.data for o in resultado.observacoes] == [
        date(2005, 1, 1),
        date(2010, 1, 1),
        date(2015, 1, 1),
    ]
    assert resultado.proveniencia.urls == tuple(cliente.urls)
    assert resultado.proveniencia.consultado_em == AGORA
    assert resultado.proveniencia.codigo == 433
    assert "ODbL" in resultado.proveniencia.licenca
    assert not resultado.proveniencia.do_cache


def test_obter_404_significa_sem_valores() -> None:
    cliente = ClienteFalso([RespostaHttp(404, b'{"error": "Value(s) not found"}')])
    assert fonte(cliente).obter(433, date(2024, 1, 1), date(2024, 1, 2)).observacoes == ()


def test_obter_tenta_de_novo_em_erro_temporario() -> None:
    cliente = ClienteFalso(
        [TimeoutError(), RespostaHttp(503, b""), RespostaHttp(200, json_sgs(("01/01/2024", "1")))]
    )
    resultado = fonte(cliente).obter(433, date(2024, 1, 1), date(2024, 1, 31))
    assert len(resultado.observacoes) == 1


def test_obter_desiste_apos_tres_tentativas() -> None:
    cliente = ClienteFalso([RespostaHttp(503, b"")] * 3)
    with pytest.raises(ErroFonte, match="3 tentativas"):
        fonte(cliente).obter(433, date(2024, 1, 1), date(2024, 1, 31))


def test_obter_nao_repete_erro_definitivo() -> None:
    cliente = ClienteFalso([RespostaHttp(400, b"")])
    with pytest.raises(ErroFonte, match="HTTP 400"):
        fonte(cliente).obter(433, date(2024, 1, 1), date(2024, 1, 31))
    assert len(cliente.urls) == 1


def test_obter_rejeita_inicio_no_futuro() -> None:
    with pytest.raises(PeriodoInvalido):
        fonte(ClienteFalso([])).obter(433, date(2027, 1, 1), date(2027, 2, 1))


def test_cliente_recusa_outro_dominio() -> None:
    with pytest.raises(ErroFonte, match="Domínio"):
        ClienteUrllib().get("https://exemplo.com/x", 1.0)
    with pytest.raises(ErroFonte, match="Domínio"):
        ClienteUrllib().get("http://api.bcb.gov.br/x", 1.0)


def test_limitador_espera_quando_estoura() -> None:
    tempo = [0.0]
    esperas: list[float] = []

    def dormir(s: float) -> None:
        esperas.append(s)
        tempo[0] += s

    limitador = LimitadorPorMinuto(limite=2, relogio=lambda: tempo[0], dormir=dormir)
    limitador.aguardar()
    tempo[0] = 10.0
    limitador.aguardar()
    limitador.aguardar()
    assert esperas == [50.0]


def test_interpretar_le_data_fim_da_poupanca() -> None:
    corpo = b'[{"data": "03/12/2026", "dataFim": "03/01/2027", "valor": "0.6395"}]'
    obs = interpretar(corpo)[0]
    assert obs.data_fim == date(2027, 1, 3)
    assert obs.valor == Decimal("0.6395")
