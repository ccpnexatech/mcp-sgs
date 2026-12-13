"""Juro real ex-ante (ADR 0015), sem rede."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import anyio
import pytest
from mcp.server.mcpserver.exceptions import ToolError

from mcp_sgs.fontes.focus import FonteFocus
from mcp_sgs.fontes.sgs import LimitadorPorMinuto, RespostaHttp
from mcp_sgs.nucleo.catalogo import catalogo_padrao
from mcp_sgs.nucleo.fonte import ErroFonte, Observacao
from mcp_sgs.nucleo.juro_real_ex_ante import calcular_juro_real_ex_ante, taxa_real
from mcp_sgs.nucleo.lacunas import RegistroLacunas
from mcp_sgs.nucleo.servico import ServicoSeries
from mcp_sgs.servidor import criar_servidor
from testes.falsos import FonteFalsa

HOJE = date(2026, 12, 9)


def diaria(inicio: date, fim: date, valor: str) -> list[Observacao]:
    dias = (fim - inicio).days + 1
    return [Observacao(data=inicio + timedelta(d), valor=Decimal(valor)) for d in range(dias)]


class ClienteFixo:
    def __init__(self, corpo: bytes) -> None:
        self.corpo = corpo

    def get(self, url: str, timeout: float) -> RespostaHttp:
        return RespostaHttp(200, self.corpo)


def focus_com(mediana: float | None, data: str = "2026-12-04") -> FonteFocus:
    corpo = json.dumps(
        {
            "value": [
                {
                    "Indicador": "IPCA",
                    "Data": data,
                    "Suavizada": "S",
                    "Mediana": mediana,
                    "numeroRespondentes": 80,
                }
            ]
        }
    ).encode()
    return FonteFocus(
        ClienteFixo(corpo),
        LimitadorPorMinuto(1000),
        agora=lambda: datetime(2026, 12, 9, tzinfo=UTC),
        dormir=lambda _s: None,
    )


def servico(valor_selic: str | None = "15.00") -> ServicoSeries:
    dados = {} if valor_selic is None else {432: diaria(date(2026, 11, 1), HOJE, valor_selic)}
    return ServicoSeries(fonte=FonteFalsa(dados), catalogo=catalogo_padrao(), hoje=lambda: HOJE)


def test_fisher_nao_subtracao() -> None:
    # (1,15 / 1,041) - 1 = 10,4707...% ; a subtração daria 10,90%.
    assert taxa_real(Decimal("15"), Decimal("4.1")) == Decimal("10.47")
    assert taxa_real(Decimal("10"), Decimal("10")) == Decimal("0.00")


def test_calculo_com_fontes_citadas() -> None:
    r = calcular_juro_real_ex_ante(servico(), focus_com(4.1))
    assert r.juro_real_ex_ante == Decimal("10.47")
    assert r.meta_selic == Decimal("15.00") and r.data_meta_selic == HOJE
    assert r.ipca_esperado_12_meses == Decimal("4.1")
    assert r.data_coleta_focus == date(2026, 12, 4)
    assert "olinda.bcb.gov.br" in r.proveniencia_focus.url
    assert any("expectativa de mercado" in a for a in r.avisos)
    assert any("swap DI" in a for a in r.avisos)
    assert "SGS 432" in r.como_citar and "Focus" in r.como_citar


def test_coleta_antiga_gera_aviso() -> None:
    r = calcular_juro_real_ex_ante(servico(), focus_com(4.1, "2026-11-27"))
    assert any("mais de 7 dias" in a for a in r.avisos)


def test_sem_dados_falha_claro() -> None:
    with pytest.raises(ErroFonte, match="432"):
        calcular_juro_real_ex_ante(servico(None), focus_com(4.1))
    with pytest.raises(ErroFonte, match="IPCA 12 meses"):
        calcular_juro_real_ex_ante(servico(), focus_com(None))


def test_ferramentas_novas_so_com_focus(tmp_path: Path) -> None:
    async def _nomes(srv: Any) -> set[str]:
        return {t.name for t in await srv.list_tools()}

    novas = {
        "obter_focus_inflacao_12_meses",
        "obter_focus_selic_copom",
        "calcular_juro_real_ex_ante",
    }
    desligado = criar_servidor(fonte=FonteFalsa({}), lacunas=RegistroLacunas(pasta=tmp_path))
    assert not novas & anyio.run(_nomes, desligado)
    ligado = criar_servidor(
        fonte=FonteFalsa({432: diaria(date(2026, 11, 1), datetime.now(UTC).date(), "15")}),
        lacunas=RegistroLacunas(pasta=tmp_path),
        focus=focus_com(4.1),
    )
    assert novas <= anyio.run(_nomes, ligado)

    async def _chamar(nome: str, args: dict[str, Any]) -> Any:
        return await ligado.call_tool(nome, args)

    with pytest.raises(ToolError):
        anyio.run(
            _chamar, "obter_focus_selic_copom", {"reuniao": "R9/2027", "data_final": "2026-12-09"}
        )
