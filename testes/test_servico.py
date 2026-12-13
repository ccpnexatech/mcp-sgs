"""Testes do serviço do núcleo com fonte falsa."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from mcp_sgs.nucleo.catalogo import catalogo_padrao
from mcp_sgs.nucleo.fonte import PeriodoInvalido
from mcp_sgs.nucleo.servico import AVISO_FORA_DO_CATALOGO, ServicoSeries
from mcp_sgs.nucleo.transformacoes import ErroTransformacao
from testes.falsos import FonteFalsa, mensal

HOJE = date(2026, 12, 9)


def servico(fonte: FonteFalsa) -> ServicoSeries:
    return ServicoSeries(fonte, catalogo_padrao(), hoje=lambda: HOJE)


def test_obter_sem_transformacao_com_proveniencia() -> None:
    fonte = FonteFalsa({433: mensal(date(2024, 1, 1), ["0.42", "0.83"])})
    r = servico(fonte).obter(433, date(2024, 1, 1), date(2024, 2, 1))
    assert [p.valor for p in r.observacoes] == [Decimal("0.42"), Decimal("0.83")]
    assert r.unidade == "% a.m."
    assert r.proveniencia[0].codigo == 433
    assert "série 433" in r.como_citar and "09/12/2026" in r.como_citar
    assert any("revisão metodológica pendente" in a.lower() for a in r.avisos)


def test_acumulado_12_meses_busca_historico_extra() -> None:
    fonte = FonteFalsa({433: mensal(date(2023, 1, 1), ["1"] * 24)})
    r = servico(fonte).obter(433, date(2024, 1, 1), date(2024, 3, 1), "acumulado_12_meses")
    assert fonte.pedidos[0] == (433, date(2023, 2, 1), date(2024, 3, 1))
    assert [p.data for p in r.observacoes] == [date(2024, 1, 1), date(2024, 2, 1), date(2024, 3, 1)]
    assert all(p.valor == Decimal("12.6825") for p in r.observacoes)
    assert r.unidade == "% em 12 meses"
    assert any("13522" in a for a in r.avisos)


def test_transformacao_incompativel_e_recusada() -> None:
    fonte = FonteFalsa({432: []})
    with pytest.raises(ErroTransformacao, match="não se aplica"):
        servico(fonte).obter(432, date(2024, 1, 1), date(2024, 3, 1), "acumulado_12_meses")
    with pytest.raises(ErroTransformacao, match="desconhecida"):
        servico(fonte).obter(433, date(2024, 1, 1), date(2024, 3, 1), "media_movel")


def test_serie_fora_do_catalogo() -> None:
    fonte = FonteFalsa({99999: mensal(date(2024, 1, 1), ["5"])})
    r = servico(fonte).obter(99999, date(2024, 1, 1), date(2024, 1, 31))
    assert AVISO_FORA_DO_CATALOGO in r.avisos
    assert r.nome == "Série 99999 do SGS"
    with pytest.raises(ErroTransformacao):
        servico(fonte).obter(99999, date(2024, 1, 1), date(2024, 1, 31), "rebasear")


def test_deflacionar_usa_ipca_e_cita_as_duas_fontes() -> None:
    fonte = FonteFalsa(
        {
            20539: mensal(date(2024, 1, 1), ["100", "100", "100"]),
            433: mensal(date(2024, 1, 1), ["0", "10", "10"]),
        }
    )
    r = servico(fonte).obter(20539, date(2024, 1, 1), date(2024, 3, 31), "deflacionar")
    assert [p.valor for p in r.observacoes] == [
        Decimal("121.0000"),
        Decimal("110.0000"),
        Decimal("100.0000"),
    ]
    assert [p.codigo for p in r.proveniencia] == [20539, 433]
    assert "03/2024" in r.unidade


def test_deflator_invalido() -> None:
    fonte = FonteFalsa({20539: mensal(date(2024, 1, 1), ["100"])})
    with pytest.raises(ErroTransformacao, match="deflatora"):
        servico(fonte).obter(
            20539, date(2024, 1, 1), date(2024, 1, 31), "deflacionar", serie_deflatora=432
        )


def test_periodo_padrao_e_fim_limitado_a_hoje() -> None:
    fonte = FonteFalsa({433: []})
    r = servico(fonte).obter(433, fim=date(2030, 1, 1))
    assert r.fim == HOJE
    assert r.inicio == date(2025, 12, 1)
    assert any("não tem valores" in a for a in r.avisos)
    assert servico(fonte).obter(432).inicio == date(2026, 11, 9)


def test_periodo_invertido() -> None:
    with pytest.raises(PeriodoInvalido):
        servico(FonteFalsa({})).obter(433, date(2024, 2, 1), date(2024, 1, 1))


def test_buscar_e_descrever() -> None:
    s = servico(FonteFalsa({}))
    assert s.buscar("inflação")[0].codigo == 433
    meta = s.descrever(433)
    assert meta is not None and "hdOidSerieMetadados=433" in meta.url_metadados
    assert s.descrever(99999) is None
