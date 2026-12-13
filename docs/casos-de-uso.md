# Casos de uso por público

Este guia mostra, para cada público, uma pergunta real, a ferramenta que responde, por que usar o mcp-sgs em vez de perguntar direto à IA, e como fica a resposta. Os exemplos usam `‹valor›` no lugar dos números: os valores de verdade só existem quando a ferramenta consulta o Banco Central, e este guia não inventa números.

## Por que usar, em uma frase

Sem o mcp-sgs, a IA responde números de memória e erra: mistura o primeiro valor divulgado com revisões, troca períodos e "conhece" dados que ainda não saíram ([Crane, Karra e Soto, Federal Reserve, 2025](https://www.federalreserve.gov/econres/feds/total-recall-evaluating-the-macroeconomic-knowledge-of-large-language-models.htm)). Com o mcp-sgs, o número vem da API oficial, a conta é feita em código testado e a resposta traz fonte, código da série e data da consulta.

O que isso poupa, para todos os públicos:

| Sem o mcp-sgs | Com o mcp-sgs |
| --- | --- |
| Descobrir o código da série (o SGS não busca por nome) | `buscar_serie("inflação")` |
| Baixar em janelas de 10 anos e juntar | `obter_serie` divide e junta sozinho |
| Lembrar que taxas se compõem, não se somam | Transformações testadas (`acumulado_no_periodo`, `acumulado_12_meses`...) |
| Saber que transformações valem para a série | `listar_transformacoes(codigo)` |
| Saber se a série mudou de metodologia | Avisos de revisão e de quebra de série na resposta ([revisão metodológica](revisao/README.md)) |
| Montar a citação | Campo `como_citar` pronto, com data da consulta |

## Prompts prontos

O servidor traz um roteiro pronto para cada público. No Claude Desktop, eles aparecem no menu de prompts do servidor `sgs`; em outros clientes, na lista de prompts do MCP.

| Prompt | Para quem | O que faz |
| --- | --- | --- |
| `checar_afirmacao` | Jornalistas, checadores, cidadãos | Confere uma frase contra a série oficial e dá um veredito |
| `corrigir_valor_por_indice` | Cidadãos, advogados, contadores | Atualiza um valor entre duas datas por IPCA, IGP-M, INPC... |
| `panorama_conjuntura` | Consultores, analistas, economistas de banco | Última leitura, tendência e leitura econômica de um tema |
| `preparar_dados_pesquisa` | Pesquisadores, pós-graduandos | Séries com quebras, revisões e parágrafo de fonte para o artigo |
| `explicar_indicador` | Estudantes, professores | O que o indicador mede, como ler e um exemplo real |
| `acompanhar_credito` | Bancos, analistas de crédito | Saldo, taxa e inadimplência comparados à Selic |
| `boletim_do_dia` | Educadores financeiros, assessores, criadores de conteúdo | Selic, CDI, IPCA, dólar, juro real e próximos eventos |
| `simular_investimento` | Assessores, planejadores, investidores | Rendimento bruto e líquido de produtos de renda fixa no histórico |
| `explicar_para_investidor` | Educadores financeiros | Um conceito de investimento com exemplo calculado |

Todos os roteiros repetem as mesmas regras: nenhum número de memória, nenhuma conta feita pelo modelo, avisos repassados e fonte citada.

---

## Pesquisadores e pós-graduandos

**O que fazem:** montam séries longas para modelos (curva de Phillips, regra de Taylor, VAR), deflacionam valores, trocam periodicidade e precisam que outra pessoa consiga reproduzir o resultado.

**A dor:** quebras de série (o IPCA mudou de ponderação, o IBC-Br mudou de base) e revisões. O SGS mostra só a versão atual de cada valor, sem as versões anteriores; quem estuda dados em tempo real precisa montar essas safras à mão, como fez o próprio Banco Central no [Working Paper 203](https://www.bcb.gov.br/pec/wps/port/wps203.pdf).

**Pergunta real:** "Preciso do IPCA mensal e da meta Selic de 2010 a 2024 para estimar uma regra de Taylor. Há quebra de série no período?"

**Ferramentas:** prompt `preparar_dados_pesquisa` → `descrever_serie` (notas e status da revisão) → `obter_serie` para 433 e 432.

**Por que usar:** o período passa de 10 anos e o servidor junta as janelas; a resposta avisa quando o período atravessa uma quebra; a data da consulta fica registrada para quem for reproduzir.

**Exemplo de resposta:**

> Reuni duas séries mensais de jan/2010 a dez/2024 (‹n› observações cada). Atenção: o IPCA passou a usar nova estrutura de ponderação em jan/2020, dentro do seu período; veja a ficha da série. Os valores da Selic meta não são revisados; os do IPCA também não.
>
> Fonte: IBGE, via Banco Central do Brasil, SGS, série 433 (IPCA, variação mensal). Banco Central do Brasil, SGS, série 432 (meta Selic). Consultado em ‹dd/mm/aaaa›. Licença ODbL.

**Também ajuda:** `comparar_series` alinha séries de periodicidades diferentes, e `media_mensal` e `fim_de_mes` levam séries diárias para mensal.

**Ainda falta:** conversão de mensal para trimestral ou anual e histórico de versões. Os dois estão no backlog.

## Consultores e analistas de mercado

**O que fazem:** relatórios semanais e mensais de conjuntura para clientes; acompanham inflação, juros, crédito e atividade; comparam a Selic com a inflação e com as expectativas do Focus.

**A dor:** montar o mesmo painel toda semana, confundir meta Selic, Selic efetiva e CDI, e calcular juro real por subtração em vez da fórmula de Fisher.

**Pergunta real:** "Como está a inflação nos últimos 12 meses e qual núcleo devo acompanhar?"

**Ferramentas:** prompt `panorama_conjuntura` → `buscar_serie("inflação")` → `obter_serie` com `acumulado_12_meses` nas séries 433 e 4466.

**Por que usar:** o acumulado em 12 meses sai de juros compostos testados contra a série oficial 13522; a resposta aponta a série oficial equivalente para citar e separa o dado da interpretação.

**Exemplo de resposta:**

> O IPCA acumulado em 12 meses até ‹mês/ano› foi de ‹valor›%. O núcleo por médias aparadas acumulou ‹valor›% no mesmo período. Para citar o IPCA em 12 meses, prefira a série oficial 13522.
>
> Fonte: IBGE, via Banco Central do Brasil, SGS, séries 433 e 4466. Consultado em ‹dd/mm/aaaa›. Licença ODbL.

**Também ajuda:** `resumir_serie` dá última leitura, acumulado em 12 meses, máxima, mínima e uma frase pronta; o juro real sai por Fisher com `obter_serie(4390, transformacao="juro_real_12_meses")`, nunca por subtração.

**Ainda falta:** juro real ex-ante com o Focus e calendário de divulgação (exige fonte nova e ADR).

## Educadores financeiros, assessores e investidores pessoa física

**O que fazem:** escolas de investimento como a AUVP publicam conteúdo diário de mercado e ensinam o investidor pessoa física a escolher renda fixa; assessores e planejadores comparam produtos para clientes.

**A dor:** a pergunta número um é "quanto rende de verdade?". A resposta exige a taxa oficial de cada dia (CDI, Selic), a inflação do período, o IR regressivo pelo prazo, o IOF dos primeiros 30 dias e as isenções de LCI, LCA e poupança. A IA costuma errar em pelo menos um desses passos, e a data da próxima reunião do Copom costuma vir de memória.

**Pergunta real:** "Quanto R$ 10 mil num CDB a 100% do CDI renderam líquido em 2024? E numa LCI a 90% do CDI e na poupança?"

**Ferramentas:** prompt `simular_investimento` → `simular_renda_fixa(valor=10000, indexador="cdi", data_aplicacao=..., taxa=100)`, de novo com `isento_ir=true` e `taxa=90` para a LCI. A resposta já traz a comparação com a poupança e o ganho acima do IPCA. `taxa_equivalente` diz quanto uma LCI a 90% do CDI vale num CDB do mesmo prazo. Para o dia a dia, `boletim_do_dia` usa `painel_mercado` (meta Selic, Selic efetiva, CDI, IPCA, juro real ex-post e dólar numa chamada), `historico_copom` (decisões e ciclo atual) e `proximos_eventos` (agenda do Copom com fonte de cada data).

**Por que usar:** as taxas vêm do Banco Central dia a dia, as regras de tributação ficam num arquivo com a lei e a vigência, e toda simulação avisa que é cálculo com dado público, não recomendação. A simulação só olha para o passado; o futuro aparece como expectativa do Focus, separada.

**Atenção à tributação:** o pacote fiscal aprovado em 11/12/2026, ainda pendente de sanção, prevê IR de 5% para LCI/LCA emitidas a partir de 01/01/2027. Enquanto não vira lei, as respostas avisam disso e não aplicam a alíquota.

**Exemplo de resposta:**

> | Produto | Bruto | IR | Líquido | Acima do IPCA |
> | --- | --- | --- | --- | --- |
> | CDB 100% do CDI | R$ ‹valor› | R$ ‹valor› (‹alíquota›%) | R$ ‹valor› | ‹valor›% |
> | LCI 90% do CDI | R$ ‹valor› | isento | R$ ‹valor› | ‹valor›% |
> | Poupança | R$ ‹valor› | isento | R$ ‹valor› | ‹valor›% |
>
> Simulação com dados passados; o resultado real depende do emissor, da taxa contratada e de custos. Não é recomendação de investimento.
>
> Fonte: Banco Central do Brasil, SGS, séries 12 (CDI), 195 (poupança) e 433 (IPCA, produzido pelo IBGE). Consultado em ‹dd/mm/aaaa›. Licença ODbL.

**Com o Focus ligado** (`MCP_SGS_FOCUS=1`): `obter_focus_selic_copom` mostra o que o mercado espera para a próxima reunião, `obter_focus_inflacao_12_meses` a inflação esperada e `calcular_juro_real_ex_ante` o juro real esperado (aproximação, avisada na resposta). São expectativas de mercado, não dado oficial.

**Com o Tesouro Direto ligado** (`MCP_SGS_TESOURO=1`): `obter_tesouro_direto(titulo="Tesouro IPCA+")` traz a taxa e o preço de compra e venda de cada vencimento, do dado da manhã publicado no dia útil seguinte. Títulos: Tesouro Selic, Prefixado, Prefixado com Juros Semestrais, IPCA+, IPCA+ com Juros Semestrais, IGPM+ com Juros Semestrais, Renda+ e Educa+.

## Bancos: crédito, tesouraria e risco

**O que fazem:** acompanham saldo, concessões, taxa média, spread e inadimplência por pessoa física, jurídica e modalidade; usam CDI e Selic para precificar.

**A dor:** dezenas de séries de crédito com nomes quase iguais nas [estatísticas monetárias e de crédito](https://bcb.gov.br/content/estatisticas/hist_estatisticasmonetariascredito/202502_Texto_de_estatisticas_monetarias_e_de_credito.pdf) do BCB; escolher a errada é fácil.

**Pergunta real:** "A inadimplência total subiu nos últimos 12 meses? E a taxa média de juros do crédito?"

**Ferramentas:** prompt `acompanhar_credito` → `comparar_series([21082, 20714, 432])` ou `obter_serie` série a série.

**Por que usar:** o catálogo diz a unidade e o recorte de cada série; não há risco de pegar a série de pessoa física achando que é o total.

**Exemplo de resposta:**

> A inadimplência da carteira total estava em ‹valor›% em ‹mês/ano›, contra ‹valor›% doze meses antes. A taxa média das operações de crédito foi de ‹valor›% ao ano, com a meta Selic em ‹valor›%.
>
> Fonte: Banco Central do Brasil, SGS, séries 21082, 20714 e 432. Consultado em ‹dd/mm/aaaa›. Licença ODbL.

**Ainda falta:** spread, recortes por pessoa física e jurídica, concessões e TR. Propostos para o catálogo, com código conferido na API antes de entrar.

## Estudantes de graduação

**O que fazem:** TCC, listas de exercício, trabalhos de macroeconomia; aprendem o que é inflação acumulada, juro real e deflação.

**A dor:** não sabem o código da série nem a diferença entre taxa e nível; os pacotes que já existem (python-bcb, rbcb, GetBCBData) pedem que a pessoa programe.

**Pergunta real:** "Por que não posso somar o IPCA de cada mês para ter a inflação do ano?"

**Ferramentas:** prompt `explicar_indicador` → `descrever_serie(433)` → `obter_serie` com e sem `acumulado_no_periodo`.

**Por que usar:** a explicação vem junto do número real, e o cálculo composto é o mesmo que o professor vai cobrar.

**Exemplo de resposta:**

> O IPCA mensal é uma taxa: cada mês incide sobre os preços já reajustados. Por isso o acumulado é o produto de (1 + taxa) mês a mês, menos 1. Em ‹ano›, a soma simples das taxas daria ‹valor›%, mas o acumulado correto é ‹valor›% (calculado pelo servidor).
>
> Fonte: IBGE, via Banco Central do Brasil, SGS, série 433. Consultado em ‹dd/mm/aaaa›. Licença ODbL.

## Jornalistas e checadores

**O que fazem:** checam declarações de autoridades e escrevem frases como "a maior inflação desde ...".

**A dor:** o erro clássico é trocar o período ou somar taxas; as checagens de inflação do [Aos Fatos](https://www.aosfatos.org/noticias/lula-bolsonaro-contrariam-dados-inflacao-brasil/) mostram esse padrão.

**Pergunta real:** "Um candidato disse que a inflação acumulada no mandato anterior passou de 25%. Confere?"

**Ferramentas:** prompt `checar_afirmacao` → `obter_serie(433)` com `acumulado_no_periodo` entre as datas do mandato.

**Por que usar:** o acumulado entre duas datas quaisquer sai em uma chamada, e a citação fica pronta para a matéria.

**Exemplo de resposta:**

> Veredito: ‹correta / imprecisa / falsa›. O IPCA acumulado de ‹mês/ano› a ‹mês/ano› foi de ‹valor›%. Considerei o mandato de 1º de janeiro a 31 de dezembro; se a frase se refere a outro período, o número muda.
>
> Fonte: IBGE, via Banco Central do Brasil, SGS, série 433. Consultado em ‹dd/mm/aaaa›. Licença ODbL.

**Também ajuda:** `resumir_serie` responde "maior desde" e "menor desde" nos campos `ultimo_e_o_maior_desde` e `ultimo_e_o_menor_desde`.

## Cidadãos, advogados e contadores

**O que fazem:** reajustam aluguel, atualizam dívidas e indenizações, comparam poupança com CDI. Hoje usam a [Calculadora do Cidadão](https://www.gov.br/pt-br/apps/calculadora-do-cidadao) do BCB.

**Por que importa agora:** a [Lei 14.905/2024](https://www.planalto.gov.br/ccivil_03/_ato2023-2026/2024/Lei/L14905.htm) fez do IPCA o índice de correção quando o contrato não define outro e criou a Taxa Legal (Selic menos IPCA), que o BCB [divulga todo mês](https://agenciagov.ebc.com.br/noticias/202410/taxa-legal-e-divulgada-mensalmente-no-banco-central).

**Pergunta real:** "Meu aluguel de R$ 1.500 começou em janeiro de 2024 com reajuste pelo IGP-M. Quanto fica em janeiro de 2025?"

**Ferramentas:** prompt `corrigir_valor_por_indice` → `corrigir_valor(valor=1500, indice="igpm", data_inicial=...)`. Para escolher o índice, `comparar_series([433, 189, 188], transformacoes=["acumulado_12_meses"])` mostra IPCA, IGP-M e INPC lado a lado.

**Por que usar:** a conta vem do índice oficial mês a mês, e a resposta traz a regra, a fórmula e o fator. `corrigir_valor` inclui o mês inicial e o final, como a Calculadora do Cidadão; é aí que contratos e calculadoras costumam divergir.

**Exemplo de resposta:**

> Pelo IGP-M de ‹mês/ano› a ‹mês/ano› (‹n› meses), o fator acumulado é ‹valor› (variação de ‹valor›%). O aluguel passa de R$ 1.500,00 para R$ ‹valor›. Isto é uma referência: confira no contrato o índice, o mês-base e a regra de reajuste.
>
> Fonte: FGV, via Banco Central do Brasil, SGS, série 189. Consultado em ‹dd/mm/aaaa›. Licença ODbL.

**Ainda falta:** Taxa Legal, IPCA-E, TR e poupança (no backlog).

## Gestores públicos e quem trabalha com economia regional

**O que fazem:** planejamento estadual e municipal, conjuntura regional (Nordeste, por exemplo).

**Hoje:** o catálogo cobre só séries nacionais. Séries regionais (IBC-Br por região, crédito por UF) ficam para uma fase futura e entram por demanda revelada: se você precisa delas, registre com `reportar_lacuna` ou abra uma issue.

---

## Limites que valem para todos

- **Versões anteriores:** o SGS guarda só a versão atual. Para séries revisadas (PIB, IBC-Br, crédito), anote a data da consulta; ela está em toda resposta.
- **Revisão metodológica:** cada série mostra se foi conferida automaticamente ou revisada por um economista. Veja [docs/revisao](revisao/README.md).
- **Previsões não são dado oficial:** as expectativas do Focus (desligadas por padrão) são opinião de mercado, e a resposta diz isso.
- **Não é laudo:** correções e cálculos são referência, não parecer contábil ou jurídico.
