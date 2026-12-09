# 0003. Ferramentas de desenvolvimento e CI

- Status: proposta
- Data: 2026-12-09

## Contexto

A carta define Python 3.12+, tipagem estrita, ruff, pytest, dependências fixadas com hash e CI de forks sem segredos. Faltava escolher o gerenciador de pacotes e o formato da CI.

## Decisão

- **uv** com `uv.lock` versionado: o lockfile já traz hashes e a CI usa `uv sync --locked`.
- **hatchling** como backend de build, com layout `src/`.
- **ruff** (lint e formatação), **mypy** em modo estrito e **pytest**.
- **GitHub Actions** com permissão só de leitura, ações fixadas por SHA, matriz Python 3.12 e 3.13, e testes sem rede.
- **Dependabot** semanal para ações e dependências.

## Alternativas

- pip + pip-tools: também gera hashes, mas exige mais passos e é mais lento.
- Poetry: lockfile próprio, mais pesado e sem ganho claro para um projeto pequeno.

## Consequências

Contribuidores precisam instalar o uv. As dependências de execução (SDK oficial de MCP e Pydantic) entram junto com o primeiro código que as usa.
