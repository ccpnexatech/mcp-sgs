"""Prompts MCP prontos, um por público (ADR 0011).

Cada prompt é um roteiro de trabalho que o usuário escolhe no cliente MCP (no Claude
Desktop, pelo menu de prompts). O texto só orienta o assistente: os números continuam
vindo das ferramentas, e os cálculos, das transformações testadas.

Os roteiros citam as ferramentas da fase 1 e, com "se disponível", as ferramentas de
análise (corrigir_valor, resumir_serie, comparar_series, listar_transformacoes, ADR 0013),
para funcionar com ou sem elas.
"""

from __future__ import annotations

from typing import Annotated

from mcp.server.mcpserver import MCPServer
from pydantic import Field

REGRAS_COMUNS = """\
Regras:
- Nenhum número de memória: todo valor vem de obter_serie (ou de outra ferramenta do servidor).
- Nenhuma conta feita por você: use a transformação pronta ou a ferramenta dedicada,
  se o servidor tiver uma (veja a lista de ferramentas disponíveis).
- Repasse os avisos da resposta (nível da revisão metodológica, quebra de série,
  série revisável, série oficial equivalente).
- Termine com a fonte, usando o campo como_citar e a data da consulta.
- Se faltar série ou cálculo, diga o que faltou e use reportar_lacuna."""


def _roteiro(objetivo: str, passos: list[str]) -> str:
    numerados = "\n".join(f"{i}. {p}" for i, p in enumerate(passos, start=1))
    return f"{objetivo}\n\nPassos:\n{numerados}\n\n{REGRAS_COMUNS}"


