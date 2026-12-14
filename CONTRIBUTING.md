# Como contribuir

Obrigado pelo interesse. As maiores ajudas agora são: revisar metodologicamente as séries do catálogo (todas estão com revisão pendente), relatar lacunas e rodar a bateria de perguntas (`bateria/README.md`). Veja também [GOVERNANCE.md](GOVERNANCE.md).

## Fluxo

1. Faça um fork e crie uma branch a partir de `main`.
2. Use [Conventional Commits](https://www.conventionalcommits.org/pt-br/) nos commits e no título do PR (`feat:`, `fix:`, `docs:`, `test:`, `refactor:`, `ci:`, `build:`, `chore:`).
3. Rode localmente: `uv run ruff check`, `uv run ruff format --check`, `uv run mypy` e `uv run pytest`.
4. Abra o PR. Ninguém dá push direto em `main`.

## O que um PR precisa para entrar

- CI verde, incluindo o `tdqs lint` das descrições das ferramentas (ADR 0010).
- Revisão metodológica, se mexer em `catalogo/` ou em notas metodológicas.
- ADR em `docs/decisoes/` para nova fonte, novo domínio de rede ou nova regra.
- Aprovação final do mantenedor.

## Regras de exatidão

- Nenhum valor de série é escrito à mão no código. Valores de referência ficam em `testes/referencias/`, com link da fonte oficial e data da consulta.
- Todo cálculo econômico é uma função pura, com teste contra valor oficial.
- Cenários de aceitação em Gherkin (português) ficam em `testes/aceitacao/funcionalidades/` e rodam no `uv run pytest` via pytest-bdd, falando com o servidor como um cliente MCP. Etiquetas: `@critico`, `@sgs-fora` (usa dados gravados, sem rede; `uv run pytest -m sgs_fora` roda só esses), `@pendente` (vira xfail) e `@defeito`. Cenário que diverge do comportamento atual entra em `DIVERGENCIAS` no `conftest.py`, com o motivo, até o mantenedor decidir; o teste não é ajustado em silêncio.
- Testes da CI não acessam a rede.

## Revisão metodológica do catálogo

Para marcar uma série como revisada, confira na página de metadados do SGS (link em `descrever_serie`) o nome, a unidade, a periodicidade e as notas, corrija o que for preciso em `catalogo/sgs.yaml` e troque para `revisao: {status: revisada, por: "Seu Nome"}`. Um PR por grupo de séries facilita a revisão.

## Dependências

Prefira poucas, mantidas e com licença compatível com Apache-2.0. Toda dependência nova entra pelo `uv add`, que atualiza o `uv.lock` com hashes.

## Papéis

- **Mantenedor:** merge e versões.
- **Revisor metodológico:** catálogo e notas.
- **Contribuidor:** issues e PRs via fork.
