"""Testes das transformações com valores sintéticos conferíveis à mão.

Os testes contra valores oficiais ficam em test_referencias.py.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from decimal import Decimal

import pytest

from mcp_sgs.nucleo.fonte import Observacao
from mcp_sgs.nucleo.transformacoes import (
    REGISTRO,
    ErroTransformacao,
    TipoValor,
    acumulado_12_meses,
    acumulado_no_periodo,
    deflacionar,
    numero_indice,
    obter_transformacao,
    rebasear,
    variacao_12_meses,
    variacao_percentual,
)


def mensal(valores: Sequence[str | None], ano: int = 2023, mes: int = 1) -> list[Observacao]:
    resultado = []
    for i, v in enumerate(valores):
        m = mes - 1 + i
        resultado.append(
            Observacao(
                data=date(ano + m // 12, m % 12 + 1, 1),
                valor=None if v is None else Decimal(v),
            )
        )
    return resultado


def valores(obs: list[Observacao]) -> list[Decimal | None]:
    return [o.valor for o in obs]


def test_variacao_percentual() -> None:
    obs = mensal(["100", "110", "99", None, "50"])
    assert valores(variacao_percentual(obs)) == [
        None,
        Decimal("10.0000"),
        Decimal("-10.0000"),
        None,
        None,
    ]


def test_variacao_percentual_base_zero_sai_none() -> None:
    assert valores(variacao_percentual(mensal(["0", "5"]))) == [None, None]


def test_variacao_12_meses() -> None:
    obs = mensal(["100"] + ["101"] * 11 + ["105"])
    resultado = variacao_12_meses(obs)
    assert resultado[-1].valor == Decimal("5.0000")
    assert all(o.valor is None for o in resultado[:-1])


def test_acumulado_12_meses_juros_compostos() -> None:
    # 1,01^12 - 1 = 0,126825030131969720661201 -> 12,6825 %
    resultado = acumulado_12_meses(mensal(["1"] * 13))
    assert [o.valor for o in resultado[:11]] == [None] * 11
    assert resultado[11].valor == Decimal("12.6825")
    assert resultado[12].valor == Decimal("12.6825")


def test_acumulado_12_meses_com_lacuna_sai_none() -> None:
    obs = mensal(["1"] * 5 + [None] + ["1"] * 7)
    assert acumulado_12_meses(obs)[-1].valor is None


def test_acumulado_12_meses_com_mes_faltando_sai_none() -> None:
    obs = mensal(["1"] * 13)
    del obs[3]
    assert acumulado_12_meses(obs)[-1].valor is None


def test_acumulado_12_meses_exige_mensal() -> None:
    obs = [Observacao(data=date(2024, 1, d), valor=Decimal(1)) for d in (2, 3)]
    with pytest.raises(ErroTransformacao, match="mensal"):
        acumulado_12_meses(obs)


def test_acumulado_no_periodo() -> None:
    # 1,10 x 0,90 = 0,99 -> -1 %
    assert valores(acumulado_no_periodo(mensal(["10", "-10", None, "5"]))) == [
        Decimal("10.0000"),
        Decimal("-1.0000"),
        None,
        None,
    ]


def test_numero_indice() -> None:
    assert valores(numero_indice(mensal(["7", "10", "-50", None, "1"]))) == [
        Decimal("100.0000"),
        Decimal("110.0000"),
        Decimal("55.0000"),
        None,
        None,
    ]


def test_rebasear() -> None:
    assert valores(rebasear(mensal(["200", "250", None]))) == [
        Decimal("100.0000"),
        Decimal("125.0000"),
        None,
    ]
    with pytest.raises(ErroTransformacao):
        rebasear(mensal(["0", "1"]))


def test_deflacionar_a_precos_do_ultimo_mes() -> None:
    nominais = mensal(["100", "100", "100"])
    inflacao = mensal(["0", "10", "10"])
    # Índice: 100, 110, 121. Real_t = 100 x 121 / I_t.
    assert valores(deflacionar(nominais, inflacao)) == [
        Decimal("121.0000"),
        Decimal("110.0000"),
        Decimal("100.0000"),
    ]


def test_deflacionar_com_data_base() -> None:
    nominais = mensal(["100", "100", "100"])
    inflacao = mensal(["0", "10", "10"])
    assert valores(deflacionar(nominais, inflacao, date(2023, 1, 1)))[-1] == Decimal("82.6446")


def test_deflacionar_sem_cobertura_do_mes_base() -> None:
    with pytest.raises(ErroTransformacao, match="mês-base"):
        deflacionar(mensal(["100", "100"]), mensal(["1"]))


def test_arredondamento_meio_para_cima() -> None:
    # 100 -> 100,00005: variação = 0,00005 % -> 0,0001 (meio para cima)
    obs = [
        Observacao(data=date(2023, 1, 1), valor=Decimal("100")),
        Observacao(data=date(2023, 2, 1), valor=Decimal("100.00005")),
    ]
    assert variacao_percentual(obs)[1].valor == Decimal("0.0001")


def test_registro_consistente() -> None:
    for nome, t in REGISTRO.items():
        assert t.nome == nome
        assert t.tipos_aceitos <= set(TipoValor)
    assert obter_transformacao("acumulado_12_meses").meses_anteriores == 11
    with pytest.raises(ErroTransformacao, match="Opções"):
        obter_transformacao("media_movel")
