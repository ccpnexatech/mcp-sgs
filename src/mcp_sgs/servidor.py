"""Montagem do servidor MCP e registro das ferramentas da fase 1.

A camada MCP só traduz entrada e saída; toda regra está no núcleo. As descrições
das ferramentas são revisadas pelo mantenedor (regra de segurança da carta).
"""

from __future__ import annotations

import os
from datetime import date
from typing import Annotated

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp_types import ToolAnnotations
from pydantic import BaseModel, Field

from mcp_sgs import __version__
from mcp_sgs.fontes.focus import FonteFocus, IndicadorFocus, RespostaFocus
from mcp_sgs.fontes.sgs import FonteSGS
from mcp_sgs.fontes.sidra import FonteSidra, RespostaSidra
from mcp_sgs.nucleo.cache import CacheEmDisco, FonteComCache
from mcp_sgs.nucleo.catalogo import catalogo_padrao
from mcp_sgs.nucleo.fonte import ErroFonte, Fonte, PeriodoInvalido
from mcp_sgs.nucleo.lacunas import RegistroLacunas, TipoLacuna
from mcp_sgs.nucleo.servico import MetadadosSerie, RespostaSerie, ServicoSeries
from mcp_sgs.nucleo.transformacoes import REGISTRO, ErroTransformacao
from mcp_sgs.prompts import registrar_prompts

INSTRUCOES = """\
Servidor de séries oficiais do Banco Central do Brasil (SGS).
Regras para o assistente:
1. Nunca responda valores de séries econômicas de memória. Busque com obter_serie.
2. Não faça contas com os valores: peça a transformação pronta em obter_serie
   (acumulado em 12 meses, variação, número-índice, deflação).
3. Cite a fonte usando o campo como_citar e a data da consulta.
4. Repasse os avisos da resposta: nível da revisão metodológica, quebras de série no
   período, série revisável pela fonte e série oficial equivalente.
5. Se faltar série ou transformação, use reportar_lacuna (só grava se o usuário ativou).
6. Há prompts prontos por público (checar_afirmacao, corrigir_valor_por_indice,
   panorama_conjuntura, preparar_dados_pesquisa, explicar_indicador, acompanhar_credito).
"""

_DESCRICAO_TRANSFORMACOES = "; ".join(f"{t.nome}: {t.descricao}" for t in REGISTRO.values())


class ResultadoBusca(BaseModel):
    termo: str
    series: list[MetadadosSerie]
    observacao: str


class ResultadoLacuna(BaseModel):
    registrado: bool
    mensagem: str


