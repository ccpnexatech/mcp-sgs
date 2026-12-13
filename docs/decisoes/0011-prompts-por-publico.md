# 0011. Prompts MCP prontos por público

- Status: proposta
- Data: 2026-12-13

## Contexto

O mcp-sgs tinha só ferramentas. Quem chega ao servidor precisa saber o que perguntar e em que ordem chamar as ferramentas, e cada público (pesquisador, analista, banco, estudante, jornalista, cidadão) tem um fluxo diferente. A pesquisa de públicos (docs/casos-de-uso.md) mostrou que as tarefas mais comuns se repetem: checar uma afirmação, corrigir um valor, montar um panorama, preparar dados para pesquisa, explicar um indicador e acompanhar crédito.

## Decisão

- Registrar seis **prompts MCP** (primitiva `prompts` do protocolo), em `src/mcp_sgs/prompts.py`, separados do registro das ferramentas: `checar_afirmacao`, `corrigir_valor_por_indice`, `panorama_conjuntura`, `preparar_dados_pesquisa`, `explicar_indicador`, `acompanhar_credito`.
- Cada prompt é um roteiro em passos que termina com as mesmas regras: nenhum número de memória, nenhuma conta feita pelo modelo, avisos repassados, fonte citada com `como_citar`, lacuna registrada quando faltar algo.
- Os roteiros citam as ferramentas da fase 1 e mandam **preferir uma ferramenta dedicada quando o servidor a oferecer** (correção de valores, resumo, juro real), para não quebrar quando novas ferramentas entrarem.
- Os prompts não acessam rede nem dados; só devolvem texto. Nomes e textos em português (ADR 0006).

## Alternativas

- Só documentar os casos de uso no README: o usuário teria de copiar e colar o roteiro; o prompt aparece direto no menu do cliente.
- Um prompt genérico com o público como argumento: mais curto, mas o menu do cliente não mostraria para quem cada roteiro serve.

## Consequências

- Os textos dos prompts são revisados pelo mantenedor, como as descrições das ferramentas (regra de segurança da carta).
- Renomear um prompt quebra atalhos de usuários: tratar como mudança de versão maior.
- Quando entrarem ferramentas novas, revisar os roteiros para citá-las pelo nome.
