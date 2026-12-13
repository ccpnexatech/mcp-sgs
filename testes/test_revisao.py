"""Testes da revisão metodológica em três níveis, das fichas e da verificação."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest
from pydantic import ValidationError

from mcp_sgs.nucleo.catalogo import Serie, catalogo_padrao, ler_catalogo
from mcp_sgs.nucleo.revisao import (
    Checagem,
    Verificacao,
    VerificacaoSerie,
    avaliar,
    avisos_metodologicos,
    data_de_referencia,
    ficha_markdown,
    painel_markdown,
    verificacao_padrao,
    verificar_serie,
)
from mcp_sgs.nucleo.servico import ServicoSeries
from testes.falsos import FonteFalsa, mensal

HOJE = date(2026, 12, 9)
RAIZ = Path(__file__).resolve().parents[1]


def serie(codigo: int) -> Serie:
    s = catalogo_padrao().por_codigo(codigo)
    assert s is not None
    return s


def verificacao(codigo: int, *, ok: bool = True, dias_atras: int = 10) -> Verificacao:
    momento = datetime(2026, 12, 9, tzinfo=UTC) - timedelta(days=dias_atras)
    return Verificacao(
        gerado_em=momento,
        series={
            codigo: VerificacaoSerie(
                verificado_em=momento,
                checagens=(
                    Checagem(nome="responde", ok=True, detalhe="24 valores"),
                    Checagem(nome="atualizada", ok=ok, detalhe="último valor recente"),
                ),
            )
        },
    )


def test_sem_verificacao_fica_pendente_e_diz_o_que_falta() -> None:
    s = avaliar(serie(433), Verificacao(), HOJE)
    assert s.nivel == "pendente"
    assert "ainda não rodou" in s.falta_conferir[0]
    assert any("nome e unidade" in f for f in s.falta_conferir)
    assert s.ficha == "docs/revisao/fichas/433.md"


def test_verificacao_valida_sobe_para_verificada_automaticamente() -> None:
    s = avaliar(serie(433), verificacao(433), HOJE)
    assert s.nivel == "verificada_automaticamente"
    assert s.revisado_por is None
    assert s.falta_conferir  # ainda falta a revisão humana


def test_verificacao_que_falhou_ou_expirou_volta_a_pendente() -> None:
    falhou = avaliar(serie(433), verificacao(433, ok=False), HOJE)
    assert falhou.nivel == "pendente" and "falhou (atualizada)" in falhou.falta_conferir[0]
    velha = avaliar(serie(433), verificacao(433, dias_atras=200), HOJE)
    assert velha.nivel == "pendente" and "expirou" in velha.falta_conferir[0]


def test_nenhuma_serie_do_catalogo_marcada_revisada() -> None:
    """Revisão humana só entra com o aval do revisor; este PR não marca nenhuma."""
    assert all(s.revisao.status == "pendente" for s in catalogo_padrao().series)


_SERIE_YAML = """
versao: 1
series:
  - codigo: 1
    nome: "Série de teste"
    unidade: "%"
    periodicidade: mensal
    tipo_valor: taxa
    fonte_primaria: IBGE
    tema: precos
    {extra}
    revisao: {revisao}
