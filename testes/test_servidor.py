"""Testes do servidor MCP de ponta a ponta (sem rede)."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

import anyio
import pytest
from mcp.server.mcpserver.exceptions import ToolError

from mcp_sgs.nucleo.lacunas import RegistroLacunas
from mcp_sgs.servidor import criar_servidor
from testes.falsos import FonteFalsa, mensal


def chamar(servidor: Any, nome: str, argumentos: dict[str, Any]) -> Any:
    async def _rodar() -> Any:
        return await servidor.call_tool(nome, argumentos)

    return anyio.run(_rodar)


@pytest.fixture
def servidor(tmp_path: Path) -> Any:
    fonte = FonteFalsa({433: mensal(date(2024, 1, 1), ["0.42", "0.83", "0.16"])})
    return criar_servidor(fonte=fonte, lacunas=RegistroLacunas(pasta=tmp_path, ativo=False))


def test_lista_as_ferramentas_da_fase_1(servidor: Any) -> None:
    async def _listar() -> list[Any]:
        return list(await servidor.list_tools())

    nomes = {t.name for t in anyio.run(_listar)}
    assert nomes == {
        "buscar_serie",
        "descrever_serie",
        "obter_serie",
        "listar_transformacoes",
        "comparar_series",
        "resumir_serie",
        "corrigir_valor",
        "simular_renda_fixa",
        "taxa_equivalente",
        "painel_mercado",
        "historico_copom",
        "proximos_eventos",
        "reportar_lacuna",
    }


def test_taxa_equivalente_pelo_mcp(servidor: Any) -> None:
    r = chamar(
        servidor,
        "taxa_equivalente",
        {
            "taxa": 90,
            "forma": "percentual_cdi",
            "prazo_dias": 200,
            "sentido": "isento_para_tributado",
        },
    )
    assert r.structured_content["taxa_equivalente"] == "112.5000"
    assert any("recomendação" in a for a in r.structured_content["avisos"])


def test_corrigir_valor_aceita_numero_e_devolve_centavos(servidor: Any) -> None:
    r = chamar(
        servidor,
        "corrigir_valor",
        {
            "valor": 1234.56,
            "indice": "ipca",
            "data_inicial": "2024-01-01",
            "data_final": "2024-03-01",
        },
    )
    dados = r.structured_content
    assert dados["valor_inicial"] == "1234.56"
    # 1234,56 x 1,0042 x 1,0083 x 1,0016 = 1252,0398... -> R$ 1.252,04.
    assert dados["valor_corrigido"] == "1252.04"
    assert dados["periodos_usados"] == 3


def test_resumir_comparar_e_listar_pelo_mcp(servidor: Any) -> None:
    resumo = chamar(
        servidor,
        "resumir_serie",
        {"codigo": 433, "data_inicial": "2024-01-01", "data_final": "2024-03-01"},
    )
    assert resumo.structured_content["ultimo"]["valor"] == "0.16"
    lista = chamar(servidor, "listar_transformacoes", {"codigo": None})
    assert len(lista.structured_content["transformacoes"]) >= 15
    with pytest.raises(ToolError, match="at most 5"):
        chamar(servidor, "comparar_series", {"codigos": [433, 433, 433, 433, 433, 433]})


def test_obter_serie_estruturado_com_valor_exato(servidor: Any) -> None:
    r = chamar(
        servidor,
        "obter_serie",
        {"codigo": 433, "data_inicial": "2024-01-01", "data_final": "2024-03-01"},
    )
    assert not r.is_error
    dados = r.structured_content
    assert [o["valor"] for o in dados["observacoes"]] == ["0.42", "0.83", "0.16"]
    assert dados["proveniencia"][0]["licenca"] == "ODbL-1.0"


def test_obter_serie_erro_vira_mensagem(servidor: Any) -> None:
    with pytest.raises(ToolError, match="não se aplica"):
        chamar(
            servidor,
            "obter_serie",
            {"codigo": 433, "data_inicial": "2024-01-01", "transformacao": "rebasear"},
        )


def test_buscar_e_descrever(servidor: Any) -> None:
    r = chamar(servidor, "buscar_serie", {"termo": "inflação"})
    assert r.structured_content["series"][0]["codigo"] == 433
    with pytest.raises(ToolError, match="não está no catálogo"):
        chamar(servidor, "descrever_serie", {"codigo": 99999})


def test_reportar_lacuna_desligado(servidor: Any) -> None:
    r = chamar(servidor, "reportar_lacuna", {"tipo": "serie_ausente", "codigo_serie": 1})
    assert r.structured_content["registrado"] is False


def test_focus_so_aparece_quando_ligado(tmp_path: Path) -> None:
    from mcp_sgs.fontes.focus import FonteFocus

    async def _nomes(srv: Any) -> set[str]:
        return {t.name for t in await srv.list_tools()}

    desligado = criar_servidor(fonte=FonteFalsa({}), lacunas=RegistroLacunas(pasta=tmp_path))
    assert "obter_expectativas_focus" not in anyio.run(_nomes, desligado)
    ligado = criar_servidor(
        fonte=FonteFalsa({}), lacunas=RegistroLacunas(pasta=tmp_path), focus=FonteFocus()
    )
    assert "obter_expectativas_focus" in anyio.run(_nomes, ligado)


def test_sidra_so_aparece_quando_ligado(tmp_path: Path) -> None:
    from mcp_sgs.fontes.sidra import FonteSidra

    async def _nomes(srv: Any) -> set[str]:
        return {t.name for t in await srv.list_tools()}

    ligado = criar_servidor(
        fonte=FonteFalsa({}), lacunas=RegistroLacunas(pasta=tmp_path), sidra=FonteSidra()
    )
    assert "obter_tabela_sidra" in anyio.run(_nomes, ligado)


def test_proximos_eventos_pelo_mcp(servidor: Any) -> None:
    r = chamar(servidor, "proximos_eventos", {"tipo": "copom", "limite": 1})
    assert len(r.structured_content["eventos"]) <= 1
    assert r.structured_content["agenda_vai_ate"] >= "2027-12-08"
