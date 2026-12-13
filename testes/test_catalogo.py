"""Testes do catálogo curado e da busca."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from mcp_sgs.nucleo.catalogo import catalogo_padrao, ler_catalogo, normalizar
from mcp_sgs.nucleo.transformacoes import REGISTRO


def test_catalogo_carrega_e_valida() -> None:
    cat = catalogo_padrao()
    assert 25 <= len(cat.series) <= 40
    assert cat.por_codigo(433) is not None
    assert cat.por_codigo(999999) is None


def test_nenhuma_serie_marcada_revisada_sem_revisor() -> None:
    for serie in catalogo_padrao().series:
        if serie.revisao.status == "revisada":
            assert serie.revisao.por


def test_transformacoes_coerentes_com_tipo() -> None:
    cat = catalogo_padrao()
    ipca = cat.por_codigo(433)
    assert ipca is not None
    assert "acumulado_12_meses" in ipca.transformacoes_permitidas()
    assert "variacao_percentual" not in ipca.transformacoes_permitidas()
    meta = cat.por_codigo(432)
    assert meta is not None and meta.transformacoes_permitidas() == ["media_mensal", "fim_de_mes"]
    desemprego = cat.por_codigo(24369)
    assert desemprego is not None and desemprego.transformacoes_permitidas() == []
    selic_diaria = cat.por_codigo(11)
    assert selic_diaria is not None
    assert "acumulado_12_meses" not in selic_diaria.transformacoes_permitidas()
    assert {"acumulado_mensal", "anualizar"} <= set(selic_diaria.transformacoes_permitidas())
    ipca_juro = ipca.transformacoes_permitidas()
    assert "juro_real" not in ipca_juro and "anualizar" in ipca_juro
    selic_mes = cat.por_codigo(4390)
    assert selic_mes is not None and "juro_real_12_meses" in selic_mes.transformacoes_permitidas()
    for serie in cat.series:
        for nome in serie.transformacoes_permitidas():
            assert serie.tipo_valor in REGISTRO[nome].tipos_aceitos


@pytest.mark.parametrize(
    ("termo", "codigo_esperado"),
    [
        ("inflação", 433),
        ("IPCA", 433),
        ("inflacao acumulada em 12 meses", 13522),
        ("aluguel", 189),
        ("selic", 432),
        ("desemprego", 24369),
        ("dívida bruta", 13762),
        ("poupança", 195),
        ("4390", 4390),
        ("IBC-Br", 24363),
        ("dólar", 1),
        ("ptax compra", 10813),
    ],
)
def test_busca_acha_a_serie_certa_primeiro(termo: str, codigo_esperado: int) -> None:
    resultado = catalogo_padrao().buscar(termo)
    assert resultado and resultado[0].codigo == codigo_esperado


def test_busca_limita_a_dez_e_ignora_vazio() -> None:
    assert len(catalogo_padrao().buscar("taxa de juros", limite=50)) <= 10
    assert catalogo_padrao().buscar("   ") == []
    assert catalogo_padrao().buscar("xyzabc") == []


def test_normalizar() -> None:
    assert normalizar("Inflação  ÍNDICE-15") == "inflacao indice 15"


@pytest.mark.parametrize(
    "yaml_ruim",
    [
        "versao: 1\nseries:\n- {codigo: 1, nome: abc, unidade: x, periodicidade: mensal, "
        "tipo_valor: taxa, fonte_primaria: x, tema: precos, revisao: {status: revisada}}",
        "versao: 1\nseries:\n- {codigo: 1, nome: abc, unidade: x, periodicidade: semanal, "
        "tipo_valor: taxa, fonte_primaria: x, tema: precos, revisao: {status: pendente}}",
        "versao: 1\nseries:\n- {codigo: 1, nome: abc, unidade: x, periodicidade: mensal, "
        "tipo_valor: taxa, fonte_primaria: x, tema: precos, campo_extra: 1, "
        "revisao: {status: pendente}}",
        "versao: 1\nseries:\n- {codigo: 1, nome: abc, unidade: x, periodicidade: mensal, "
        "tipo_valor: taxa, fonte_primaria: x, tema: precos, equivalentes: {acumulado_12_meses: 2},"
        " revisao: {status: pendente}}",
    ],
)
def test_catalogo_invalido_falha(yaml_ruim: str) -> None:
    with pytest.raises(ValidationError):
        ler_catalogo(yaml_ruim)
