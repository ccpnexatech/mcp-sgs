"""Testes de simular_renda_fixa, taxa_equivalente e da tabela de tributação (sem rede).

Valores sintéticos conferíveis à mão; a conta de cada caso está no comentário.
"""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

import pytest

from mcp_sgs.nucleo.catalogo import catalogo_padrao
from mcp_sgs.nucleo.fonte import Observacao, PeriodoInvalido
from mcp_sgs.nucleo.investimentos import (
    AVISO_NAO_RECOMENDACAO,
    calcular_tributos,
    simular_renda_fixa,
    taxa_equivalente,
)
from mcp_sgs.nucleo.revisao import Verificacao
from mcp_sgs.nucleo.servico import ServicoSeries
from mcp_sgs.nucleo.transformacoes import ErroTransformacao
from mcp_sgs.nucleo.tributacao import tributacao_padrao
from testes.falsos import FonteFalsa, mensal

HOJE = date(2026, 12, 9)


def uteis(inicio: date, fim: date, valor: str) -> list[Observacao]:
    saida, d = [], inicio
    while d <= fim:
        if d.weekday() < 5:
            saida.append(Observacao(data=d, valor=Decimal(valor)))
        d += timedelta(days=1)
    return saida


def poupanca(inicio: date, meses: int, valor: str) -> list[Observacao]:
    saida, d = [], inicio
    for _ in range(meses):
        fim = date(d.year + d.month // 12, d.month % 12 + 1, d.day)
        saida.append(Observacao(data=d, valor=Decimal(valor), data_fim=fim))
        d = fim
    return saida


def servico(dados: dict[int, list[Observacao]]) -> ServicoSeries:
    return ServicoSeries(
        FonteFalsa(dados), catalogo_padrao(), hoje=lambda: HOJE, verificacao=Verificacao()
    )


# --------------------------------------------------------------- tributação


def test_tabela_de_ir_e_iof_da_lei() -> None:
    t = tributacao_padrao()
    assert [t.aliquota_ir(d) for d in (1, 180, 181, 360, 361, 720, 721)] == [
        Decimal("22.5"),
        Decimal("22.5"),
        Decimal("20"),
        Decimal("20"),
        Decimal("17.5"),
        Decimal("17.5"),
        Decimal("15"),
    ]
    assert [t.percentual_iof(d) for d in (0, 1, 2, 15, 29, 30, 400)] == [0, 96, 93, 50, 3, 0, 0]
    assert "11.033" in t.ir_regressivo.fonte and "6.306" in t.iof_regressivo.fonte


def test_ir_incide_sobre_o_rendimento_menos_iof() -> None:
    # Rendimento 100, 10 dias: IOF 66% = 66,00; IR 22,5% de 34,00 = 7,65.
    t = calcular_tributos(Decimal("100"), 10, isento_ir=False)
    assert (t.iof, t.ir) == (Decimal("66.00"), Decimal("7.65"))
    isento = calcular_tributos(Decimal("100"), 10, isento_ir=True)
    assert isento.iof == Decimal("66.00")
    assert isento.ir == 0 and isento.aliquota_ir == 0
    assert calcular_tributos(Decimal("-5"), 10, isento_ir=False).ir == 0


# ---------------------------------------------------------------- simulação


def test_cdi_curto_paga_iof_e_ir() -> None:
    # Seg 06/07/2026 a qua 08/07/2026: 2 dias úteis a 0,05% -> 1000 x 1,0005^2 = 1001,00.
    # IOF de 2 dias: 93% de 1,00 = 0,93; IR 22,5% de 0,07 = 0,02; líquido 1000,05.
    s = servico({12: uteis(date(2026, 7, 1), date(2026, 7, 31), "0.05")})
    r = simular_renda_fixa(s, Decimal("1000"), "cdi", date(2026, 7, 6), date(2026, 7, 8))
    assert (r.dias_uteis, r.dias_corridos) == (2, 2)
    assert r.valor_bruto == Decimal("1001.00")
    assert (r.tributos.iof, r.tributos.ir) == (Decimal("0.93"), Decimal("0.02"))
    assert r.valor_liquido == Decimal("1000.05")
    assert AVISO_NAO_RECOMENDACAO in r.avisos


def test_cdb_110_do_cdi_contra_lci_90_e_poupanca() -> None:
    inicio, fim = date(2025, 1, 6), date(2026, 2, 9)  # 399 dias: IR 17,5%
    dados = {
        12: uteis(inicio, fim, "0.04"),
        433: mensal(date(2025, 1, 1), ["0.5"] * 14),
        195: poupanca(inicio, 13, "0.6"),
    }
    s = servico(dados)
    cdb = simular_renda_fixa(s, Decimal("10000"), "cdi", inicio, fim, Decimal("110"))
    lci = simular_renda_fixa(s, Decimal("10000"), "cdi", inicio, fim, Decimal("90"), True)
    assert cdb.tributos.aliquota_ir == Decimal("17.5") and cdb.tributos.iof == 0
    assert lci.tributos.ir == 0 and lci.isento_ir
    du = cdb.dias_uteis
    with_ctx = Decimal("10000") * (Decimal(1) + Decimal("0.0004") * Decimal("1.1")) ** du
    assert cdb.valor_bruto == with_ctx.quantize(Decimal("0.01"))
    assert cdb.poupanca is not None and cdb.poupanca.aniversarios == 13
    # Poupança: 10000 x 1,006^13.
    poup = (Decimal("10000") * Decimal("1.006") ** 13).quantize(Decimal("0.01"))
    assert cdb.poupanca.valor_final == poup
    assert cdb.poupanca.diferenca_liquida == cdb.valor_liquido - poup
    assert cdb.ipca_no_periodo_pct is not None and cdb.rentabilidade_real_liquida_pct is not None
    assert any("11/12/2026" in a for a in lci.avisos)


def test_prefixado_conta_dias_uteis_pelo_cdi() -> None:
    inicio, fim = date(2026, 3, 2), date(2026, 3, 9)  # 5 dias úteis
    s = servico({12: uteis(inicio, fim, "0.05"), 433: mensal(date(2026, 3, 1), ["0.4"])})
    r = simular_renda_fixa(s, Decimal("1000"), "prefixado", inicio, fim, Decimal("12"))
    assert r.dias_uteis == 5
    # 1000 x 1,12^(5/252) = 1002,2510... -> 1002,25.
    assert r.valor_bruto == Decimal("1002.25")


def test_ipca_mais_usa_pro_rata_e_recusa_mes_nao_divulgado() -> None:
    inicio, fim = date(2026, 1, 1), date(2026, 3, 1)  # jan e fev inteiros
    dados = {12: uteis(inicio, fim, "0.05"), 433: mensal(date(2026, 1, 1), ["1", "1"])}
    s = servico(dados)
    r = simular_renda_fixa(s, Decimal("1000"), "ipca", inicio, fim, Decimal("0"))
    # Juro real zero: só o IPCA, 1000 x 1,01^2 = 1020,10.
    assert r.valor_bruto == Decimal("1020.10")
    assert r.ipca_no_periodo_pct == Decimal("2.0100")
    assert r.rentabilidade_real_liquida_pct is not None and r.rentabilidade_real_liquida_pct < 0
    with pytest.raises(PeriodoInvalido, match="03/2026"):
        simular_renda_fixa(s, Decimal("1000"), "ipca", inicio, date(2026, 3, 15), Decimal("6"))


def test_poupanca_so_rende_meses_completos_e_nao_paga_imposto() -> None:
    inicio = date(2026, 1, 10)
    s = servico({12: uteis(inicio, date(2026, 4, 30), "0.05"), 195: poupanca(inicio, 3, "0.5")})
    r = simular_renda_fixa(s, Decimal("1000"), "poupanca", inicio, date(2026, 4, 5))
    # 2 aniversários completos (10/02 e 10/03): 1000 x 1,005^2 = 1010,03 (1010,025 -> 1010,03).
    assert r.valor_bruto == Decimal("1010.03")
    assert r.tributos.iof == 0 and r.tributos.ir == 0
    assert r.poupanca is None and "2 meses completos" in r.regra


def test_simulacao_valida_entradas() -> None:
    s = servico({})
    with pytest.raises(PeriodoInvalido, match="até hoje"):
        simular_renda_fixa(s, Decimal("1"), "cdi", date(2026, 1, 1), date(2027, 1, 1))
    with pytest.raises(PeriodoInvalido, match="posterior"):
        simular_renda_fixa(s, Decimal("1"), "cdi", date(2026, 1, 1), date(2026, 1, 1))
    with pytest.raises(ErroTransformacao, match="taxa"):
        simular_renda_fixa(s, Decimal("1"), "prefixado", date(2026, 1, 1), date(2026, 2, 1))


# --------------------------------------------------------------- equivalente


def test_lci_90_do_cdi_equivale_a_cdb_112_5_em_200_dias() -> None:
    r = taxa_equivalente(Decimal("90"), "percentual_cdi", 200, "isento_para_tributado")
    assert r.aliquota_ir == Decimal("20")
    assert r.taxa_equivalente == Decimal("112.5000")  # 90 / 0,8
    volta = taxa_equivalente(Decimal("112.5"), "percentual_cdi", 200, "tributado_para_isento")
    assert volta.taxa_equivalente == Decimal("90.0000")


def test_equivalente_ao_ano_faz_gross_up_no_periodo() -> None:
    # 252 dias úteis, 365 corridos (IR 17,5%): 10% / 0,825 = 12,1212...% no período = ao ano.
    r = taxa_equivalente(Decimal("10"), "ao_ano", 365, "isento_para_tributado", dias_uteis=252)
    assert r.taxa_equivalente == Decimal("12.1212")
    estimado = taxa_equivalente(Decimal("10"), "ao_ano", 365, "isento_para_tributado")
    assert estimado.dias_uteis == 252 and any("estimados" in a for a in estimado.avisos)


def test_regra_da_poupanca_bate_com_a_serie_oficial_195() -> None:
    """0,5% a.m. + TR (meta Selic acima de 8,5%) reproduz a série 195 com a TR da 226.

    Cada data de aniversário usa a TR do período que termina no mesmo dia do mês seguinte.
    """
    from mcp_sgs.nucleo.investimentos import rendimento_poupanca
    from testes.test_referencias import carregar

    tr = {(o.data, o.data_fim): o.valor for o in carregar("sgs-226-2026-12.json")}
    poup = carregar("sgs-195-2026-12.json")
    assert len(poup) == 4
    for o in poup:
        taxa_tr = tr[(o.data, o.data_fim)]
        assert taxa_tr is not None and o.valor is not None
        # Qualquer meta acima de 8,5% a.a. dá a mesma remuneração adicional de 0,5% a.m.
        assert rendimento_poupanca(Decimal("9"), taxa_tr) == o.valor, o.data


def test_regra_da_poupanca_com_meta_ate_8_5() -> None:
    from mcp_sgs.nucleo.investimentos import rendimento_poupanca

    # Meta 6% a.a., TR zero: 70% x 6 = 4,2% a.a. -> (1,042)^(1/12) - 1 = 0,3434...% a.m.
    assert rendimento_poupanca(Decimal("6"), Decimal("0")) == Decimal("0.3434")
