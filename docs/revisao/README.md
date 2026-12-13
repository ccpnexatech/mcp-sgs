# Revisão metodológica do catálogo

Quem cita um número precisa saber de onde ele vem, se a série mudou de metodologia no caminho e se o valor ainda pode ser revisado. Esta pasta torna isso verificável para cada série do catálogo.

- [painel.md](painel.md): situação de todas as séries.
- `fichas/<codigo>.md`: a ficha de cada série, com o que já foi conferido e o que falta.

## Os três níveis

| Nível | O que garante | Quem decide |
| --- | --- | --- |
| `pendente` | Nada além do que está no catálogo. | - |
| `verificada_automaticamente` | O código responde na API do SGS, as datas batem com a periodicidade declarada, a série está atualizada, não há datas vazias, as quebras registradas caem dentro da série e, quando há valores de referência em `testes/referencias/`, eles batem com a API. Vale por 120 dias. | Código (`scripts/verificar_catalogo.py`) |
| `revisada` | Um economista conferiu nome, unidade, notas, transformações e a ficha metodológica nas fontes oficiais, e assinou. | Revisor humano, num PR |

`verificada_automaticamente` **não** quer dizer revisada: ela pega erros de estrutura (código errado, periodicidade errada, série descontinuada), não erros de conteúdo.

## O que aparece para o usuário

Toda resposta de `obter_serie` repassa:

- o nível da revisão e, se pendente, o primeiro item que falta;
- **quebra de série**, quando o período pedido atravessa a data de uma quebra registrada (ex.: IPCA com os pesos da POF 2017-2018 desde jan/2020);
- **série revisável**, quando a fonte revisa valores já publicados: o SGS guarda só a versão atual, sem safras, então a data da consulta faz parte da citação.

`descrever_serie` devolve a ficha inteira (`metodologia`) e o detalhe da revisão (`revisao`: checagens, data da verificação, o que falta conferir).

## Como revisar uma série

1. Abra a ficha em `fichas/<codigo>.md` e os metadados oficiais (link no topo da ficha).
2. Confira cada item do checklist "Conferência humana" nas fontes oficiais.
3. Corrija o que precisar em `catalogo/sgs.yaml`, sempre com URL `https` oficial em `documentacao`, `quebras[].fonte` ou `usos_legais[].fonte`. Campo que você não conseguiu levantar fica ausente: ausente quer dizer "não levantado", nunca "não existe".
4. Quando a ficha estiver completa (documentação, revisável, levantamento de quebras com `quebras_levantadas: true` e divulgação), mude a revisão:

   ```yaml
   revisao: {status: revisada, por: "Seu Nome", em: 2026-12-20}
   ```

5. Rode `uv run python scripts/gerar_fichas.py` e `uv run pytest`, e abra o PR. O catálogo recusa `revisada` sem nome, data ou com a ficha incompleta.

Achou um erro mas não vai revisar a série inteira? Abra uma issue com o modelo "Revisão metodológica de série".

## Verificação automática

O workflow **Verificação do catálogo** (Actions, manual ou todo dia 3) roda `scripts/verificar_catalogo.py` contra a API real, grava `catalogo/verificacao.json`, regenera as fichas e empurra o resultado para a branch `automacao/verificacao-catalogo`. Abra um PR a partir dela e revise o diff antes do merge. Decisão registrada no ADR 0012.
