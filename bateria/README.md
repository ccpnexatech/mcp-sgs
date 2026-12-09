# Bateria do portão da fase 1

30 perguntas reais sobre séries do catálogo. O portão da fase 1 exige **100% de acerto numérico com a ferramenta**. A mesma bateria, sem a ferramenta, mede o quanto os modelos erram de memória e quanto custa cada resposta correta.

## Como rodar

1. `uv run python -m mcp_sgs.bateria gabarito` baixa os valores esperados da API do SGS e grava `gabarito.json` com URLs e data da consulta. Precisa de rede para `api.bcb.gov.br`.
2. Faça cada pergunta de `perguntas.yaml` a cada modelo, com e sem o mcp-sgs conectado, numa conversa nova. Anote o número da resposta e o custo em `respostas.jsonl` (formato no topo de `src/mcp_sgs/bateria.py`).
3. `uv run python -m mcp_sgs.bateria avaliar respostas.jsonl` imprime, por modelo e modo, acertos, taxa de acerto e custo por resposta correta.

O passo 2 usa contas e chaves de API pagas, por isso não roda na CI.

## Regras

- O gabarito vem sempre de uma série oficial numa data; ninguém digita o valor esperado.
- Quando o gabarito usa uma transformação (ex.: IGP-M em 12 meses), o valor esperado sai da função testada do núcleo aplicada aos dados oficiais.
- Tolerância de 0,01 na unidade da série (0,5 para valores em milhões).
