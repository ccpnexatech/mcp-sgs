# 0016. Taxas e preços do Tesouro Direto pelo Tesouro Transparente

- Status: proposta
- Data: 2026-12-13

## Contexto

Para quem investe, a peça que mais falta é a taxa "de mercado" dos títulos públicos: quanto paga hoje o Tesouro IPCA+ 2035, ou o prefixado de 2029. O SGS não tem essas taxas. O diagnóstico do público de investimentos (escolas de educação financeira, assessores, analistas) pôs o Tesouro Direto como prioridade 3, condicionada a ADR de domínio novo e à conferência da licença. O mantenedor aprovou o escopo em 13/12/2026.

O Tesouro Nacional publica no Tesouro Transparente o conjunto "Taxas dos Títulos Ofertados pelo Tesouro Direto": um CSV com todo o histórico (tipo do título, vencimento, data base, taxas e preços unitários de compra e de venda da manhã), atualizado no primeiro dia útil depois do fechamento do mercado secundário.

**Licença conferida em 13/12/2026**: a página do conjunto declara a "Licença Aberta para Bases de Dados (ODbL) do Open Data Commons", a mesma do SGS e do Focus. Permite uso, redistribuição e obras derivadas com atribuição e mesma licença para a base derivada. Não impede o uso aqui.

## Decisão

- **Domínio novo aprovado por este ADR**: `https://www.tesourotransparente.gov.br`, restrito ao adaptador `fontes/tesouro.py`, que usa um cliente HTTP só com esse host e não segue redirecionamentos.
- **Desligado por padrão**: a ferramenta `obter_tesouro_direto(titulo, vencimento?, data_inicial?, data_final?)` só é registrada com `MCP_SGS_TESOURO=1`.
- **Uma URL fixa, sem texto do usuário**: o adaptador baixa o CSV inteiro e filtra em memória. Título numa lista fechada (Selic, Prefixado, Prefixado com Juros Semestrais, IPCA+, IPCA+ com Juros Semestrais, IGPM+ com Juros Semestrais, Renda+ Aposentadoria Extra, Educa+).
- **Cópia do arquivo na pasta de cache por 12 horas**, gravada de forma atômica. O limite de tamanho deste download é 64 MiB (o histórico inteiro), em vez dos 20 MiB das APIs JSON; timeout de 60 s, 3 tentativas, no máximo 5 downloads por minuto.
- **Valores em `Decimal`**, vírgula decimal convertida sem arredondar. Campo vazio vira `null` (título fora de oferta no dia), nunca estimativa.
- **Sem datas, a cotação mais recente** de cada vencimento; com período, no máximo 1000 linhas.
- **Toda resposta** cita a fonte e a licença, diz que é o dado da manhã publicado no dia útil seguinte (não a cotação em tempo real do site) e que é dado para cálculo, não recomendação.
- A checagem diária baixa o arquivo e confere colunas e frescor.

## Alternativas

- **API do site do Tesouro Direto** (`tesourodireto.com.br`): tem a cotação do dia, mas não é um serviço de dados abertos documentado, muda sem aviso e não declara licença. Rejeitada.
- **ANBIMA (taxas indicativas e curvas)**: é a referência de mercado, mas os termos de uso restringem redistribuição. Fora, salvo licença explícita no futuro.
- **API CKAN para filtrar no servidor**: o conjunto é um arquivo, não uma tabela consultável (DataStore); o download inteiro com cache é mais simples e previsível.

## Consequências

- O primeiro download pesa alguns megabytes; depois, só a cada 12 horas. O arquivo fica na pasta de cache, como o cache do SGS.
- O formato foi escrito a partir dos metadados oficiais (colunas `Tipo Titulo`, `Data Vencimento`, `Data Base`, `Taxa Compra Manha`, `Taxa Venda Manha`, `PU Compra Manha`, `PU Venda Manha`, `PU Base Manha`), sem acesso ao arquivo no ambiente de desenvolvimento. Dois riscos que a primeira checagem diária confirma: o link de download redirecionar para outro host (o cliente não segue redirecionamento, então falha com erro claro) e o tamanho real do arquivo.
- Com as taxas disponíveis, o simulador de renda fixa (ADR 0014) pode usar a taxa de compra de uma data como cenário explícito, num PR posterior.