"""


def test_revisada_exige_revisor_data_e_ficha_completa() -> None:
    with pytest.raises(ValidationError, match="por, em"):
        ler_catalogo(_SERIE_YAML.format(extra="", revisao="{status: revisada, por: Ana}"))
    with pytest.raises(ValidationError, match="ficha incompleta"):
        ler_catalogo(
            _SERIE_YAML.format(extra="", revisao="{status: revisada, por: Ana, em: 2026-12-01}")
        )
    completa = (
        "metodologia: {documentacao: ['https://www.ibge.gov.br/x'], revisavel: false, "
        "quebras_levantadas: true, divulgacao: 'Mensal.'}"
    )
    cat = ler_catalogo(
        _SERIE_YAML.format(extra=completa, revisao="{status: revisada, por: Ana, em: 2026-12-01}")
    )
    s = avaliar(cat.series[0], Verificacao(), HOJE)
    assert (s.nivel, s.revisado_por, s.revisado_em) == ("revisada", "Ana", date(2026, 12, 1))
    assert s.falta_conferir == []


def test_fontes_da_ficha_precisam_ser_https() -> None:
    extra = "metodologia: {documentacao: ['http://exemplo.com']}"
    with pytest.raises(ValidationError, match="https"):
        ler_catalogo(_SERIE_YAML.format(extra=extra, revisao="{status: pendente}"))


def test_aviso_de_quebra_so_quando_o_periodo_atravessa_a_data() -> None:
    ipca = serie(433)
    dentro = avisos_metodologicos(ipca, date(2019, 1, 1), date(2021, 1, 1), HOJE, Verificacao())
    assert any("Quebra de série em 01/2020" in a for a in dentro)
    fora = avisos_metodologicos(ipca, date(2023, 1, 1), date(2024, 1, 1), HOJE, Verificacao())
    assert not any("Quebra" in a for a in fora)
    assert any("pendente" in a for a in fora)


def test_aviso_de_serie_revisavel_menciona_safras() -> None:
    avisos = avisos_metodologicos(
        serie(24364), date(2024, 1, 1), date(2024, 6, 1), HOJE, verificacao(24364)
    )
    assert any("verificada automaticamente" in a for a in avisos)
    assert any("sem safras" in a and "base 2022" in a for a in avisos)


def test_obter_repassa_avisos_e_cita_o_produtor() -> None:
    fonte = FonteFalsa({433: mensal(date(2019, 11, 1), ["0.5"] * 4)})
    servico = ServicoSeries(fonte, catalogo_padrao(), hoje=lambda: HOJE, verificacao=Verificacao())
    r = servico.obter(433, date(2019, 11, 1), date(2020, 2, 1))
    assert any("Quebra de série em 01/2020" in a for a in r.avisos)
    assert r.como_citar.startswith("IBGE, via Banco Central do Brasil, SGS, série 433")
    meta = servico.descrever(433)
    assert meta is not None
    assert meta.revisao_metodologica == meta.revisao.nivel == "pendente"
    assert meta.metodologia.revisavel is False


def test_verificar_serie_com_fonte_falsa() -> None:
    valores = mensal(date(1995, 1, 1), ["0.3"] * (12 * 32))  # jan/1995 a dez/2026
    fonte = FonteFalsa({433: valores})
    agora = datetime(2026, 12, 9, 12, tzinfo=UTC)
    v = verificar_serie(serie(433), fonte, agora=lambda: agora)
    assert v.passou, v.checagens
    assert v.primeira_data == date(1995, 1, 1)
    assert {c.nome for c in v.checagens} >= {"responde", "periodicidade", "atualizada"}


def test_verificar_serie_parada_falha_em_atualizada() -> None:
    fonte = FonteFalsa({433: mensal(date(2024, 1, 1), ["0.3"] * 12)})  # para em dez/2024
    agora = datetime(2026, 12, 9, 12, tzinfo=UTC)
    v = verificar_serie(serie(433), fonte, agora=lambda: agora)
    assert not v.passou
    assert [c.nome for c in v.checagens if not c.ok] == ["atualizada", "quebras_dentro_da_serie"]


def test_verificar_serie_que_nao_responde() -> None:
    v = verificar_serie(serie(433), FonteFalsa({}), agora=lambda: datetime.now(UTC))
    assert not v.passou and v.checagens[0].nome == "responde"


def test_fichas_e_painel_atualizados() -> None:
    """Os arquivos em docs/revisao/ batem com o catálogo e a verificação.

    Se falhar: rode ``uv run python scripts/gerar_fichas.py`` e faça commit."""
    cat, ver = catalogo_padrao(), verificacao_padrao()
    hoje = data_de_referencia(ver)
    pasta = RAIZ / "docs" / "revisao"
    assert (pasta / "painel.md").read_text(encoding="utf-8") == painel_markdown(cat, ver, hoje)
    for s in cat.series:
        ficha = (pasta / "fichas" / f"{s.codigo}.md").read_text(encoding="utf-8")
        assert ficha == ficha_markdown(s, ver, hoje), s.codigo
