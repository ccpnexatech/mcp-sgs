# 0004. Adaptador do SGS e cache local

- Status: proposta
- Data: 2026-12-09

## Contexto

A fase 1 consulta uma única fonte, a API de dados do SGS. A API limita cada consulta por período a 10 anos (desde 26/03/2025). A carta exige exatidão, saída de rede restrita a `https://api.bcb.gov.br`, timeout de 30 s, até 3 tentativas, limite por minuto e cache atrás de uma interface.

## Decisão

- **Cliente HTTP da biblioteca padrão (`urllib`)**, atrás do protocolo `ClienteHttp`. Zero dependência a mais; testes usam um cliente falso, sem rede. O cliente recusa qualquer URL que não seja `https://api.bcb.gov.br` e não segue redirecionamentos.
- **Paginação por janelas de até 10 anos** (`janelas()`), juntando e ordenando o resultado e eliminando datas repetidas.
- **Valores como `Decimal`**, lidos do texto da API, nunca `float`. Formato inesperado gera erro explícito em vez de resposta parcial.
- **HTTP 404 = sem valores no período** (comportamento observado da API). Erros 429 e 5xx são repetidos até 3 vezes com espera exponencial; outros 4xx falham na hora.
- **Limite conservador de 30 requisições por minuto** por processo.
- **Cache em disco**, um JSON por consulta (código + período), com validade de 12 horas. A proveniência guarda a data real da consulta à fonte e marca `do_cache`. O nome do arquivo é montado só com números e datas, e a gravação é atômica e restrita à pasta de cache (`MCP_SGS_CACHE` ou a pasta de cache do sistema).

## Alternativas

- `httpx`: boa API, mas a fase 1 é síncrona e de baixo volume; a biblioteca padrão basta.
- Cache em SQLite: mais eficiente para muitas séries, mas desnecessário no volume da fase 1. A interface `Repositorio` permite trocar depois.
- Validade maior do cache: reduziria chamadas, mas aumenta o risco de servir valor desatualizado após revisão da série.

## Consequências

- A checagem diária contra a API real precisa confirmar o comportamento do 404 e o formato do JSON; se mudarem, o adaptador falha alto.
- Valores revisados pelo BCB podem levar até 12 horas para aparecer no cache local.
