"""Montagem do servidor MCP e registro das ferramentas da fase 1.

A camada MCP só traduz entrada e saída; toda regra está no núcleo. As descrições
das ferramentas são revisadas pelo mantenedor (regra de segurança da carta).
"""

from __future__ import annotations

import os
from collections.abc import Callable
from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp_types import ToolAnnotations
from pydantic import BaseModel, Field

from mcp_sgs import __version__
from mcp_sgs.fontes.focus import (
    FonteFocus,
    IndicadorFocus,
    IndicadorInflacao12Meses,
    RespostaFocus,
    RespostaFocusInflacao12Meses,
    RespostaFocusSelic,
)
from mcp_sgs.fontes.sgs import FonteSGS
from mcp_sgs.fontes.sidra import FonteSidra, RespostaSidra
from mcp_sgs.fontes.tesouro import FonteTesouro, RespostaTesouro, TituloTesouro
from mcp_sgs.nucleo.analises import (
    MAX_SERIES_COMPARADAS,
    IndiceCorrecao,
    ListaTransformacoes,
    RespostaComparacao,
    RespostaCorrecao,
    ResumoSerie,
    comparar,
    corrigir,
    resumir,
)
from mcp_sgs.nucleo.analises import listar_transformacoes as _listar_transformacoes
from mcp_sgs.nucleo.cache import CacheEmDisco, FonteComCache
from mcp_sgs.nucleo.catalogo import catalogo_padrao
from mcp_sgs.nucleo.copom import (
    HistoricoCopom,
    PainelMercado,
    ProximosEventos,
    TipoEvento,
)
from mcp_sgs.nucleo.copom import historico_copom as _historico
from mcp_sgs.nucleo.copom import painel_mercado as _painel
from mcp_sgs.nucleo.copom import proximos_eventos as _proximos
from mcp_sgs.nucleo.fonte import ErroFonte, Fonte, PeriodoInvalido
from mcp_sgs.nucleo.investimentos import (
    Indexador,
    SimulacaoRendaFixa,
    TaxaEquivalente,
)
from mcp_sgs.nucleo.investimentos import simular_renda_fixa as _simular
from mcp_sgs.nucleo.investimentos import taxa_equivalente as _equivalente
from mcp_sgs.nucleo.juro_real_ex_ante import RespostaJuroRealExAnte
from mcp_sgs.nucleo.juro_real_ex_ante import calcular_juro_real_ex_ante as _calcular_ex_ante
from mcp_sgs.nucleo.lacunas import RegistroLacunas, TipoLacuna
from mcp_sgs.nucleo.servico import MetadadosSerie, RespostaSerie, ServicoSeries
from mcp_sgs.nucleo.transformacoes import REGISTRO, ErroTransformacao
from mcp_sgs.prompts import registrar_prompts

