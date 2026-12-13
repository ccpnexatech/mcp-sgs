# mcp-sgs

[![CI](https://github.com/ccpnexatech/mcp-sgs/actions/workflows/ci.yml/badge.svg)](https://github.com/ccpnexatech/mcp-sgs/actions/workflows/ci.yml)
[![Licença: Apache-2.0](https://img.shields.io/badge/licen%C3%A7a-Apache--2.0-blue.svg)](LICENSE)

Servidor [MCP](https://modelcontextprotocol.io) open source que dá a assistentes de IA acesso verificado às séries do **SGS** (Sistema Gerenciador de Séries Temporais) do Banco Central do Brasil.

> **Situação:** versão 0.1.1 no GitHub; a 0.2.0 está em preparação para a listagem no [Glama](https://glama.ai/mcp/servers). Treze ferramentas e nove prompts funcionam via stdio sem configuração; Focus, Tesouro Direto e SIDRA são opcionais e desligados por padrão; o modo HTTP está pronto para implantar, sem instância pública. Pendências: revisão metodológica assinada por economista, rodar a bateria do portão da fase 1 e hospedagem.

Pergunte em português, receba o número oficial com a fonte citada:

> **Você:** Qual foi o IPCA acumulado em 12 meses até dezembro de 2024?
>
> **Assistente com mcp-sgs:** ‹valor›% (série oficial 13522). Fonte: IBGE, via Banco Central do Brasil, SGS. Consultado em ‹data›. Licença ODbL.

O número vem da API do Banco Central na hora da pergunta, nunca da memória do modelo; a conta é feita em código testado; e toda resposta diz de onde veio o dado.

## Para quem é e o que resolve

| Você é | Uma pergunta típica | O que o mcp-sgs faz por você |
| --- | --- | --- |
| **Pesquisador** | "IPCA e meta Selic de 2010 a 2024 para uma regra de Taylor. Há quebra de série?" | Junta séries longas, avisa quebras e revisões, registra a data da consulta para reprodução |
| **Consultor ou analista** | "Como está a inflação em 12 meses e o núcleo?" | Acumulados testados contra a série oficial, panorama pronto, dado separado de interpretação |
| **Educador financeiro, assessor, investidor** | "Quanto R$ 10 mil num CDB a 100% do CDI renderam líquido em 2024, contra a poupança?" | Simulação com as taxas oficiais do período, IR e IOF, juro real e aviso de que não é recomendação |
| **Banco (crédito, tesouraria)** | "A inadimplência subiu em 12 meses? E a taxa média?" | Séries curadas com unidade e recorte claros, comparadas à Selic |
| **Estudante** | "Por que não posso somar o IPCA de cada mês?" | Explica o indicador com o dado real e o cálculo composto |
| **Jornalista ou checador** | "A inflação no mandato passou de 25%?" | Acumulado entre duas datas em uma chamada e citação pronta para a matéria |
| **Cidadão, advogado, contador** | "Quanto fica meu aluguel corrigido pelo IGP-M?" | Correção pelo índice oficial, dizendo quais meses entraram |

Cada caso, com a ferramenta usada e um exemplo de resposta, está no **[guia de casos de uso](docs/casos-de-uso.md)**.

## Por que não perguntar direto à IA

Quando um assistente responde números econômicos de memória, ele erra: mistura o primeiro valor divulgado com revisões, confunde períodos e "conhece" dados que ainda não saíram ([Total Recall?, Federal Reserve, 2025](https://www.federalreserve.gov/econres/feds/total-recall-evaluating-the-macroeconomic-knowledge-of-large-language-models.htm)). Também erra contas simples, como somar taxas mensais em vez de compô-las. O mcp-sgs tira essas duas tarefas do modelo.

## Prompts prontos

Roteiros por público, que aparecem no menu de prompts do seu cliente MCP:

| Prompt | Para quem |
| --- | --- |
| `checar_afirmacao` | Jornalistas, checadores, cidadãos |
| `corrigir_valor_por_indice` | Cidadãos, advogados, contadores |
| `panorama_conjuntura` | Consultores, analistas |
| `preparar_dados_pesquisa` | Pesquisadores |
| `explicar_indicador` | Estudantes, professores |
| `acompanhar_credito` | Bancos, analistas de crédito |
| `boletim_do_dia` | Educadores financeiros, assessores, criadores de conteúdo |
| `simular_investimento` | Assessores, planejadores, investidores |
| `explicar_para_investidor` | Educadores financeiros |

## Princípios

1. **Exatidão antes de tudo:** nenhum número vem da memória do modelo.
2. **Cálculo em código, não no modelo:** variação, acumulado em 12 meses, número-índice e deflação são funções testadas.
3. **Proveniência em toda resposta:** fonte, código da série, URL e data da consulta.
4. **Privacidade por padrão:** nada sai da sua máquina sem você ativar.
5. **Pouco e bem feito.**

## Ferramentas

Sempre ligadas, sem rede além de `api.bcb.gov.br`:

| Ferramenta | O que faz |
| --- | --- |
| `buscar_serie` | Termo em português → até 10 séries do catálogo |
| `descrever_serie` | Código → metadados (unidade, periodicidade, notas) |
| `obter_serie` | Código, datas e transformação opcional → valores com proveniência |
| `listar_transformacoes` | Todos os cálculos prontos, com fórmula e quando usar (ou só os que uma série aceita) |
| `comparar_series` | 2 a 5 séries no mesmo período, alinhadas por data (ex.: IPCA x IGP-M x INPC) |
| `resumir_serie` | Último valor, mínimo, máximo, média, 12 meses, "maior/menor desde" e frase pronta |
| `corrigir_valor` | Corrige R$ por IPCA, IPCA-15, INPC, IGP-M, IGP-DI, Selic, CDI ou poupança, com a regra de datas |
| `simular_renda_fixa` | Quanto rendeu de verdade (líquido de IR e IOF) um CDB, LCI/LCA, Tesouro Selic, prefixado, IPCA+ ou poupança, contra poupança e IPCA |
| `taxa_equivalente` | LCI/LCA a X% do CDI equivale a quanto num CDB, pelo IR do prazo |
| `painel_mercado` | Meta Selic, CDI, IPCA, juro real e dólar numa chamada, cada um com a própria data |
| `historico_copom` | Altas, cortes e manutenções do Copom, meta atual e ciclo, da série 432 |
| `proximos_eventos` | Próximas reuniões do Copom (agenda curada com fonte), sem chute |
| `reportar_lacuna` | Registro local e opcional do que faltou ou deu errado |

### Ferramentas opcionais

Ligadas por variável de ambiente, porque acessam outros domínios (cada um com ADR):

| Ferramenta | Variável | O que faz |
| --- | --- | --- |
| `obter_expectativas_focus` | `MCP_SGS_FOCUS=1` | Expectativas anuais do Focus (IPCA, IGP-M, PIB, Selic, câmbio) por data de coleta |
| `obter_focus_inflacao_12_meses` | `MCP_SGS_FOCUS=1` | Inflação esperada para os próximos 12 meses (IPCA ou IGP-M) |
| `obter_focus_selic_copom` | `MCP_SGS_FOCUS=1` | Selic esperada por reunião do Copom e trajetória da última coleta |
| `calcular_juro_real_ex_ante` | `MCP_SGS_FOCUS=1` | Juro real esperado: meta Selic contra o IPCA 12 meses do Focus, por Fisher |
| `obter_tesouro_direto` | `MCP_SGS_TESOURO=1` | Taxas e preços de compra e venda de cada título e vencimento do Tesouro Direto |
| `obter_tabela_sidra` | `MCP_SGS_SIDRA=1` | Uma variável de uma tabela do SIDRA (IBGE), nível Brasil |

Expectativas do Focus são opinião de mercado, não dado oficial, e toda resposta diz isso. Simulações, painel e Tesouro Direto avisam que não são recomendação de investimento.

Para ligar tudo no Claude Desktop:

```json
{
  "mcpServers": {
    "sgs": {
      "command": "mcp-sgs",
      "env": { "MCP_SGS_FOCUS": "1", "MCP_SGS_TESOURO": "1" }
    }
  }
}
```

## Instalação e uso

Requer Python 3.12+ e [uv](https://docs.astral.sh/uv/). Enquanto não há versão no PyPI, instale a partir do repositório:

```bash
uv tool install git+https://github.com/ccpnexatech/mcp-sgs
mcp-sgs --version
```

Configuração no Claude Desktop (`claude_desktop_config.json`) ou em outro cliente MCP via stdio:

```json
{
  "mcpServers": {
    "sgs": {
      "command": "mcp-sgs",
      "env": { "MCP_SGS_LACUNAS": "0" }
    }
  }
}
```

Variáveis de ambiente:

| Variável | Padrão | O que faz |
| --- | --- | --- |
| `MCP_SGS_CACHE` | pasta de cache do sistema | Onde o cache local é gravado |
| `MCP_SGS_LACUNAS` | `0` | `1` ativa o registro local de lacunas (`lacunas.jsonl` na pasta de cache) |
| `MCP_SGS_FOCUS` | `0` | `1` registra `obter_expectativas_focus`, `obter_focus_inflacao_12_meses`, `obter_focus_selic_copom` e `calcular_juro_real_ex_ante` (fase 3, acessa `olinda.bcb.gov.br`, ADRs 0008 e 0015) |
| `MCP_SGS_TESOURO` | `0` | `1` registra `obter_tesouro_direto` (taxas e preços do Tesouro Direto, acessa `www.tesourotransparente.gov.br`, ADR 0016) |
| `MCP_SGS_SIDRA` | `0` | `1` registra `obter_tabela_sidra` (fase 4, acessa `apisidra.ibge.gov.br`) |

### Modo HTTP (conector remoto, fase 2)

```bash
mcp-sgs --transporte http --host 127.0.0.1 --porta 8000   # endpoint em /mcp
```

Valida `Host` e `Origin`, aplica cota anônima por IP e não grava relatos. Configuração e implantação em [docs/implantacao.md](docs/implantacao.md); decisões no ADR 0007. **Ainda não há instância pública.**

### Revisão metodológica

Cada série tem uma ficha metodológica (documentação oficial, quebras de série, se a fonte revisa valores, divulgação, usos legais) e um nível de revisão visível em toda resposta: `pendente`, `verificada_automaticamente` (checagens em código contra a API real) ou `revisada` (assinada por um economista). Quando o período pedido atravessa uma quebra de série, a resposta avisa. Situação de cada série e como revisar: [docs/revisao/](docs/revisao/README.md).

### Transformações

| Nome | Para séries | O que calcula |
| --- | --- | --- |
| `acumulado_12_meses` | taxa mensal | Juros compostos dos últimos 12 meses |
| `acumulado_no_periodo` | taxa | Acumulado do início do período até cada data |
| `numero_indice` | taxa | Índice encadeado, primeira data = 100 |
| `variacao_percentual` | nível | Variação contra o período anterior |
| `variacao_12_meses` | nível mensal | Variação contra o mesmo mês do ano anterior |
| `rebasear` | nível | Primeira data = 100 |
| `deflacionar` | nível mensal | A preços do mês-base, pelo IPCA (433) ou outra taxa mensal do catálogo |
| `media_movel_3_meses`, `media_movel_12_meses` | taxa ou nível mensal | Média dos últimos 3 ou 12 meses |
| `anualizar` | taxa diária ou mensal | Taxa ao ano por juros compostos (252 dias úteis ou 12 meses) |
| `media_mensal`, `fim_de_mes` | série diária (nível ou outro) | Média do mês ou último valor do mês |
| `acumulado_mensal` | taxa diária | Selic ou CDI composto no mês |
| `juro_real`, `juro_real_12_meses` | taxa mensal de juros | Juro real ex-post pela equação de Fisher contra o IPCA (ou outra inflação) |

Todas usam `Decimal` e arredondam para 4 casas só no fim. Quando existe série oficial com o mesmo cálculo (ex.: IPCA acumulado em 12 meses, série 13522), a resposta avisa.

## Roadmap

| Fase | Entrega | Portão para avançar |
| --- | --- | --- |
| 0 | Fundação | Carta aprovada e decisões fechadas |
| 1 | MVP local (stdio) | 100% de acerto numérico na bateria de perguntas |
| 2 | Comunidade e conector remoto anônimo | Contribuições externas aprovadas sem quebrar testes |
| 3 | Focus, PTAX e Tesouro Direto (já construídos, desligados por padrão) | Demanda validada |
| 4 | SIDRA (construído, desligado), CAGED e planos de acesso | Demanda revelada |

## Estrutura

```
src/mcp_sgs/
  servidor.py       registro das ferramentas MCP
  prompts.py        prompts prontos por público
  transporte/       stdio (fase 1), HTTP e cota (fase 2)
  nucleo/           fonte, transformações, catálogo, cache, lacunas
  fontes/           adaptadores (sgs.py; focus.py, sidra.py e tesouro.py opcionais)
catalogo/sgs.yaml   catálogo curado, revisado por economistas
catalogo/agenda.yaml agenda do Copom com fonte por data
catalogo/tributacao.yaml  IR e IOF da renda fixa, com lei e vigência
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

[Casos de uso](docs/casos-de-uso.md) · [Contribuição](CONTRIBUTING.md) · [Governança](GOVERNANCE.md) · [Segurança](SECURITY.md) · [Privacidade](PRIVACY.md) · [Código de conduta](CODE_OF_CONDUCT.md) · [Decisões](docs/decisoes/)
