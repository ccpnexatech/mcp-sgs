"""Testes dos prompts prontos por público (sem rede)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import anyio
import pytest

from mcp_sgs.nucleo.lacunas import RegistroLacunas
from mcp_sgs.servidor import criar_servidor
from testes.falsos import FonteFalsa

ESPERADOS = {
    "checar_afirmacao",
    "corrigir_valor_por_indice",
    "panorama_conjuntura",
    "preparar_dados_pesquisa",
    "explicar_indicador",
    "acompanhar_credito",
    "boletim_do_dia",
    "simular_investimento",
    "explicar_para_investidor",
}


@pytest.fixture
def servidor(tmp_path: Path) -> Any:
    return criar_servidor(
        fonte=FonteFalsa({}), lacunas=RegistroLacunas(pasta=tmp_path, ativo=False)
    )


def _listar(servidor: Any) -> list[Any]:
    async def _rodar() -> list[Any]:
        return list(await servidor.list_prompts())

    return anyio.run(_rodar)


def _obter(servidor: Any, nome: str, argumentos: dict[str, str]) -> str:
    async def _rodar() -> Any:
        return await servidor.get_prompt(nome, argumentos)

    resultado = anyio.run(_rodar)
    return "\n".join(m.content.text for m in resultado.messages)


def test_lista_os_prompts_por_publico(servidor: Any) -> None:
    prompts = _listar(servidor)
    assert {p.name for p in prompts} == ESPERADOS
    for p in prompts:
        assert p.title and p.description


def test_todo_prompt_traz_as_regras_de_exatidao(servidor: Any) -> None:
    argumentos = {
        "checar_afirmacao": {"afirmacao": "a inflação de 2024 passou de 5%"},
        "corrigir_valor_por_indice": {
            "valor": "1500,00",
            "data_inicial": "2023-01",
            "data_final": "2024-12",
        },
        "panorama_conjuntura": {"tema": "inflação"},
        "preparar_dados_pesquisa": {"series": "IPCA, Selic", "periodo": "2010-01 a 2024-12"},
        "explicar_indicador": {"indicador": "IPCA"},
        "acompanhar_credito": {},
        "boletim_do_dia": {},
        "simular_investimento": {
            "valor": "10000",
            "data_inicial": "2023-01-02",
            "data_final": "2024-12-30",
            "produtos": "CDB 100% do CDI, poupança",
        },
        "explicar_para_investidor": {"conceito": "juro real"},
    }
    for nome, args in argumentos.items():
        texto = _obter(servidor, nome, args)
        assert "Nenhum número de memória" in texto, nome
        assert "como_citar" in texto, nome


def test_argumentos_entram_no_roteiro(servidor: Any) -> None:
    texto = _obter(
        servidor,
        "corrigir_valor_por_indice",
        {"valor": "1500,00", "data_inicial": "2023-01", "data_final": "2024-12", "indice": "IGP-M"},
    )
    assert "R$ 1500,00" in texto and "IGP-M" in texto
    assert "acumulado_no_periodo" in texto


def test_checagem_proibe_somar_taxas(servidor: Any) -> None:
    texto = _obter(servidor, "checar_afirmacao", {"afirmacao": "x"})
    assert "nunca some taxas mensais" in texto


def test_prompts_de_investimento_avisam_que_nao_e_recomendacao(servidor: Any) -> None:
    for nome, args in {
        "boletim_do_dia": {},
        "simular_investimento": {
            "valor": "1",
            "data_inicial": "2024-01-02",
            "data_final": "2024-12-30",
            "produtos": "CDB",
        },
        "explicar_para_investidor": {"conceito": "CDI"},
    }.items():
        assert "não é recomendação de investimento" in _obter(servidor, nome, args), nome


def test_boletim_nao_informa_datas_de_memoria(servidor: Any) -> None:
    assert "não informe datas de memória" in _obter(servidor, "boletim_do_dia", {}).lower()
