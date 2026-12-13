# 0013. Ferramentas de análise e correção de valores

- Status: proposta
- Data: 2026-12-13

## Contexto

Com só `obter_serie`, o assistente recebia a lista de valores e era tentado a fazer contas sozinho: juntar duas séries, achar o máximo, dizer "o maior desde", corrigir um valor pela inflação. É exatamente o erro que o projeto existe para evitar (princípio 2, cálculo em código). Os públicos levantados (cidadãos, advogados e contadores, jornalistas, analistas e pesquisadores) pedem essas operações com frequência, e o Glama sugeriu uma ferramenta de lote e uma de descoberta das transformações.

## Decisão

1. Quatro ferramentas novas, todas só leitura e montadas sobre `ServicoSeries.obter`, série a série, para herdar as regras de período, transformação, proveniência e os avisos de revisão metodológica (ADR 0012):
   - `listar_transformacoes`: nome, fórmula, quando usar, unidade e séries aceitas; com `codigo`, só o que a série aceita e a série oficial equivalente.
   - `comparar_series`: 2 a 5 séries, alinhadas por data (interseção ou união). Recusa periodicidades diferentes e manda agregar a diária em mensal antes; não converte sozinha.
   - `resumir_serie`: estatísticas do período, "maior/menor desde" (só dentro do período consultado) e uma frase pronta montada em código.
   - `corrigir_valor`: IPCA, IPCA-15, INPC, IGP-M e IGP-DI pela variação mensal; Selic e CDI pela taxa diária.
2. Regras de datas de `corrigir_valor`, escritas na própria resposta:
   - Índices de preços: entram todos os meses do mês inicial ao final, **os dois inclusive**, como na Calculadora do Cidadão do BCB ("inclui a taxa do mês inicial"; mesmo mês nas duas datas corrige por um mês).
   - Selic e CDI: entram os dias úteis `d` com `data_inicial <= d < data_final`, como uma aplicação feita na data inicial e resgatada na final. A Calculadora do Cidadão não publica a regra; a diferença possível é avisada.
   - Só a partir de 07/1994 (Plano Real), para não converter moedas antigas.
   - Fator em precisão total; valor arredondado para centavos (meio para cima) só no fim.
   - Mês ainda não publicado vira erro com o último mês disponível, nunca estimativa.
3. Transformações novas: médias móveis de 3 e 12 meses, `anualizar` (252 dias úteis ou 12 meses), agregações de diária para mensal (`media_mensal`, `fim_de_mes`, `acumulado_mensal`) e juro real ex-post (`juro_real`, `juro_real_12_meses`) pela equação de Fisher, nunca por subtração. Cada uma declara fórmula, "quando usar", periodicidades e temas aceitos; juro real só vale para séries do tema juros.
4. `corrigir_valor` recebe `valor` como número JSON e o converte com `Decimal(repr(valor))`, que devolve o decimal digitado (ex.: 1234.56) sem o ruído binário. Isso mantém o esquema simples (sem união número/texto) e o custo de chamada baixo no TDQS.

## Alternativas

- Usar números-índice do IBGE em `corrigir_valor`: bateria com a Calculadora em mais casos, mas o número-índice não está no catálogo; fica para quando a série entrar e for revisada.
- Converter periodicidades automaticamente em `comparar_series`: escolher média, fim de período ou acumulado é uma decisão metodológica; preferimos recusar e explicar.
- Juro real ex-ante (Selic meta contra a expectativa do Focus): depende da fase 3 ligada; vai para o backlog.

## Consequências

- O assistente tem ferramenta pronta para as perguntas mais comuns e não precisa calcular nada.
- `corrigir_valor` é referência, não cálculo judicial: o aviso cita IPCA-E, TR e Taxa Legal, que ainda não estão no catálogo.
- Backlog: conversão mensal para trimestral e anual, Taxa Legal (Lei 14.905/2024), IPCA-E, TR, poupança em `corrigir_valor`, juro real ex-ante com Focus.
