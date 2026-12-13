"""Testes de comparar, resumir, corrigir valor e listar transformações (sem rede)."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

import pytest

from mcp_sgs.nucleo.analises import comparar, corrigir, listar_transformacoes, resumir
from mcp_sgs.nucleo.catalogo import catalogo_padrao
from mcp_sgs.nucleo.fonte import Observacao, PeriodoInvalido
from mcp_sgs.nucleo.servico import ServicoSeries
from mcp_sgs.nucleo.transformacoes import ErroTransformacao
from testes.falsos import FonteFalsa, mensal
from testes.test_referencias import carregar

HOJE = date(2026, 12, 9)


def servico(dados: dict[int, list[Observacao]]) -> ServicoSeries:
    return ServicoSeries(FonteFalsa(dados), catalogo_padrao(), hoje=lambda: HOJE)


def dias_uteis(inicio: date, fim: date, valor: str) -> list[Observacao]:
    dias = []
    d = inicio
    while d <= fim:
        if d.weekday() < 5:
            dias.append(Observacao(data=d, valor=Decimal(valor)))
        d += timedelta(days=1)
    return dias


# ------------------------------------------------------------ listar_transformacoes


def test_listar_todas_documentadas() -> None:
    r = listar_transformacoes(servico({}))
    nomes = {t.nome for t in r.transformacoes}
    assert {"juro_real_12_meses", "media_mensal", "anualizar", "media_movel_3_meses"} <= nomes
    assert all(t.formula and t.quando_usar for t in r.transformacoes)


def test_listar_por_serie_indica_equivalente_oficial() -> None:
    r = listar_transformacoes(servico({}), 433)
    acumulado = next(t for t in r.transformacoes if t.nome == "acumulado_12_meses")
    assert acumulado.serie_oficial_equivalente == 13522
    assert "juro_real" not in {t.nome for t in r.transformacoes}
    desemprego = listar_transformacoes(servico({}), 24369)
    assert desemprego.transformacoes == [] and "não aceita" in desemprego.observacao
    with pytest.raises(ErroTransformacao, match="catálogo"):
        listar_transformacoes(servico({}), 99999)


# ------------------------------------------------------------------ comparar_series


def test_comparar_alinha_por_data_na_ordem_pedida() -> None:
    s = servico(
        {
            433: mensal(date(2024, 1, 1), ["0.42", "0.83", "0.16"]),
            189: mensal(date(2024, 2, 1), ["-0.52", "-0.47", "0.31"]),
        }
    )
    r = comparar(s, [433, 189], date(2024, 1, 1), date(2024, 4, 1))
    assert [linha.data for linha in r.linhas] == [date(2024, 2, 1), date(2024, 3, 1)]
    assert r.linhas[0].valores == [Decimal("0.83"), Decimal("-0.52")]
    assert [x.codigo for x in r.series] == [433, 189]
    assert len(r.proveniencia) == 2 and len(r.como_citar) == 2
    uniao = comparar(s, [433, 189], date(2024, 1, 1), date(2024, 4, 1), alinhamento="uniao")
    assert uniao.linhas[0].valores == [Decimal("0.42"), None]
    assert uniao.linhas[-1].valores == [None, Decimal("0.31")]


def test_comparar_recusa_periodicidades_diferentes_e_sugere_agregar() -> None:
    s = servico(
        {
            433: mensal(date(2024, 1, 1), ["0.42", "0.83"]),
            1: dias_uteis(date(2024, 1, 1), date(2024, 2, 29), "5.0"),
        }
    )
    with pytest.raises(ErroTransformacao, match="media_mensal"):
        comparar(s, [433, 1], date(2024, 1, 1), date(2024, 2, 29))
    r = comparar(s, [433, 1], date(2024, 1, 1), date(2024, 2, 29), [None, "media_mensal"])
    assert [linha.valores for linha in r.linhas] == [
        [Decimal("0.42"), Decimal("5.0000")],
        [Decimal("0.83"), Decimal("5.0000")],
    ]
    assert r.series[1].periodicidade == "mensal"
    assert any("unidades diferentes" in a for a in r.avisos)


def test_comparar_repassa_avisos_com_codigo_e_valida_tamanho() -> None:
    s = servico({433: mensal(date(2023, 1, 1), ["1"] * 24), 189: []})
    r = comparar(s, [433, 189], date(2024, 1, 1), date(2024, 3, 1), ["acumulado_12_meses"])
    assert any(a.startswith("[série 433]") and "13522" in a for a in r.avisos)
    assert any(a.startswith("[série 189]") for a in r.avisos)
    with pytest.raises(PeriodoInvalido):
        comparar(s, [433])
    with pytest.raises(PeriodoInvalido, match="1 item"):
        comparar(s, [433, 189, 188], transformacoes=[None, None])


# -------------------------------------------------------------------- resumir_serie


def test_resumir_taxa_mensal() -> None:
    valores: list[str | None] = [
        "0.5",
        "0.3",
        "0.9",
        "0.2",
        "0.4",
        "0.1",
        "0.2",
        "0.3",
        "0.4",
        "0.5",
        "0.6",
        "0.7",
    ]
    s = servico({433: mensal(date(2024, 1, 1), valores)})
    r = resumir(s, 433, date(2024, 1, 1), date(2024, 12, 1))
    assert r.ultimo is not None and r.ultimo.valor == Decimal("0.7")
    assert r.maximo is not None and r.maximo.data == date(2024, 3, 1)
    assert r.minimo is not None and r.minimo.data == date(2024, 6, 1)
    # 0,7 é maior que o mês anterior; o último valor >= 0,7 foi 0,9 em 03/2024.
    assert r.ultimo_e_o_maior_desde == date(2024, 3, 1)
    assert "o maior desde 03/2024" in r.leitura
    assert r.acumulado_no_periodo == r.ultimos_12_meses
    assert r.acumulado_no_periodo is not None and r.variacao_no_periodo is None
    assert r.media == Decimal("0.4250") and r.mediana == Decimal("0.4000")
    assert r.dias_desde_o_ultimo_dado == (HOJE - date(2024, 12, 1)).days


def test_resumir_nivel_e_maior_do_periodo() -> None:
    s = servico({20539: mensal(date(2024, 1, 1), [str(100 + i) for i in range(13)])})
    r = resumir(s, 20539, date(2024, 1, 1), date(2025, 1, 1))
    assert r.variacao_no_periodo == Decimal("12.0000")
    assert r.ultimos_12_meses == Decimal("12.0000")
    assert r.ultimo_e_o_maior_desde is None
    assert "o maior do período consultado" in r.leitura


def test_resumir_sem_valores_e_sem_12_meses() -> None:
    vazio = resumir(servico({433: []}), 433, date(2024, 1, 1), date(2024, 3, 1))
    assert vazio.ultimo is None and vazio.leitura == "Sem valores no período consultado."
    curto = resumir(servico({433: mensal(date(2024, 1, 1), ["1", "2"])}), 433, date(2024, 1, 1))
    assert curto.ultimos_12_meses is None
    assert any("12 meses não calculados" in a for a in curto.avisos)


# ------------------------------------------------------------------- corrigir_valor


def test_corrigir_ipca_inclui_mes_inicial_e_final() -> None:
    s = servico({433: mensal(date(2024, 1, 1), ["1", "1", "1", "1"])})
    r = corrigir(s, Decimal("100"), "ipca", date(2024, 1, 15), date(2024, 3, 20))
    # Jan, fev e mar: 100 x 1,01^3 = 103,0301 -> R$ 103,03.
    assert r.periodos_usados == 3
    assert r.valor_corrigido == Decimal("103.03")
    assert r.fator == Decimal("1.0303010000")
    assert r.variacao_percentual == Decimal("3.0301")
    assert (r.primeiro_periodo, r.ultimo_periodo) == (date(2024, 1, 1), date(2024, 3, 1))
    assert "inclusive" in r.regra
    um_mes = corrigir(s, Decimal("100"), "ipca", date(2024, 2, 1), date(2024, 2, 1))
    assert um_mes.valor_corrigido == Decimal("101.00")


def test_corrigir_recusa_mes_nao_publicado_e_antes_do_real() -> None:
    s = servico({189: mensal(date(2024, 1, 1), ["1", "1"])})
    with pytest.raises(PeriodoInvalido, match="03/2024"):
        corrigir(s, Decimal("100"), "igpm", date(2024, 1, 1), date(2024, 3, 1))
    with pytest.raises(PeriodoInvalido, match="Plano Real"):
        corrigir(s, Decimal("100"), "igpm", date(1990, 1, 1), date(2024, 1, 1))
    with pytest.raises(PeriodoInvalido, match="futuro"):
        corrigir(s, Decimal("100"), "igpm", date(2024, 1, 1), date(2027, 1, 1))


def test_corrigir_selic_diaria_exclui_data_final() -> None:
    # Segunda 01/07/2024 a segunda 08/07/2024: entram 01 a 05/07 (5 dias úteis).
    s = servico({11: dias_uteis(date(2024, 7, 1), date(2024, 7, 31), "0.04")})
    r = corrigir(s, Decimal("1000"), "selic", date(2024, 7, 1), date(2024, 7, 8))
    assert r.periodos_usados == 5
    assert r.ultimo_periodo == date(2024, 7, 5)
    # 1000 x 1,0004^5 = 1002,0024... -> R$ 1.002,00.
    assert r.valor_corrigido == Decimal("1002.00")
    mesmo_dia = corrigir(s, Decimal("1000"), "selic", date(2024, 7, 1), date(2024, 7, 1))
    assert mesmo_dia.periodos_usados == 0 and mesmo_dia.valor_corrigido == Decimal("1000.00")


def test_corrigir_ipca_2024_bate_com_acumulado_oficial() -> None:
    """R$ 100 corrigidos de 01/2024 a 12/2024 pelo IPCA = IPCA de 2024 (série 13522, dez)."""
    s = servico({433: carregar("sgs-433-2023-2024.json")})
    r = corrigir(s, Decimal("100"), "ipca", date(2024, 1, 1), date(2024, 12, 1))
    oficial = {o.data: o.valor for o in carregar("sgs-13522-2023-2024.json")}
    assert r.variacao_percentual.quantize(Decimal("0.01")) == oficial[date(2024, 12, 1)]
    assert any("Calculadora do Cidadão" in a for a in r.avisos)


# ------------------------------------------- transformações novas passando pelo serviço


def test_obter_juro_real_12_meses_cita_as_duas_series() -> None:
    s = servico(
        {
            4390: mensal(date(2023, 1, 1), ["1"] * 24),
            433: mensal(date(2023, 1, 1), ["0.5"] * 24),
        }
    )
    r = s.obter(4390, date(2024, 1, 1), date(2024, 2, 1), "juro_real_12_meses")
    assert [p.valor for p in r.observacoes] == [Decimal("6.1363")] * 2
    assert [p.codigo for p in r.proveniencia] == [4390, 433]
    assert any("Fisher" in a and "ex-post" in a for a in r.avisos)
    with pytest.raises(ErroTransformacao, match="não se aplica"):
        s.obter(433, date(2024, 1, 1), date(2024, 2, 1), "juro_real")


def test_obter_media_mensal_comeca_no_dia_1_e_avisa_mes_incompleto() -> None:
    s = servico({1: dias_uteis(date(2026, 11, 1), date(2026, 12, 8), "5.5")})
    r = s.obter(1, date(2026, 11, 15), None, "media_mensal")
    assert r.inicio == date(2026, 11, 1)
    assert [p.data for p in r.observacoes] == [date(2026, 11, 1), date(2026, 12, 1)]
    assert any("12/2026 está incompleto" in a for a in r.avisos)


def test_obter_anualizar_usa_a_periodicidade_da_serie() -> None:
    s = servico({11: [Observacao(data=date(2025, 7, 1), valor=Decimal("0.055131"))]})
    r = s.obter(11, date(2025, 7, 1), date(2025, 7, 1), "anualizar")
    assert r.observacoes[0].valor == Decimal("14.9000")
    assert r.unidade == "% a.a."
    assert any("1178" in a for a in r.avisos)


def test_corrigir_pela_poupanca_conta_aniversarios() -> None:
    inicio = date(2026, 1, 30)  # dia 30: aniversário no dia 1 do mês seguinte
    serie = []
    d = date(2026, 2, 1)
    for _ in range(3):
        fim = date(d.year + d.month // 12, d.month % 12 + 1, 1)
        serie.append(Observacao(data=d, valor=Decimal("0.5"), data_fim=fim))
        d = fim
    s = servico({195: serie})
    r = corrigir(s, Decimal("1000"), "poupanca", inicio, date(2026, 4, 15))
    # Aniversários 01/02 -> 01/03 e 01/03 -> 01/04: 1000 x 1,005^2 = 1010,025 -> 1010,03.
    assert r.periodos_usados == 2
    assert r.valor_corrigido == Decimal("1010.03")
    with pytest.raises(PeriodoInvalido, match="04/05/2012"):
        corrigir(s, Decimal("1000"), "poupanca", date(2010, 1, 1), date(2026, 1, 1))
