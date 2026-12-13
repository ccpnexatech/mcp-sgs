"""Testes das transformações novas (média móvel, anualizar, agregações e juro real).

Valores sintéticos conferíveis à mão; a fórmula de cada caso está no comentário.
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
    acumulado_mensal,
    anualizar,
    fim_de_mes,
    juro_real,
    juro_real_12_meses,
    media_mensal,
    media_movel_3_meses,
    media_movel_12_meses,
)
from testes.falsos import mensal


def diaria(pares: Sequence[tuple[str, str | None]]) -> list[Observacao]:
    return [
        Observacao(data=date.fromisoformat(d), valor=None if v is None else Decimal(v))
        for d, v in pares
    ]


def valores(obs: Sequence[Observacao]) -> list[Decimal | None]:
    return [o.valor for o in obs]


def test_media_movel_3_meses() -> None:
    r = media_movel_3_meses(mensal(date(2024, 1, 1), ["1", "2", "3", "4"]))
    assert valores(r) == [None, None, Decimal("2.0000"), Decimal("3.0000")]


def test_media_movel_exige_janela_completa() -> None:
    r = media_movel_3_meses(mensal(date(2024, 1, 1), ["1", None, "3", "4", "5"]))
    # Março e abril têm fevereiro (None) na janela; maio = (3 + 4 + 5) / 3.
    assert valores(r) == [None, None, None, None, Decimal("4.0000")]


def test_media_movel_12_meses() -> None:
    r = media_movel_12_meses(mensal(date(2024, 1, 1), [str(i) for i in range(1, 14)]))
    # Dezembro: (1 + ... + 12) / 12 = 6,5; janeiro seguinte: (2 + ... + 13) / 12 = 7,5.
    assert valores(r)[-2:] == [Decimal("6.5000"), Decimal("7.5000")]
    assert valores(r)[:11] == [None] * 11


def test_anualizar_mensal_e_diaria() -> None:
    # (1,01^12 - 1) x 100 = 12,6825...
    assert valores(anualizar(mensal(date(2024, 1, 1), ["1"]), "mensal")) == [Decimal("12.6825")]
    # Selic diária de 0,055131% a.d. corresponde a 14,90% a.a. na base 252 (série 1178).
    r = anualizar(diaria([("2025-07-01", "0.055131"), ("2025-07-02", None)]), "diaria")
    assert valores(r) == [Decimal("14.9000"), None]
    with pytest.raises(ErroTransformacao):
        anualizar(mensal(date(2024, 1, 1), ["1"]), "anual")


DIAS = [
    ("2024-01-30", "5.00"),
    ("2024-01-31", "5.10"),
    ("2024-02-01", "5.20"),
    ("2024-02-02", None),
    ("2024-02-05", "5.40"),
]


def test_media_mensal_e_fim_de_mes() -> None:
    assert [o.data for o in media_mensal(diaria(DIAS))] == [date(2024, 1, 1), date(2024, 2, 1)]
    # Janeiro: (5,00 + 5,10) / 2; fevereiro ignora o dia sem valor: (5,20 + 5,40) / 2.
    assert valores(media_mensal(diaria(DIAS))) == [Decimal("5.0500"), Decimal("5.3000")]
    assert valores(fim_de_mes(diaria(DIAS))) == [Decimal("5.10"), Decimal("5.40")]


def test_acumulado_mensal_compoe_e_nao_inventa() -> None:
    dias = diaria(
        [
            ("2024-03-01", "0.1"),
            ("2024-03-04", "0.2"),
            ("2024-03-05", "0.3"),
            ("2024-04-01", "0.1"),
            ("2024-04-02", None),
        ]
    )
    # Março: (1,001 x 1,002 x 1,003 - 1) x 100 = 0,6011006 -> 0,6011. Abril tem dia sem valor.
    assert valores(acumulado_mensal(dias)) == [Decimal("0.6011"), None]


def test_agregacao_recusa_fora_de_ordem() -> None:
    with pytest.raises(ErroTransformacao):
        media_mensal(diaria([("2024-02-01", "1"), ("2024-01-31", "1")]))


def test_juro_real_usa_fisher_e_nao_subtracao() -> None:
    selic = mensal(date(2024, 1, 1), ["1", "1", None])
    ipca = mensal(date(2024, 1, 1), ["0.5", "-0.5"])
    # (1,01 / 1,005 - 1) x 100 = 0,4975 (a subtração daria 0,5); (1,01 / 0,995 - 1) = 1,5075.
    assert valores(juro_real(selic, ipca)) == [Decimal("0.4975"), Decimal("1.5075"), None]


def test_juro_real_12_meses() -> None:
    selic = mensal(date(2024, 1, 1), ["1"] * 13)
    ipca = mensal(date(2024, 1, 1), ["0.5"] * 12)
    r = juro_real_12_meses(selic, ipca)
    # [(1,01 / 1,005)^12 - 1] x 100 = 6,13625... ; o 13º mês não tem IPCA de 12 meses.
    assert valores(r)[11] == Decimal("6.1363")
    assert valores(r)[:11] == [None] * 11 and valores(r)[12] is None


def test_registro_documenta_todas_as_transformacoes() -> None:
    for t in REGISTRO.values():
        assert t.formula, t.nome
        assert t.quando_usar, t.nome
