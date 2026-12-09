# Como publicar uma versão

> Nada foi publicado. Estes passos usam contas do mantenedor.

1. Conferir o portão da fase: para a 0.1.0, catálogo revisado e bateria com 100% de acerto usando a ferramenta.
2. No PyPI, criar o projeto `mcp-sgs` com **publicação confiável** (trusted publishing) apontando para este repositório e um workflow `publicar.yml`; ativar 2FA na conta.
3. Criar `publicar.yml` acionado por release, com `permissions: id-token: write`, build com `uv build` e a ação oficial `pypa/gh-action-pypi-publish` fixada por SHA.
4. Atualizar `CHANGELOG.md`, criar a tag `v0.1.0` e a release no GitHub.
5. Depois de publicado, trocar no README a instalação `git+https://...` por `uv tool install mcp-sgs`.
