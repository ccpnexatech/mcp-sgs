# Changelog

Formato: [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/). Versionamento semântico.

## [Não publicado]

## [0.1.0] - 2026-12-13

Release no GitHub, ainda sem publicação no PyPI. A revisão metodológica do catálogo e a bateria de perguntas, que são o portão da fase 1, continuam pendentes.

### Adicionado

- Fase 1: adaptador do SGS com paginação em janelas de 10 anos, retentativas e limite por minuto; cache local; transformações em `Decimal` (acumulado em 12 meses, acumulado no período, número-índice, variações, rebase, deflação); catálogo de 29 séries com revisão metodológica pendente; servidor MCP stdio com `buscar_serie`, `descrever_serie`, `obter_serie` e `reportar_lacuna`; referências oficiais nos testes; checagem diária contra a API; bateria de 30 perguntas.
- Fase 2: transporte Streamable HTTP com validação de Host e Origin, cota anônima por IP, Dockerfile e guia de implantação; governança.
- Fase 3 (desligada por padrão): expectativas Focus via Olinda; PTAX no catálogo.
- Fase 4 (desligada por padrão): tabelas do SIDRA.
- Etapa de CI que roda o `tdqs lint` (Tool Definition Quality Score) sobre todas as ferramentas e falha em qualquer aviso; descrições dos parâmetros `limite` e `codigo_serie`.
- `glama.json` registrando o mantenedor da listagem no Glama.
