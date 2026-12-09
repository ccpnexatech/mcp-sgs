"""Testes da bateria do portão da fase 1 (sem rede)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from mcp_sgs.bateria import Resposta, _numero, avaliar, carregar_perguntas, montar_gabarito
from mcp_sgs.nucleo.catalogo import catalogo_padrao
from mcp_sgs.nucleo.servico import ServicoSeries
from testes.falsos import FonteFalsa, mensal


def test_bateria_tem_trinta_perguntas_validas_no_catalogo() -> None:
    perguntas = carregar_perguntas()
    assert len(perguntas) == 30
    cat = catalogo_padrao()
    for p in perguntas:
        serie = cat.por_codigo(p.gabarito.codigo)
        assert serie is not None, p.id
        if p.gabarito.transformacao:
            assert p.gabarito.transformacao in serie.transformacoes_permitidas(), p.id


def test_montar_gabarito_e_avaliar() -> None:
    perguntas = [p for p in carregar_perguntas() if p.id == "igpm-12m-dez24"]
    fonte = FonteFalsa({189: mensal(date(2024, 1, 1), ["1"] * 12)})
    servico = ServicoSeries(fonte, catalogo_padrao(), hoje=lambda: date(2026, 12, 9))
    esperados = montar_gabarito(perguntas, servico)
    assert esperados[0].valor == Decimal("12.6825")
    respostas = [
        Resposta(
            id="igpm-12m-dez24",
            modelo="m",
            com_ferramenta=True,
            valor="12,68",
            custo_usd=Decimal("0.02"),
        ),
        Resposta(
            id="igpm-12m-dez24",
            modelo="m",
            com_ferramenta=False,
            valor="11.9",
            custo_usd=Decimal("0.01"),
        ),
    ]
    placares = {p.com_ferramenta: p for p in avaliar(perguntas, esperados, respostas)}
    assert placares[True].acertos == 1
    assert placares[True].custo_por_resposta_correta_usd == Decimal("0.020000")
    assert placares[False].acertos == 0
    assert placares[False].custo_por_resposta_correta_usd is None


def test_numero_aceita_formatos() -> None:
    assert _numero("4,83%") == Decimal("4.83")
    assert _numero("1.234,5") == Decimal("1234.5")
    assert _numero("abc") is None
    assert _numero(None) is None