INSTRUCOES = """\
Servidor de séries oficiais do Banco Central do Brasil (SGS).
Regras para o assistente:
1. Nunca responda valores de séries econômicas de memória. Busque com obter_serie.
2. Não faça contas com os valores: peça a transformação pronta (listar_transformacoes
   mostra todas), compare com comparar_series, resuma com resumir_serie e corrija
   valores com corrigir_valor. Para investimentos, use simular_renda_fixa (líquido de
   IR e IOF, contra poupança e IPCA) e taxa_equivalente (LCI/LCA x CDB); repasse que é
   cálculo educativo, não recomendação. Para o dia a dia use painel_mercado,
   historico_copom e proximos_eventos (agenda curada; não chute datas do Copom).
3. Cite a fonte usando o campo como_citar e a data da consulta.
4. Repasse os avisos da resposta: nível da revisão metodológica, quebras de série no
   período, série revisável pela fonte e série oficial equivalente.
5. Se faltar série ou transformação, use reportar_lacuna (só grava se o usuário ativou).
6. Há prompts prontos por público (checar_afirmacao, corrigir_valor_por_indice,
   panorama_conjuntura, preparar_dados_pesquisa, explicar_indicador, acompanhar_credito,
   boletim_do_dia, simular_investimento, explicar_para_investidor).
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
    tesouro: FonteTesouro | None = None,
    hoje: Callable[[], date] | None = None,
) -> MCPServer:
    """Monta o servidor. Focus (fase 3), SIDRA (fase 4) e Tesouro Direto (ADR 0016) só
    entram com ``MCP_SGS_FOCUS=1`` / ``MCP_SGS_SIDRA=1`` / ``MCP_SGS_TESOURO=1`` ou
    passando a fonte. ``hoje`` fixa a data corrente (testes de aceitação)."""
    fonte_sgs = fonte or FonteComCache(FonteSGS(), CacheEmDisco())
    servico = (
        ServicoSeries(fonte=fonte_sgs, catalogo=catalogo_padrao())
        if hoje is None
        else ServicoSeries(fonte=fonte_sgs, catalogo=catalogo_padrao(), hoje=hoje)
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
                description="Termo em português ou código SGS, ex.: 'inflação', 'selic', "
                "'desemprego', '433'. Acento e caixa são ignorados.",
            ),
        ],
        limite: Annotated[
            int,
            Field(
                ge=1,
                le=10,
                description="Máximo de séries devolvidas (1 a 10), as mais relevantes primeiro.",
            ),
        ] = 10,
    ) -> ResultadoBusca:
        """Procura séries no catálogo curado (não na API do Banco Central) a partir de um
        termo em português e devolve os metadados de cada uma, com o código SGS.

        Use como primeiro passo quando não souber o código: depois passe o código a
        obter_serie para os valores ou a descrever_serie para a ficha completa. Se já
        souber o código, vá direto a obter_serie. A busca ignora acento e caixa, aceita
        sinônimos ('inflação' acha o IPCA) e o próprio código; ordena pela relevância
        (termo exato antes de nome e notas). Lista vazia vem com observação: tente um
        sinônimo, use obter_serie se souber o código ou registre com reportar_lacuna."""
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
        os avisos da resposta (nível da revisão, quebras de série, série oficial equivalente).

        Parâmetros combinados: data_final no futuro vira hoje; com transformação
        mensal (media_mensal, fim_de_mes, acumulado_mensal) o mês de data_inicial entra
        inteiro. serie_deflatora só vale para deflacionar e juro_real_*; data_base só
        para deflacionar. Nas demais transformações os dois são ignorados."""
        try:
            return servico.obter(
                codigo, data_inicial, data_final, transformacao, data_base, serie_deflatora
            )
        except (ErroFonte, PeriodoInvalido, ErroTransformacao) as erro:
            raise ToolError(str(erro)) from erro

    @servidor.tool(
        title="Listar transformações disponíveis",
        annotations=ToolAnnotations(read_only_hint=True, open_world_hint=False),
    )
    def listar_transformacoes(
        codigo: Annotated[
            int | None,
            Field(
                gt=0,
                description="Código SGS para listar só o que a série aceita (e a série "
                "oficial equivalente), ou null para listar todas.",
            ),
        ],
    ) -> ListaTransformacoes:
        """Lista os cálculos prontos que obter_serie, comparar_series e resumir_serie
        aceitam em transformacao: nome, fórmula, quando usar, unidade do resultado e
        que tipo de série aceita (ex.: acumulado_12_meses, juro_real_12_meses,
        media_mensal, anualizar).

        Use antes de pedir um cálculo quando não souber o nome exato ou se a série
        aceita. Não consulta a API do Banco Central nem devolve valores. Com codigo,
        indica também a série oficial que já traz o mesmo cálculo, para citar."""
        try:
            return _listar_transformacoes(servico, codigo)
        except ErroTransformacao as erro:
            raise ToolError(str(erro)) from erro

    @servidor.tool(title="Comparar séries lado a lado", annotations=so_leitura)
    def comparar_series(
        codigos: Annotated[
            list[int],
            Field(
                min_length=2,
                max_length=MAX_SERIES_COMPARADAS,
                description="De 2 a 5 códigos SGS, ex.: [433, 189, 188] (IPCA, IGP-M, INPC).",
            ),
        ],
        data_inicial: Annotated[
            date | None,
            Field(description="Início (AAAA-MM-DD). Padrão: 12 meses atrás (30 dias se diária)."),
        ] = None,
        data_final: Annotated[date | None, Field(description="Fim (AAAA-MM-DD). Padrão: hoje.")] = (
            None
        ),
        transformacoes: Annotated[
            list[str | None] | None,
            Field(
                max_length=MAX_SERIES_COMPARADAS,
                description="Opcional. Um nome (vale para todas) ou um por série, na ordem de "
                "codigos; null = sem transformação. Ex.: ['acumulado_12_meses'] ou "
                "[null, 'media_mensal']. Veja listar_transformacoes.",
            ),
        ] = None,
        alinhamento: Annotated[
            Literal["intersecao", "uniao"],
            Field(
                description="intersecao: só datas presentes em todas; uniao: todas as datas, "
                "com null onde faltar."
            ),
        ] = "intersecao",
        serie_deflatora: Annotated[
            int,
            Field(gt=0, description="Só para deflacionar e juro real: taxa mensal de inflação."),
        ] = 433,
    ) -> RespostaComparacao:
        """Busca de 2 a 5 séries oficiais do SGS no mesmo período e devolve uma tabela
        alinhada por data, com transformação opcional por série, avisos e proveniência de
        cada uma. Exemplos: IPCA, IGP-M e INPC acumulados em 12 meses (reajuste de
        aluguel); Selic diária em média mensal contra o IPCA.

        Use quando a pergunta envolve mais de uma série; não junte respostas de
        obter_serie nem faça contas por conta própria. As periodicidades precisam
        coincidir: leve séries diárias a mensal com media_mensal, fim_de_mes ou
        acumulado_mensal. Só leitura: consulta api.bcb.gov.br com cache local.
        Repasse os avisos de cada série (marcados com o código).

        Parâmetros combinados: a transformação de cada série é aplicada antes do
        alinhamento, então intersecao compara só as datas que sobram em todas depois
        do cálculo. serie_deflatora vale para todas as séries com deflacionar ou
        juro_real_*."""
        try:
            return comparar(
                servico,
                codigos,
                data_inicial,
                data_final,
                transformacoes,
                alinhamento,
                serie_deflatora,
            )
        except (ErroFonte, PeriodoInvalido, ErroTransformacao) as erro:
            raise ToolError(str(erro)) from erro

    @servidor.tool(title="Resumir série no período", annotations=so_leitura)
    def resumir_serie(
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
            Field(
                description="Opcional. Resume a série já transformada, ex.: "
                "acumulado_12_meses. Veja listar_transformacoes."
            ),
        ] = None,
    ) -> ResumoSerie:
        """Resume uma série oficial do SGS num período, com tudo calculado em código:
        último valor e data, mínimo, máximo, média, mediana, variação ou acumulado no
        período, últimos 12 meses, "maior/menor desde" e há quantos dias saiu o último
        dado, mais uma frase pronta (leitura) e a citação da fonte.

        Use para perguntas como "como está a inflação", "a Selic é a maior desde
        quando" ou "o desemprego subiu no ano". Para a lista completa de valores use
        obter_serie. "Maior/menor desde" considera só o período consultado: amplie
        data_inicial para olhar mais longe. Só leitura, com cache local. Repasse os
        avisos da resposta."""
        try:
            return resumir(servico, codigo, data_inicial, data_final, transformacao)
        except (ErroFonte, PeriodoInvalido, ErroTransformacao) as erro:
            raise ToolError(str(erro)) from erro

    @servidor.tool(title="Corrigir valor por índice ou taxa", annotations=so_leitura)
    def corrigir_valor(
        valor: Annotated[
            float,
            Field(gt=0, le=1e12, description="Valor em reais a corrigir, ex.: 1000 ou 1234.56."),
        ],
        indice: Annotated[
            IndiceCorrecao,
            Field(
                description="ipca, ipca_15, inpc, igpm, igpdi (índices de preços, mensais), "
                "selic, cdi (taxas diárias) ou poupanca (aniversários mensais, desde 05/2012)."
            ),
        ],
        data_inicial: Annotated[
            date,
            Field(
                description="Data do valor original (AAAA-MM-DD), a partir de 1994-07-01. "
                "Nos índices de preços só o mês conta."
            ),
        ],
        data_final: Annotated[
            date | None,
            Field(description="Data até a qual corrigir (AAAA-MM-DD). Padrão e máximo: hoje."),
        ] = None,
    ) -> RespostaCorrecao:
        """Corrige um valor em reais entre duas datas por um índice de preços (IPCA,
        IPCA-15, INPC, IGP-M, IGP-DI), pela Selic, CDI ou poupança, no estilo da
        Calculadora do Cidadão, e devolve valor corrigido, fator, variação, a regra de
        datas usada e a fonte.

        Use para "quanto valem hoje R$ 1.000 de 2015", reajuste de aluguel pelo IGP-M
        ou atualização de dívida. Índices de preços: do mês inicial ao final, os dois
        inclusive. Selic e CDI: dias úteis da data inicial (inclusive) à final
        (exclusive). O cálculo é de referência e pode diferir em centavos de sistemas
        oficiais; repasse os avisos ao usuário. Só leitura, com cache local."""
        try:
            # repr devolve o decimal digitado (ex.: 1234.56), sem o ruído binário do float.
            exato = Decimal(repr(valor))
            return corrigir(servico, exato, indice, data_inicial, data_final)
        except (ErroFonte, PeriodoInvalido, ErroTransformacao) as erro:
            raise ToolError(str(erro)) from erro

    @servidor.tool(title="Simular renda fixa no histórico", annotations=so_leitura)
    def simular_renda_fixa(
        valor: Annotated[
            float, Field(gt=0, le=1e12, description="Valor aplicado em reais, ex.: 10000.")
        ],
        indexador: Annotated[
            Indexador,
            Field(
                description="cdi (CDB, LC, LCI, LCA pós), selic (Tesouro Selic), prefixado, "
                "ipca (IPCA + juro real) ou poupanca."
            ),
        ],
        data_aplicacao: Annotated[
            date, Field(description="Data da aplicação (AAAA-MM-DD), a partir de 1994-07-01.")
        ],
        data_resgate: Annotated[
            date | None,
            Field(description="Data do resgate (AAAA-MM-DD). Padrão e máximo: hoje."),
        ] = None,
        taxa: Annotated[
            float | None,
            Field(
                ge=0,
                le=1000,
                description="cdi/selic: % do indexador (padrão 100, ex.: 110). prefixado: % "
                "a.a. ipca: juro real % a.a. somado ao IPCA. poupanca: ignore.",
            ),
        ] = None,
        isento_ir: Annotated[
            bool,
            Field(description="true para LCI e LCA de pessoa física (isentas de IR)."),
        ] = False,
    ) -> SimulacaoRendaFixa:
        """Simula quanto uma aplicação de renda fixa rendeu de verdade entre duas datas
        passadas, com dados oficiais do SGS: valor bruto, IOF, IR pela tabela regressiva,
        valor líquido, rentabilidade líquida ao ano e real (descontado o IPCA) e a
        comparação com a poupança no mesmo período.

        Use para "quanto rendeu um CDB de 110% do CDI desde 2024", "LCI de 90% do CDI ou
        poupança" ou "Tesouro Selic no último ano". É histórico: não projeta o futuro
        nem recomenda produto. Alíquotas vêm de catalogo/tributacao.yaml, com lei e
        vigência; a resposta traz a regra de datas usada. Repasse os avisos ao usuário,
        inclusive o de que não é recomendação. Só leitura, com cache local."""
        try:
            return _simular(
                servico,
                Decimal(repr(valor)),
                indexador,
                data_aplicacao,
                data_resgate,
                None if taxa is None else Decimal(repr(taxa)),
                isento_ir,
            )
        except (ErroFonte, PeriodoInvalido, ErroTransformacao) as erro:
            raise ToolError(str(erro)) from erro

    @servidor.tool(
        title="Taxa equivalente entre isento e tributado",
        annotations=ToolAnnotations(read_only_hint=True, open_world_hint=False),
    )
    def taxa_equivalente(
        taxa: Annotated[
            float,
            Field(
                gt=0, le=1000, description="Taxa a converter, ex.: 90 (% do CDI) ou 12 (% a.a.)."
            ),
        ],
        forma: Annotated[
            Literal["percentual_cdi", "ao_ano"],
            Field(description="percentual_cdi (ex.: 90% do CDI) ou ao_ano (% a.a. prefixado)."),
        ],
        prazo_dias: Annotated[
            int,
            Field(gt=0, le=20000, description="Prazo em dias corridos; define a faixa de IR."),
        ],
        sentido: Annotated[
            Literal["isento_para_tributado", "tributado_para_isento"],
            Field(
                description="isento_para_tributado: quanto um CDB precisa pagar para empatar "
                "com a LCI/LCA; tributado_para_isento: o contrário."
            ),
        ],
        dias_uteis: Annotated[
            int | None,
            Field(gt=0, description="Só para ao_ano: dias úteis do prazo. Padrão: estimado."),
        ] = None,
    ) -> TaxaEquivalente:
        """Converte a taxa de um título isento de IR (LCI, LCA) na taxa equivalente de um
        tributado (CDB, LC, Tesouro) para o mesmo prazo, ou o contrário, pela alíquota
        da tabela regressiva. Ex.: LCI a 90% do CDI em 200 dias equivale a CDB a 112,5%.

        Use antes de comparar ofertas com tributação diferente; não faça a conta de
        cabeça. Não consulta a API do Banco Central. Considera só o IR (não IOF, FGC,
        liquidez nem risco do emissor) e não é recomendação de investimento; repasse os
        avisos, inclusive mudanças de lei pendentes."""
        try:
            return _equivalente(Decimal(repr(taxa)), forma, prazo_dias, sentido, dias_uteis)
        except PeriodoInvalido as erro:
            raise ToolError(str(erro)) from erro

    @servidor.tool(title="Painel de mercado do dia", annotations=so_leitura)
    def painel_mercado(
        data: Annotated[
            date | None,
            Field(
                description="Data de referência (AAAA-MM-DD): último valor publicado até ela. "
                "null = hoje."
            ),
        ],
    ) -> PainelMercado:
        """Devolve numa só chamada o último valor oficial de meta Selic, Selic efetiva, CDI
        ao ano, IPCA do mês e em 12 meses, juro real ex-post em 12 meses e dólar, cada
        um com a própria data, mais a próxima reunião do Copom da agenda curada.

        Use para boletins diários e perguntas do tipo "como está o mercado hoje"; para
        a história de um indicador use resumir_serie ou obter_serie. Índices mensais
        têm data semanas atrás: repasse a data de cada item e os avisos. Indicador que
        falhou vem com valor nulo e erro preenchido; se nenhum foi coletado, a chamada
        retorna erro. Só leitura, com cache local."""
        try:
            return _painel(servico, data)
        except (ErroFonte, PeriodoInvalido) as erro:
            raise ToolError(str(erro)) from erro

    @servidor.tool(title="Histórico de decisões do Copom", annotations=so_leitura)
    def historico_copom(
        data_inicial: Annotated[
            date | None,
            Field(
                description="Início (AAAA-MM-DD), inclusivo. null = começo do mês 3 anos "
                "antes de data_final; amplie para ver ciclos mais antigos."
            ),
        ],
        data_final: Annotated[
            date | None,
            Field(
                description="Fim (AAAA-MM-DD), inclusivo. Padrão: hoje; datas futuras viram hoje."
            ),
        ] = None,
    ) -> HistoricoCopom:
        """Lista as decisões do Copom sobre a meta Selic no período (alta, corte ou
        manutenção, em pontos-base), a meta atual e desde quando vale, o ciclo atual e
        a próxima reunião, derivados da série oficial 432.

        Use para "quantos cortes no ciclo", "desde quando a Selic está em X" ou "o que
        o Copom decidiu na última reunião". Manutenções só aparecem para reuniões da
        agenda curada (2026 em diante); antes disso só as mudanças. Não prevê a próxima
        decisão; para a data da próxima reunião sem o histórico use proximos_eventos.
        Só leitura: consulta a série 432 na API do Banco Central e guarda em cache local
        por 12 horas. O ciclo é contado dentro da janela pedida; se a meta atual vigora
        desde antes dela, a resposta avisa para ampliar data_inicial. Repasse os avisos."""
        try:
            return _historico(servico, data_inicial, data_final)
        except (ErroFonte, PeriodoInvalido) as erro:
            raise ToolError(str(erro)) from erro

    @servidor.tool(
        title="Próximos eventos da agenda",
        annotations=ToolAnnotations(read_only_hint=True, open_world_hint=False),
    )
    def proximos_eventos(
        tipo: Annotated[
            TipoEvento | None,
            Field(
                description="copom, ipca ou ipca_15; null = todos os tipos. Hoje só copom "
                "tem datas na agenda."
            ),
        ],
        limite: Annotated[
            int,
            Field(
                ge=1, le=20, description="Máximo de eventos (1 a 20), os mais próximos primeiro."
            ),
        ] = 5,
    ) -> ProximosEventos:
        """Próximas datas da agenda curada (reuniões do Copom 2026 e 2027), com a fonte de
        cada data. Responde "quando é o próximo Copom" sem chutar.

        Não consulta a API do Banco Central: lê um arquivo revisado à mão, que não prevê
        reuniões extraordinárias. Datas de IPCA e IPCA-15 ainda não estão na agenda;
        a resposta avisa quando faltar algo. Use para datas futuras; para decisões já
        tomadas use historico_copom. Devolve os eventos de hoje em diante, em ordem de
        data, até o limite; lista vazia quando a agenda acaba, com aviso."""
        return _proximos(servico.hoje(), tipo, limite)

    @servidor.tool(
        title="Reportar lacuna",
        annotations=ToolAnnotations(
            read_only_hint=False, open_world_hint=False, destructive_hint=False
        ),
    )
    def reportar_lacuna(
        tipo: Annotated[
            TipoLacuna,
            Field(
                description="Categoria: serie_ausente (fora do catálogo), "
                "transformacao_ausente (cálculo que não existe), valor_divergente (difere "
                "da fonte oficial), metadado_errado, erro (falha de ferramenta) ou outro."
            ),
        ],
        codigo_serie: Annotated[
            int | None,
            Field(gt=0, description="Código SGS envolvido, se houver; null quando não há série."),
        ] = None,
        transformacao: Annotated[
            str | None,
            Field(
                max_length=40,
                description="Nome curto da transformação pedida, ex.: media_movel; "
                "null se não se aplica.",
            ),
        ] = None,
        detalhe: Annotated[
            str,
            Field(
                max_length=280,
                description="O que faltou, em até 280 caracteres, sem dados pessoais "
                "(e-mails e números longos são removidos).",
            ),
        ] = "",
    ) -> ResultadoLacuna:
        """Registra localmente o que faltou ou deu errado no servidor, para o mantenedor
        priorizar melhorias: série ausente do catálogo, transformação que não existe,
        valor que diverge da fonte oficial, metadado errado ou erro de ferramenta.

        Use depois que outra ferramenta falhar ou não atender (ex.: buscar_serie vazio,
        transformação recusada por obter_serie), nunca para registrar a pergunta do
        usuário nem dados pessoais. Não corrige nada nem substitui uma resposta: diga
        ao usuário o que faltou. Só grava se o usuário ativou (MCP_SGS_LACUNAS=1); sem
        isso devolve registrado=false sem efeito. Grava em arquivo local, sem enviar
        nada para fora da máquina; e-mails e números longos no detalhe são removidos."""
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

        @servidor.tool(title="Inflação esperada para 12 meses (Focus)", annotations=so_leitura)
        def obter_focus_inflacao_12_meses(
            indicador: Annotated[
                IndicadorInflacao12Meses, Field(description="Índice de inflação: IPCA ou IGP-M.")
            ],
            data_inicial: Annotated[
                date | None,
                Field(description="Primeira data de coleta. Padrão: 30 dias antes da final."),
            ] = None,
            data_final: Annotated[
                date | None, Field(description="Última data de coleta. Padrão: hoje.")
            ] = None,
        ) -> RespostaFocusInflacao12Meses:
            """Inflação esperada pelo mercado para os 12 meses seguintes a cada data de
            coleta do boletim Focus (série suavizada): mediana, média, mínimo, máximo e
            respondentes. Use para "quanto o mercado espera de IPCA em 12 meses"; para o
            ano-calendário use obter_expectativas_focus. É previsão de mercado, não o
            índice oficial; o IPCA realizado vem de obter_serie (433)."""
            try:
                return fonte_focus.inflacao_12_meses(indicador, data_inicial, data_final)
            except (ErroFonte, PeriodoInvalido) as erro:
                raise ToolError(str(erro)) from erro

        @servidor.tool(title="Selic esperada por reunião do Copom (Focus)", annotations=so_leitura)
        def obter_focus_selic_copom(
            data_final: Annotated[
                date,
                Field(description="Última data de coleta; use hoje para o boletim mais recente."),
            ],
            reuniao: Annotated[
                str | None,
                Field(
                    pattern=r"^R[1-8]/(19|20)\d{2}$",
                    description="Reunião no formato do BCB, ex.: R1/2027. Padrão: todas.",
                ),
            ] = None,
            data_inicial: Annotated[
                date | None,
                Field(description="Primeira data de coleta. Padrão: 14 dias antes da final."),
            ] = None,
        ) -> RespostaFocusSelic:
            """Meta Selic que o mercado espera ao fim de cada reunião do Copom, por data de
            coleta do boletim Focus (mediana, média, mínimo, máximo e respondentes), mais a
            trajetória por reunião na coleta mais recente. Use para "o que o mercado espera
            do próximo Copom". É previsão de mercado: a decisão efetiva é a série 432 em
            obter_serie."""
            try:
                return fonte_focus.selic_por_reuniao(reuniao, data_inicial, data_final)
            except (ErroFonte, PeriodoInvalido) as erro:
                raise ToolError(str(erro)) from erro

        @servidor.tool(title="Juro real ex-ante (Selic e Focus)", annotations=so_leitura)
        def calcular_juro_real_ex_ante(
            data: Annotated[
                date,
                Field(description="Data de referência; use hoje para o último dado disponível."),
            ],
        ) -> RespostaJuroRealExAnte:
            """Juro real ex-ante numa data: meta Selic vigente (SGS 432) contra a mediana do
            Focus para o IPCA dos 12 meses seguintes, pela equação de Fisher, com as duas
            fontes citadas. É uma aproximação: usa a meta vigente, não o swap DI de 360
            dias. Para o juro real ex-post (inflação já ocorrida) use obter_serie com a
            transformação juro_real_12_meses."""
            try:
                return _calcular_ex_ante(servico, fonte_focus, data)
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

    if tesouro is None and os.environ.get("MCP_SGS_TESOURO") == "1":
        tesouro = FonteTesouro()
    if tesouro is not None:
        fonte_tesouro = tesouro

        @servidor.tool(title="Taxas e preços do Tesouro Direto", annotations=so_leitura)
        def obter_tesouro_direto(
            titulo: Annotated[
                TituloTesouro, Field(description="Título, ex.: 'Tesouro IPCA+', 'Tesouro Selic'.")
            ],
            vencimento: Annotated[
                date | None,
                Field(description="Data de vencimento do título. Padrão: todos os vencimentos."),
            ] = None,
            data_inicial: Annotated[
                date | None,
                Field(description="Primeira Data Base. Sem datas: só a mais recente."),
            ] = None,
            data_final: Annotated[
                date | None, Field(description="Última Data Base. Sem datas: só a mais recente.")
            ] = None,
        ) -> RespostaTesouro:
            """Taxas (% a.a.) e preços unitários (R$) de compra e de venda dos títulos do
            Tesouro Direto por dia, do arquivo oficial do Tesouro Transparente, com fonte
            citada. Sem datas, devolve a cotação mais recente de cada vencimento. Use para
            "quanto paga o IPCA+ 2035" ou a taxa de um prefixado numa data. Não é a cotação
            em tempo real nem recomendação; Selic e IPCA vêm de obter_serie."""
            try:
                return fonte_tesouro.obter(titulo, vencimento, data_inicial, data_final)
            except (ErroFonte, PeriodoInvalido) as erro:
                raise ToolError(str(erro)) from erro

    return servidor
