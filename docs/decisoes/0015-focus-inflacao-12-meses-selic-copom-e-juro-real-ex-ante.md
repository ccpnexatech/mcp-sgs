# 0015. Focus: inflação 12 meses, Selic por reunião do Copom e juro real ex-ante

- Status: proposta
- Data: 2026-12-13

## Contexto

O diagnóstico para o público de investimentos (escolas de educação financeira, assessores, analistas) mostrou que as perguntas mais frequentes depois de "quanto rende de verdade" são "quanto está o juro real" e "o que o mercado espera do próximo Copom". O ADR 0008 ligou só as expectativas anuais do Focus. O juro real que o mercado discute é o ex-ante, que precisa da inflação esperada para os 12 meses seguintes, e a pergunta sobre o Copom precisa da Selic esperada por reunião. Os dois recursos existem na mesma API Olinda que o ADR 0008 já aprovou.

O portão da fase 3 (demanda validada) ainda não foi cumprido. O mantenedor aprovou em 13/12/2026 o escopo completo do diagnóstico, que antecipa este passo.

## Decisão

- **Mesmo domínio, sem host novo**: `olinda.bcb.gov.br`, recursos `ExpectativasMercadoInflacao12Meses` e `ExpectativasMercadoSelic` do serviço `Expectativas/v1`. Licença ODbL, a mesma do Portal de Dados Abertos do BCB.
- **Desligado por padrão**, como o ADR 0008: as três ferramentas novas só existem com `MCP_SGS_FOCUS=1`.
  - `obter_focus_inflacao_12_meses(indicador, data_inicial?, data_final?)`: IPCA ou IGP-M, série suavizada (`Suavizada = 'S'`), `baseCalculo = 0`. Padrão: últimos 30 dias de coleta.
  - `obter_focus_selic_copom(data_final, reuniao?, data_inicial?)`: meta Selic esperada por reunião (`R1/2027` etc.) e a trajetória na coleta mais recente, em ordem cronológica. Padrão: últimos 14 dias.
  - `calcular_juro_real_ex_ante(data)`: meta Selic vigente (SGS 432) contra a mediana do Focus para o IPCA 12 meses, pela equação de Fisher, com duas casas e as duas fontes citadas.
- **Filtro OData fechado**: indicador numa lista (`IPCA`, `IGP-M`) e reunião validada por expressão regular (`^R[1-8]/(19|20)\d{2}$`), na ferramenta e no adaptador. Nenhum texto livre do usuário entra no filtro.
- **Juro real ex-ante como aproximação declarada**: a taxa nominal é a meta Selic vigente na data, não o swap DI de 360 dias que o mercado costuma usar. A resposta diz isso, diz que a inflação é expectativa de mercado e diz que o cálculo é Fisher, não subtração.
- **Toda resposta do Focus** continua avisando que é expectativa de mercado, não o valor oficial do indicador.
- A checagem diária passa a conferir também os dois recursos novos.

## Alternativas

- **Swap DI 360 como taxa nominal**: é o padrão de mercado, mas a série vem da B3 (domínio novo e termos de uso próprios). Fica para quando houver relato pedindo e licença conferida.
- **Selic esperada pela média do Focus anual**: responde ao fim do ano, não à próxima reunião, que é a pergunta real.
- **Top 5 e expectativas mensais**: o diagnóstico os põe em prioridade menor; ficam no backlog da fase 3.
- **Ligar o Focus por padrão**: aumentaria a superfície de rede de todos os usuários sem demanda revelada.

## Consequências

- O formato dos dois recursos foi escrito a partir da documentação do Portal de Dados Abertos (campos `Indicador`, `Data`, `Suavizada`, `Reuniao`, `Media`, `Mediana`, `Minimo`, `Maximo`, `numeroRespondentes`, `baseCalculo`), sem acesso à API no ambiente de desenvolvimento. A primeira execução da checagem diária confirma; se falhar, o adaptador precisa de ajuste antes de anunciar as ferramentas.
- `painel_mercado` (ADR 0014) pode ganhar o juro real ex-ante quando o Focus estiver ligado, num PR posterior.
- A agenda curada do Copom (`proximos_eventos`) pode cruzar a data da próxima reunião com o rótulo `R<n>/<ano>` mais tarde.
