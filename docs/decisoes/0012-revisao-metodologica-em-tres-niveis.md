# 0012. Revisão metodológica em três níveis, com ficha por série

- Status: proposta
- Data: 2026-12-13

## Contexto

Todas as 29 séries do catálogo saíam com o mesmo aviso genérico ("revisão metodológica pendente"). Para quem pesquisa, o aviso não dizia o que foi conferido, o que faltava nem se o problema era sério, e não havia caminho para resolvê-lo. A revisão em si exige julgamento humano: nenhum código decide se uma nota metodológica está correta.

## Decisão

1. **Ficha metodológica no catálogo** (`metodologia` em `catalogo/sgs.yaml`): documentação oficial, se a fonte revisa valores já publicados, quebras de série com data e fonte, divulgação, série antecessora ou sucessora, usos legais e o mesmo dado em outras fontes. Toda afirmação traz uma URL `https` oficial; campo ausente quer dizer "ainda não levantado", nunca "não existe".
2. **Três níveis**, calculados em `mcp_sgs.nucleo.revisao`:
   - `pendente`: sem verificação automática válida e sem revisão humana.
   - `verificada_automaticamente`: as checagens em código contra a API real passaram nos últimos 120 dias (código responde, datas batem com a periodicidade, série atualizada, sem datas vazias, quebras dentro da série, valores de referência iguais aos oficiais quando existem).
   - `revisada`: um revisor humano conferiu e assinou (`revisao: {status: revisada, por, em}`), num PR. O catálogo recusa `revisada` sem nome, data e ficha completa.
3. **Verificação automática fora dos testes**: `scripts/verificar_catalogo.py`, no workflow "Verificação do catálogo" (manual e mensal), grava `catalogo/verificacao.json` e as fichas, e empurra para a branch `automacao/verificacao-catalogo`. O resultado só chega à main por PR.
4. **Fichas geradas** em `docs/revisao/fichas/<codigo>.md` e painel em `docs/revisao/painel.md`, com checklist para o revisor. Um teste falha se estiverem desatualizadas.
5. **Avisos específicos** em toda resposta: nível da revisão e o que falta, quebra de série quando o período pedido atravessa a data, e aviso de série revisável (o SGS guarda só a versão atual, sem safras). A citação nomeia o produtor original (ex.: "IBGE, via Banco Central do Brasil, SGS").

## Alternativas

- Manter `pendente | revisada`: simples, mas continua sem distinguir "nada conferido" de "estrutura conferida em código".
- Rodar a verificação contra a API em todo `obter_serie`: dobraria as chamadas ao BCB e misturaria checagem de catálogo com consulta de dados.
- Deixar o workflow abrir o PR sozinho: exigiria `pull-requests: write` e a opção de Actions criar PRs; empurrar para uma branch dá o mesmo resultado com menos permissão.

## Consequências

- O workflow de verificação tem `contents: write`. Ele não roda em `pull_request`, então o token nunca chega a código de fork, e só escreve na branch `automacao/verificacao-catalogo`.
- `verificada_automaticamente` não significa revisada: o aviso diz explicitamente que falta a revisão humana de unidade e notas.
- `MetadadosSerie.revisao_metodologica` ganha o valor `verificada_automaticamente`; clientes que comparavam só com `pendente`/`revisada` precisam tratar o novo valor.
