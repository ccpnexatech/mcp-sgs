# 0008. Fase 3 antecipada: Focus (Olinda) e PTAX

- Status: proposta
- Data: 2026-12-09

## Contexto

O roadmap condiciona a fase 3 (Focus e PTAX) a demanda validada. Em 09/12/2026 o mantenedor pediu que todas as fases fossem construídas. O portão de demanda ainda não foi cumprido, então o código precisa existir sem mudar o comportamento padrão do produto.

## Decisão

- **PTAX pelo próprio SGS**: séries 1 (venda) e 10813 (compra) entram no catálogo com revisão pendente. Nenhum domínio novo; mesmas regras de exatidão e proveniência. Isso substitui, para o câmbio, a exclusão registrada no ADR 0005.
- **Focus pela API Olinda** (`https://olinda.bcb.gov.br`), **domínio novo aprovado por este ADR** e restrito ao adaptador `fontes/focus.py`, que usa um cliente HTTP só com esse host.
- **Desligado por padrão.** A ferramenta `obter_expectativas_focus` só é registrada com `MCP_SGS_FOCUS=1`.
- **Indicadores numa lista fechada** (IPCA, IGP-M, PIB Total, Selic, Câmbio): nenhum texto do usuário entra no filtro OData.
- Só **expectativas anuais**, `baseCalculo = 0` (respostas dos últimos 30 dias). Valores lidos como `Decimal`.
- Toda resposta avisa que expectativa de mercado não é dado oficial do indicador.
- A checagem diária confere o formato da resposta da Olinda.

## Alternativas

- Esperar o portão de demanda: respeita o roadmap, mas contraria o pedido explícito do mantenedor.
- Ligar o Focus por padrão: aumentaria a superfície de rede de todos os usuários sem demanda revelada.

## Consequências

- O formato da Olinda não pôde ser conferido do ambiente onde o código foi escrito (rede bloqueada). A primeira execução da checagem diária confirma; se falhar, o adaptador precisa de ajuste antes de ligar a flag.
- Expectativas mensais, Top 5 e outros indicadores ficam para quando houver relatos pedindo.
