# 0006. Ferramentas MCP, idioma e formato da resposta

- Status: proposta
- Data: 2026-12-09

## Contexto

A carta define as quatro ferramentas da fase 1 e deixa em aberto o idioma das ferramentas. Também faltava decidir o formato dos valores e o que fazer quando a transformação não se aplica.

## Decisão

- **Nomes, parâmetros, descrições e mensagens em português**, como na carta (`buscar_serie`, `descrever_serie`, `obter_serie`, `reportar_lacuna`). O público é brasileiro e os modelos atuais lidam bem com descrições em português.
- **Resposta sempre estruturada** (`structuredContent` com esquema de saída), com `observacoes`, `proveniencia` (uma entrada por série consultada), `avisos` e `como_citar`.
- **Valores como texto decimal exato** (`"0.42"`), não número de ponto flutuante, para não introduzir erro de representação.
- **Período padrão**: últimos 12 meses (30 dias em séries diárias, 10 anos em séries anuais); a data final nunca passa de hoje.
- **Limite de 5.000 observações por resposta**, para proteger o contexto do modelo e o custo por resposta.
- **Erros previstos** (período inválido, transformação incompatível, falha da fonte) viram mensagem legível para o modelo, sem rastreamento.
- `reportar_lacuna` existe sempre, mas só grava com `MCP_SGS_LACUNAS=1`; desligada, diz ao modelo como o usuário ativa.

## Alternativas

- Nomes em inglês: favoreceriam a descoberta global, mas o diferencial do projeto é a curadoria brasileira.
- Valores como número JSON: mais práticos para gráficos, com risco de representação binária (0,1 + 0,2).

## Consequências

- Clientes que querem número precisam converter o texto; a conversão é explícita.
- Mudar nomes de ferramentas depois quebra configurações de usuários: exige versão maior.
