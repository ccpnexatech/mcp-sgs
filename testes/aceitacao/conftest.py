"""Cenários de aceitação (Gherkin em português) executados com pytest-bdd.

Os passos falam com o servidor MCP como um cliente de verdade (``mcp.Client`` em
processo), então ``isError`` e ``structuredContent`` são os que um assistente veria.
Nada acessa a rede: os dados vêm de ``testes/referencias`` (respostas da API do SGS
copiadas sem alteração) ou de séries sintéticas descritas em ``dados.py``.

Etiquetas dos cenários:

- ``@critico``: comportamento que não pode quebrar.
- ``@sgs-fora``: depende de valores do SGS; aqui roda com dados gravados.
- ``@pendente``: ainda não implementado; vira ``xfail`` (não quebra a CI).
- ``@defeito``: cenário que reproduz um defeito observado.

``DIVERGENCIAS`` lista cenários que hoje não batem com o comportamento do servidor e
esperam decisão do mantenedor (defeito ou especificação errada). Também viram
``xfail`` com o motivo, em vez de o teste ser ajustado em silêncio.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

import anyio
import pytest
from mcp import Client
from mcp_types import CallToolResult

from mcp_sgs.nucleo.fonte import ErroFonte, Observacao, ResultadoSerie
from mcp_sgs.nucleo.lacunas import RegistroLacunas
from mcp_sgs.servidor import criar_servidor
from testes.falsos import FonteFalsa

HOJE = date(2026, 12, 14)

ETIQUETAS = {
    "critico": "cenário crítico",
    "sgs-fora": "depende de valores do SGS (roda com dados gravados, sem rede)",
    "pendente": "comportamento ainda não implementado",
    "defeito": "reproduz um defeito observado",
}

DIVERGENCIAS: dict[str, str] = {
    "Inflação acumulada em 12 meses pelo IPCA": (
        "resumir_serie com acumulado_12_meses devolve ultimos_12_meses, "
        "acumulado_no_periodo e variacao_no_periodo nulos: a série já está transformada "
        "e o resumo só calcula esses campos para a série original."
    ),
}


class FonteFora:
    """Fonte que simula o SGS fora do ar."""

    def obter(self, codigo: int, inicio: date, fim: date) -> ResultadoSerie:
        raise ErroFonte(
            f"Não foi possível consultar a série {codigo} em api.bcb.gov.br: "
            "HTTP 503 (serviço indisponível)."
        )


@dataclass
class Mundo:
    """Estado de um cenário: dados da fonte, data de hoje e última resposta."""

    pasta: Path
    hoje: date = HOJE
    dados: dict[int, list[Observacao]] = field(default_factory=dict)
    fora_do_ar: bool = False
    resultado: CallToolResult | None = None

    def chamar(self, nome: str, argumentos: dict[str, Any]) -> CallToolResult:
        hoje = self.hoje
        servidor = criar_servidor(
            fonte=FonteFora() if self.fora_do_ar else FonteFalsa(self.dados),
            lacunas=RegistroLacunas(pasta=self.pasta, ativo=False),
            hoje=lambda: hoje,
        )

        async def _rodar() -> CallToolResult:
            async with Client(servidor) as cliente:
                return await cliente.call_tool(nome, argumentos)

        self.resultado = anyio.run(_rodar)
        return self.resultado

    @property
    def resposta(self) -> dict[str, Any]:
        """Conteúdo estruturado da última chamada, que precisa ter dado certo."""
        assert self.resultado is not None, "nenhuma ferramenta foi chamada"
        assert not self.resultado.is_error, self.texto
        conteudo: dict[str, Any] | None = self.resultado.structured_content
        assert conteudo is not None
        return conteudo

    @property
    def texto(self) -> str:
        assert self.resultado is not None
        return " ".join(str(getattr(c, "text", "")) for c in self.resultado.content)

    def avisos(self) -> str:
        r = self.resposta
        return " ".join([*r.get("avisos", []), str(r.get("observacao", ""))])


@pytest.fixture
def mundo(tmp_path: Path) -> Mundo:
    return Mundo(pasta=tmp_path)


def pytest_bdd_apply_tag(tag: str, function: Callable[..., Any]) -> Callable[..., Any] | None:
    if tag == "pendente":
        marcado: Callable[..., Any] = pytest.mark.xfail(
            reason="@pendente: comportamento ainda não implementado", strict=False
        )(function)
        return marcado
    if tag in ETIQUETAS:
        marca: Callable[..., Any] = getattr(pytest.mark, tag.replace("-", "_"))(function)
        return marca
    return None


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    for item in items:
        documento = getattr(getattr(item, "obj", None), "__doc__", None) or ""
        cenario = documento.split(": ", 1)[-1]
        if cenario in DIVERGENCIAS:
            item.add_marker(
                pytest.mark.xfail(reason=f"Divergência: {DIVERGENCIAS[cenario]}", strict=True)
            )