def registrar_prompts(servidor: MCPServer) -> None:
    """Registra os prompts prontos no servidor."""

    @servidor.prompt(
        title="Checar uma afirmação com dado oficial",
        description=(
            "Para jornalistas, checadores e qualquer pessoa: confere uma frase sobre "
            "inflação, juros, câmbio ou atividade contra a série oficial e dá um veredito."
        ),
    )
    def checar_afirmacao(
        afirmacao: Annotated[
            str, Field(description="A frase a checar, ex.: 'a inflação de 2024 passou de 5%'.")
        ],
    ) -> str:
        return _roteiro(
            f"Cheque esta afirmação com dados oficiais do Banco Central: «{afirmacao}»",
            [
                "Identifique o indicador, o período exato e a medida (mensal, acumulado no "
                "ano, em 12 meses, média) que a frase usa. Se o período for ambíguo, diga "
                "qual leitura você escolheu.",
                "Ache a série com buscar_serie e confira a unidade com descrever_serie.",
                "Busque o valor com obter_serie. Para acumulados entre duas datas, use a "
                "transformação acumulado_no_periodo; nunca some taxas mensais.",
                "Para frases como 'maior desde', use resumir_serie se disponível (campos "
                "ultimo_e_o_maior_desde e ultimo_e_o_menor_desde).",
                "Dê o veredito (correta, imprecisa, falsa ou sem dado oficial) em uma "
                "frase, seguido do número oficial e do período.",
                "Aponte o erro mais provável quando houver (período trocado, taxas "
                "somadas, versão antiga do dado).",
            ],
        )

    @servidor.prompt(
        title="Corrigir um valor pela inflação ou por um índice",
        description=(
            "Para cidadãos, advogados e contadores: atualiza um valor entre duas datas "
            "(aluguel, dívida, salário) pelo IPCA, IGP-M, INPC ou outro índice do catálogo."
        ),
    )
    def corrigir_valor_por_indice(
        valor: Annotated[str, Field(description="Valor em reais, ex.: '1500,00'.")],
        data_inicial: Annotated[str, Field(description="Mês de origem do valor, ex.: '2023-01'.")],
        data_final: Annotated[str, Field(description="Mês de destino, ex.: '2024-12'.")],
        indice: Annotated[
            str, Field(description="Índice, ex.: 'IPCA', 'IGP-M', 'INPC'. Vazio: IPCA.")
        ] = "IPCA",
    ) -> str:
        return _roteiro(
            f"Atualize R$ {valor} de {data_inicial} até {data_final} pelo {indice or 'IPCA'}.",
            [
                "Use corrigir_valor se o servidor a oferecer (índices: ipca, ipca_15, inpc, "
                "igpm, igpdi, selic, cdi). Senão, ache a série mensal do índice com "
                "buscar_serie e peça a obter_serie a transformação acumulado_no_periodo.",
                "Diga a regra de meses usada (corrigir_valor inclui o mês inicial e o final, "
                "como a Calculadora do Cidadão), porque contratos e calculadoras diferem.",
                "Se o usuário quiser comparar índices (ex.: aluguel por IGP-M ou IPCA), use "
                "comparar_series com acumulado_12_meses, se disponível.",
                "Mostre o fator acumulado, a variação em % e o valor corrigido, todos vindos "
                "da ferramenta.",
                "Avise que o resultado é referência, não laudo nem parecer, e que contratos "
                "podem prever outro índice, data-base ou regra.",
            ],
        )

    @servidor.prompt(
        title="Panorama da conjuntura",
        description=(
            "Para consultores e analistas: resumo da última leitura, da tendência e do "
            "contexto de um tema (inflação, juros, crédito, atividade, câmbio ou fiscal)."
        ),
    )
    def panorama_conjuntura(
        tema: Annotated[
            str,
            Field(description="Tema: 'inflação', 'juros', 'crédito', 'atividade', 'câmbio'..."),
        ],
        meses: Annotated[str, Field(description="Janela em meses, ex.: '12'. Vazio: 12.")] = "12",
    ) -> str:
        janela = meses or "12"
        return _roteiro(
            f"Monte um panorama de {tema} nos últimos {janela} meses com séries oficiais.",
            [
                f"Use buscar_serie com '{tema}' e escolha de 2 a 4 séries centrais; diga por "
                "que escolheu cada uma.",
                "Para cada série, use resumir_serie se disponível (última leitura, 12 meses, "
                "maior/menor desde, frase pronta); senão, obter_serie com a transformação "
                "adequada (veja listar_transformacoes).",
                "Se o tema for juros, mostre o juro real com obter_serie(4390, "
                "transformacao='juro_real_12_meses'), se disponível; nunca subtraia inflação "
                "de juros à mão.",
                "Feche com 3 pontos de leitura econômica, separando o que é dado do que é "
                "interpretação sua.",
            ],
        )

    @servidor.prompt(
        title="Preparar dados para pesquisa",
        description=(
            "Para pesquisadores e estudantes de pós: reúne séries para um estudo, com "
            "quebras de série, revisões e citação prontas para o texto."
        ),
    )
    def preparar_dados_pesquisa(
        series: Annotated[
            str,
            Field(description="Séries ou temas, ex.: 'IPCA, Selic meta, IBC-Br' ou '433, 432'."),
        ],
        periodo: Annotated[str, Field(description="Período, ex.: '2010-01 a 2024-12'.")],
    ) -> str:
        return _roteiro(
            f"Prepare os dados de {series} para o período {periodo}, para uso em pesquisa.",
            [
                "Para cada série, confirme código, unidade, periodicidade e notas com "
                "descrever_serie, e o status da revisão metodológica.",
                "Busque os valores com obter_serie (o servidor divide períodos longos).",
                "Liste as quebras de série e mudanças de metodologia dentro do período e "
                "diga se a série é revisada depois da divulgação. O SGS guarda só a versão "
                "atual: registre a data da consulta para reprodutibilidade.",
                "Se as periodicidades forem diferentes, não converta de cabeça: use "
                "comparar_series ou transformações como media_mensal e fim_de_mes, se "
                "disponíveis; mensal para trimestral ou anual ainda não existe, registre a "
                "lacuna.",
                "Entregue uma tabela por série e um parágrafo de fonte pronto para a seção "
                "de dados do artigo, com códigos SGS e data de acesso.",
            ],
        )

    @servidor.prompt(
        title="Explicar um indicador com dados reais",
        description=(
            "Para estudantes: explica um indicador (o que mede, quem produz, como ler) e "
            "mostra um exemplo com o dado oficial mais recente."
        ),
    )
    def explicar_indicador(
        indicador: Annotated[
            str, Field(description="Indicador, ex.: 'IPCA', 'Selic', 'IBC-Br', 'dívida bruta'.")
        ],
    ) -> str:
        return _roteiro(
            f"Explique o indicador {indicador} para um estudante de graduação.",
            [
                "Ache a série com buscar_serie e use descrever_serie para unidade, "
                "periodicidade e notas.",
                "Explique em linguagem simples o que mede, quem produz o dado e se é taxa "
                "ou nível (e por que isso muda a conta: taxas se compõem, não se somam).",
                "Mostre um exemplo real com obter_serie: a última leitura e o acumulado em "
                "12 meses ou a variação, conforme a série.",
                "Proponha 2 perguntas de exercício que o estudante pode responder com o "
                "próprio servidor.",
            ],
        )

    @servidor.prompt(
        title="Acompanhar crédito e juros bancários",
        description=(
            "Para bancos e analistas de crédito: saldo, taxa média e inadimplência da "
            "carteira, comparados à Selic, com as séries disponíveis no catálogo."
        ),
    )
    def acompanhar_credito(
        meses: Annotated[str, Field(description="Janela em meses, ex.: '24'. Vazio: 24.")] = "24",
    ) -> str:
        janela = meses or "24"
        return _roteiro(
            f"Acompanhe o mercado de crédito nos últimos {janela} meses.",
            [
                "Use buscar_serie com 'crédito' e 'inadimplência' e liste o que o catálogo "
                "tem (saldo, taxa média, inadimplência); diga o que faltou, como recortes "
                "por pessoa física, jurídica ou modalidade.",
                "Para o saldo, traga a variação em 12 meses; para taxa e inadimplência, a "
                "última leitura e a de 12 meses antes, sempre vindas de obter_serie.",
                "Compare com a meta Selic no mesmo período (série 432), com comparar_series "
                "se disponível.",
                "Feche com o que os dados indicam sobre o ciclo de crédito, separando "
                "dado de interpretação.",
            ],
        )

    @servidor.prompt(
        title="Boletim do dia para quem investe",
        description=(
            "Para educadores financeiros, assessores e criadores de conteúdo: Selic, CDI, "
            "inflação, dólar, juro real e próximos eventos (Copom, IPCA), com fonte."
        ),
    )
    def boletim_do_dia() -> str:
        return _roteiro(
            "Monte o boletim de hoje para investidores pessoa física, só com dados oficiais.",
            [
                "Use painel_mercado(data=null) se disponível; senão, resumir_serie para a "
                "meta Selic (432), o CDI acumulado no mês (4391), o IPCA (433, acumulado "
                "em 12 meses) e o dólar PTAX de venda (1). Dê cada valor com a data de referência.",
                "Traga o juro real em 12 meses com obter_serie(4390, "
                "transformacao='juro_real_12_meses'); nunca subtraia à mão.",
                "Liste os próximos eventos com proximos_eventos(tipo=null), se disponível, e "
                "o ciclo de juros com historico_copom. Não informe datas de memória: se a "
                "agenda não tiver o evento, diga que a data não está disponível.",
                "Se o servidor tiver o Focus, traga a mediana do IPCA 12 meses à frente "
                "(obter_focus_inflacao_12_meses), a Selic esperada para a próxima reunião "
                "(obter_focus_selic_copom) e o juro real ex-ante (calcular_juro_real_ex_ante), "
                "e diga que é expectativa de mercado, não dado oficial.",
                "Feche com 3 frases simples do que isso muda para quem investe em renda "
                "fixa, separando dado de interpretação, e com o aviso: cálculo com dados "
                "públicos, não é recomendação de investimento.",
            ],
        )

    @servidor.prompt(
        title="Simular um investimento de renda fixa",
        description=(
            "Para assessores, planejadores e investidores: quanto um CDB, LCI/LCA, título "
            "pós-Selic, IPCA+, prefixado ou a poupança teria rendido, bruto e líquido."
        ),
    )
    def simular_investimento(
        valor: Annotated[str, Field(description="Valor aplicado em reais, ex.: '10000'.")],
        data_inicial: Annotated[str, Field(description="Data da aplicação, ex.: '2023-01-02'.")],
        data_final: Annotated[str, Field(description="Data do resgate, ex.: '2024-12-30'.")],
        produtos: Annotated[
            str,
            Field(
                description="Produtos a comparar, ex.: 'CDB 100% do CDI, LCI 90% do CDI, poupança'."
            ),
        ],
    ) -> str:
        return _roteiro(
            f"Compare quanto R$ {valor} aplicados de {data_inicial} a {data_final} teriam "
            f"rendido em: {produtos}.",
            [
                "Use simular_renda_fixa se disponível, uma chamada por produto: indexador "
                "cdi, selic, prefixado, ipca ou poupanca; taxa em % do CDI ou da Selic, % a.a. "
                "no prefixado ou juro real % a.a. no ipca; isento_ir=true para LCI/LCA. Ela "
                "aplica as taxas oficiais do período, o IR regressivo e o IOF. Se não "
                "houver, use corrigir_valor (selic, cdi) para o bruto, diga que o líquido "
                "não pôde ser calculado e registre a lacuna.",
                "Para comparar LCI/LCA com CDB, use taxa_equivalente, se disponível, e "
                "repasse o aviso sobre mudanças de tributação de LCI/LCA quando houver.",
                "Para um título do Tesouro Direto, use obter_tesouro_direto se disponível, "
                "para a taxa de mercado na data da aplicação.",
                "Mostre uma tabela por produto: valor bruto, imposto, valor líquido, "
                "rentabilidade líquida em % e quanto rendeu acima da inflação (IPCA do "
                "mesmo período, calculado pelo servidor).",
                "Diga quais regras de tributação foram usadas e de quando são.",
                "Avise que é simulação com dados passados, que o resultado real depende do "
                "emissor, das taxas contratadas e de custos, e que não é recomendação de "
                "investimento.",
            ],
        )

    @servidor.prompt(
        title="Explicar um conceito de investimento com dados reais",
        description=(
            "Para educadores financeiros: explica juro real, CDI, poupança, IPCA+, "
            "Copom ou tributação com um exemplo calculado pelo servidor."
        ),
    )
    def explicar_para_investidor(
        conceito: Annotated[
            str,
            Field(description="Conceito, ex.: 'juro real', 'por que a poupança perde do CDI'."),
        ],
    ) -> str:
        return _roteiro(
            f"Explique «{conceito}» para um investidor iniciante, com um exemplo real.",
            [
                "Explique o conceito em linguagem simples, em até 5 frases, sem jargão sem "
                "explicação.",
                "Monte um exemplo com dados oficiais: escolha as séries com buscar_serie e "
                "calcule com as ferramentas do servidor (simular_renda_fixa, "
                "taxa_equivalente, historico_copom, comparar_series ou, para juro real "
                "esperado, calcular_juro_real_ex_ante, se disponíveis).",
                "Mostre o exemplo em uma tabela curta e diga o que o número ensina.",
                "Aponte o erro comum sobre o conceito (ex.: somar taxas mensais, comparar "
                "LCI com CDB sem descontar o IR).",
                "Feche com o aviso: conteúdo educativo, não é recomendação de investimento.",
            ],
        )
