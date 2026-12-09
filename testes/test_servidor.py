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


def test_lista_as_quatro_ferramentas(servidor: Any) -> None:
    async def _listar() -> list[Any]:
        return list(await servidor.list_tools())

    nomes = {t.name for t in anyio.run(_listar)}
    assert nomes == {"buscar_serie", "descrever_serie", "obter_serie", "reportar_lacuna"}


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
