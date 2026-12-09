"""Transformações contra valores oficiais guardados em testes/referencias/."""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

from mcp_sgs.fontes.sgs import interpretar
from mcp_sgs.nucleo.fonte import Observacao
from mcp_sgs.nucleo.transformacoes import acumulado_12_meses, acumulado_no_periodo

PASTA = Path(__file__).parent / "referencias"


def carregar(nome: str) -> list[Observacao]:
    doc = json.loads((PASTA / nome).read_text(encoding="utf-8"))
    assert doc["url"].startswith("https://api.bcb.gov.br/")
    assert doc["consultado_em"]
    return interpretar(json.dumps(doc["dados"]).encode())


def test_referencias_tem_metadados_obrigatorios() -> None:
    arquivos = sorted(PASTA.glob("sgs-*.json"))
    assert arquivos
    for arquivo in arquivos:
        doc = json.loads(arquivo.read_text(encoding="utf-8"))
        assert set(doc) >= {"codigo", "nome", "url", "consultado_em", "dados"}
        assert f"bcdata.sgs.{doc['codigo']}/" in doc["url"]


def test_acumulado_12_meses_bate_com_serie_oficial_13522() -> None:
    """IPCA acumulado em 12 meses calculado da série 433 x série oficial 13522.

    A série oficial é calculada pelo IBGE a partir dos números-índice, com duas
    casas. Calculando a partir das variações mensais já arredondadas, o resultado
    arredondado para duas casas deve coincidir; a diferença bruta fica em até 0,01 p.p.
    """
    mensal = carregar("sgs-433-2023-2024.json")
    oficial = {o.data: o.valor for o in carregar("sgs-13522-2023-2024.json")}
    calculado = [o for o in acumulado_12_meses(mensal) if o.valor is not None]
    assert len(calculado) == 13  # dez/2023 a dez/2024
    for obs in calculado:
        esperado = oficial[obs.data]
        assert esperado is not None and obs.valor is not None
        assert abs(obs.valor - esperado) <= Decimal("0.01"), obs.data
        assert obs.valor.quantize(Decimal("0.01")) == esperado, obs.data


def test_acumulado_no_ano_bate_com_dezembro_da_13522() -> None:
    mensal = [o for o in carregar("sgs-433-2023-2024.json") if o.data.year == 2024]
    oficial = {o.data: o.valor for o in carregar("sgs-13522-2023-2024.json")}
    acumulado = acumulado_no_periodo(mensal)[-1]
    assert acumulado.valor is not None
    assert acumulado.valor.quantize(Decimal("0.01")) == oficial[acumulado.data]
