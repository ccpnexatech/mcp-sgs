# mcp-sgs

[![CI](https://github.com/ccpnexatech/mcp-sgs/actions/workflows/ci.yml/badge.svg)](https://github.com/ccpnexatech/mcp-sgs/actions/workflows/ci.yml)
[![Licença: Apache-2.0](https://img.shields.io/badge/licen%C3%A7a-Apache--2.0-blue.svg)](LICENSE)

Servidor [MCP](https://modelcontextprotocol.io) open source que dá a assistentes de IA acesso verificado às séries do **SGS** (Sistema Gerenciador de Séries Temporais) do Banco Central do Brasil.

> **Situação:** fase 0 (fundação). Este repositório tem só o esqueleto do projeto. Nenhuma ferramenta funciona ainda.

## Por que existe

Quando um assistente de IA responde números econômicos de memória, ele erra: mistura o primeiro valor divulgado com revisões, confunde períodos e "conhece" dados que ainda não saíram. O mcp-sgs resolve isso buscando o dado na fonte oficial, fazendo os cálculos em código testado e citando a fonte em toda resposta.

## Princípios

1. **Exatidão antes de tudo:** nenhum número vem da memória do modelo.
2. **Cálculo em código, não no modelo:** variação, acumulado em 12 meses, número-índice e deflação são funções testadas.
3. **Proveniência em toda resposta:** fonte, código da série, URL e data da consulta.
4. **Privacidade por padrão:** nada sai da sua máquina sem você ativar.
5. **Pouco e bem feito.**

## Ferramentas previstas (fase 1)

| Ferramenta | O que faz |
| --- | --- |
| `buscar_serie` | Termo em português → até 10 séries do catálogo |
| `descrever_serie` | Código → metadados (unidade, periodicidade, notas) |
| `obter_serie` | Código, datas e transformação opcional → valores com proveniência |
| `reportar_lacuna` | Registro local e opcional do que faltou ou deu errado |

## Roadmap

| Fase | Entrega | Portão para avançar |
| --- | --- | --- |
| 0 | Fundação | Carta aprovada e decisões fechadas |
| 1 | MVP local (stdio) | 100% de acerto numérico na bateria de perguntas |
| 2 | Comunidade e conector remoto anônimo | Contribuições externas aprovadas sem quebrar testes |
| 3 | Focus e PTAX | Demanda validada |
| 4 | SIDRA, CAGED e planos de acesso | Demanda revelada |

## Estrutura

```
src/mcp_sgs/
  servidor.py       registro das ferramentas MCP
  transporte/       stdio (fase 1), HTTP e cota (fase 2)
  nucleo/           fonte, transformações, catálogo, cache, lacunas
  fontes/           adaptadores (sgs.py)
catalogo/sgs.yaml   catálogo curado, revisado por economistas
testes/             testes sem rede; testes/referencias/ guarda valores oficiais
docs/decisoes/      ADRs
```

## Desenvolvimento

Requer Python 3.12+ e [uv](https://docs.astral.sh/uv/).

```bash
uv sync                 # instala as dependências do lockfile
uv run ruff check       # lint
uv run ruff format      # formatação
uv run mypy             # tipagem estrita
uv run pytest           # testes
```

Veja [CONTRIBUTING.md](CONTRIBUTING.md) antes de abrir um PR.

## Licenças

- **Código:** [Apache-2.0](LICENSE).
- **Dados do SGS:** pertencem ao Banco Central do Brasil e seguem a licença [ODbL](https://opendatacommons.org/licenses/odbl/) (atribuição e mesma licença). O mcp-sgs não redistribui bases; cada resposta cita a fonte.

Este projeto não tem vínculo com o Banco Central do Brasil.

## Documentos

[Contribuição](CONTRIBUTING.md) · [Segurança](SECURITY.md) · [Privacidade](PRIVACY.md) · [Código de conduta](CODE_OF_CONDUCT.md) · [Decisões](docs/decisoes/)
