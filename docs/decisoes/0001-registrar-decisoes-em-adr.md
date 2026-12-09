# 0001. Registrar decisões em ADR

- Status: aceita
- Data: 2026-12-09

## Contexto

A carta de fundação exige que toda decisão fique registrada, para que contribuidores e revisores entendam o porquê das escolhas.

## Decisão

Registrar decisões de arquitetura, fonte e regra como ADRs curtos em `docs/decisoes/`.

## Alternativas

- Decisões só em issues: se perdem com o tempo e não ficam versionadas com o código.
- Wiki do GitHub: fica fora da revisão de PR.

## Consequências

PRs que trazem nova fonte, novo domínio de rede ou nova regra precisam incluir um ADR.