def criar_servidor(
    fonte: Fonte | None = None,
    lacunas: RegistroLacunas | None = None,
    focus: FonteFocus | None = None,
    sidra: FonteSidra | None = None,
) -> MCPServer:
    """Monta o servidor. Focus (fase 3) e SIDRA (fase 4) só entram com
    ``MCP_SGS_FOCUS=1`` / ``MCP_SGS_SIDRA=1`` ou passando a fonte."""
    servico = ServicoSeries(
        fonte=fonte or FonteComCache(FonteSGS(), CacheEmDisco()),
        catalogo=catalogo_padrao(),
    )
    registro = lacunas or RegistroLacunas()
    servidor = MCPServer(
        name="mcp-sgs",
        title="Séries do SGS (Banco Central do Brasil)",
        instructions=INSTRUCOES,
        version=__version__,
    )
    registrar_prompts(servidor)
    so_leitura = ToolAnnotations(read_only_hint=True, open_world_hint=True, idempotent_hint=True)

    @servidor.tool(
        title="Buscar série no catálogo",
        annotations=ToolAnnotations(read_only_hint=True, open_world_hint=False),
    )
    def buscar_serie(
        termo: Annotated[
            str,
            Field(
                min_length=1,
                max_length=100,
                description="Termo em português, ex.: 'inflação', 'selic', 'desemprego'.",
            ),
        ],
        limite: Annotated[
            int, Field(ge=1, le=10, description="Máximo de séries devolvidas (1 a 10).")
        ] = 10,
    ) -> ResultadoBusca:
        """Procura até 10 séries no catálogo curado a partir de um termo em português."""
        series = servico.buscar(termo, limite)
        return ResultadoBusca(
            termo=termo,
            series=series,
            observacao=(
                "Nenhuma série do catálogo corresponde ao termo. Se souber o código do SGS, "
                "use obter_serie direto; considere reportar_lacuna."
                if not series
                else "Use o código em obter_serie para buscar os valores oficiais."
            ),
        )

    @servidor.tool(
        title="Descrever série",
        annotations=ToolAnnotations(read_only_hint=True, open_world_hint=False),
    )
    def descrever_serie(
        codigo: Annotated[int, Field(gt=0, description="Código da série no SGS.")],
    ) -> MetadadosSerie:
        """Devolve os metadados curados de uma série do catálogo: nome, unidade,
        periodicidade, notas, transformações permitidas, ficha metodológica (documentação
        oficial, quebras de série, se a fonte revisa valores, divulgação, usos legais) e
        nível da revisão (pendente, verificada_automaticamente ou revisada por humano,
        com o que falta conferir).

        Use antes de obter_serie quando precisar saber a unidade ou quais transformações
        a série aceita. Não consulta a API do Banco Central nem devolve valores; para
        valores use obter_serie. Se o código não estiver no catálogo, retorna erro (use
        buscar_serie para achar o código)."""
        meta = servico.descrever(codigo)
        if meta is None:
            raise ToolError(
                f"A série {codigo} não está no catálogo curado. obter_serie ainda consegue "
                "buscar os valores, sem metadados revisados."
            )
        return meta

    @servidor.tool(title="Obter valores oficiais da série", annotations=so_leitura)
    def obter_serie(
        codigo: Annotated[int, Field(gt=0, description="Código da série no SGS.")],
        data_inicial: Annotated[
            date | None,
            Field(description="Início (AAAA-MM-DD). Padrão: 12 meses atrás (30 dias se diária)."),
        ] = None,
        data_final: Annotated[date | None, Field(description="Fim (AAAA-MM-DD). Padrão: hoje.")] = (
            None
        ),
        transformacao: Annotated[
            str | None,
            Field(description=f"Opcional. {_DESCRICAO_TRANSFORMACOES}."),
        ] = None,
        data_base: Annotated[
            date | None,
            Field(description="Só para deflacionar: mês-base dos preços. Padrão: último mês."),
        ] = None,
        serie_deflatora: Annotated[
            int, Field(gt=0, description="Só para deflacionar: taxa mensal de inflação.")
        ] = 433,
    ) -> RespostaSerie:
        """Busca valores oficiais de uma série no SGS do Banco Central, com
        transformação opcional feita em código testado e proveniência (URL, data da
        consulta e texto de citação).

        Use sempre que precisar de um número: nunca responda valores de memória nem
        faça contas com eles, peça a transformação pronta. Valores vêm como texto
        decimal exato. Só leitura: consulta api.bcb.gov.br, divide períodos longos em
        janelas de 10 anos e guarda o resultado em cache local por 12 horas. Séries
        fora do catálogo são aceitas, sem transformação e com aviso. Repasse ao usuário
        os avisos da resposta (nível da revisão, quebras de série, série oficial equivalente)."""
        try:
            return servico.obter(
                codigo, data_inicial, data_final, transformacao, data_base, serie_deflatora
            )
        except (ErroFonte, PeriodoInvalido, ErroTransformacao) as erro:
            raise ToolError(str(erro)) from erro

    @servidor.tool(
        title="Reportar lacuna",
        annotations=ToolAnnotations(
            read_only_hint=False, open_world_hint=False, destructive_hint=False
        ),
    )
    def reportar_lacuna(
        tipo: Annotated[TipoLacuna, Field(description="Categoria do problema.")],
        codigo_serie: Annotated[
            int | None, Field(gt=0, description="Código SGS envolvido, se houver.")
        ] = None,
        transformacao: Annotated[
            str | None, Field(max_length=40, description="Nome curto, ex.: media_movel.")
        ] = None,
        detalhe: Annotated[
            str,
            Field(max_length=280, description="Até 280 caracteres, sem dados pessoais."),
        ] = "",
    ) -> ResultadoLacuna:
        """Registra localmente o que faltou ou deu errado. Só grava se o usuário ativou
        (MCP_SGS_LACUNAS=1). Nada é enviado para fora da máquina."""
        try:
            lacuna = registro.registrar(tipo, codigo_serie, transformacao, detalhe)
        except ValueError as erro:
            raise ToolError(str(erro)) from erro
        if lacuna is None:
            return ResultadoLacuna(
                registrado=False,
                mensagem=(
                    "Registro de lacunas desativado; nada foi gravado. Para ativar, o usuário "
                    "define MCP_SGS_LACUNAS=1 na configuração do servidor."
                ),
            )
        return ResultadoLacuna(
            registrado=True, mensagem=f"Relato gravado localmente em {registro.arquivo}."
        )

    if focus is None and os.environ.get("MCP_SGS_FOCUS") == "1":
        focus = FonteFocus()
    if focus is not None:
        fonte_focus = focus

        @servidor.tool(title="Expectativas de mercado (Focus)", annotations=so_leitura)
        def obter_expectativas_focus(
            indicador: Annotated[IndicadorFocus, Field(description="Indicador do Focus.")],
            ano_referencia: Annotated[
                int, Field(ge=1990, le=2100, description="Ano a que a expectativa se refere.")
            ],
            data_inicial: Annotated[
                date | None, Field(description="Primeira data de coleta. Padrão: 1º de janeiro.")
            ] = None,
            data_final: Annotated[
                date | None, Field(description="Última data de coleta. Padrão: hoje.")
            ] = None,
        ) -> RespostaFocus:
            """Expectativas anuais do boletim Focus (mediana, média, mínimo, máximo e
            respondentes por data de coleta). É previsão de mercado, não dado oficial."""
            try:
                return fonte_focus.anuais(indicador, ano_referencia, data_inicial, data_final)
            except (ErroFonte, PeriodoInvalido) as erro:
                raise ToolError(str(erro)) from erro

    if sidra is None and os.environ.get("MCP_SGS_SIDRA") == "1":
        sidra = FonteSidra()
    if sidra is not None:
        fonte_sidra = sidra

        @servidor.tool(title="Tabela do SIDRA (IBGE)", annotations=so_leitura)
        def obter_tabela_sidra(
            tabela: Annotated[int, Field(gt=0, description="Número da tabela, ex.: 1737.")],
            variavel: Annotated[int, Field(gt=0, description="Código da variável, ex.: 63.")],
            periodo_inicial: Annotated[
                str, Field(pattern=r"^\d{4}(\d{2})?$", description="AAAA ou AAAAMM.")
            ],
            periodo_final: Annotated[
                str, Field(pattern=r"^\d{4}(\d{2})?$", description="AAAA ou AAAAMM.")
            ],
        ) -> RespostaSidra:
            """Valores de uma variável de uma tabela do SIDRA, nível Brasil, com
            proveniência. Fora do catálogo curado: confira a unidade na resposta."""
            try:
                return fonte_sidra.obter(tabela, variavel, periodo_inicial, periodo_final)
            except (ErroFonte, PeriodoInvalido) as erro:
                raise ToolError(str(erro)) from erro

    return servidor
