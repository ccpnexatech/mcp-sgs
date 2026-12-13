# 0014. Tributação da renda fixa como dado e simulador histórico

- Status: proposta
- Data: 2026-12-13

## Contexto

A pergunta mais comum de quem investe é "quanto rende de verdade?": rendimento líquido de IR e IOF, comparado com a poupança e com a inflação. O modelo erra essas contas com frequência (faixa de IR pelo prazo, IOF antes de 30 dias, isenção de LCI/LCA). As regras mudam por lei: a MP 1.303/2025 caducou, e em 11/12/2026 o Congresso aprovou, pendente de sanção, IR de 5% para LCI e LCA emitidas a partir de 2027.

## Decisão

1. As regras ficam em `catalogo/tributacao.yaml`, com lei de origem, link do Planalto e data de vigência: IR regressivo (Lei 11.033/2004, art. 1º), IOF regressivo (Decreto 6.306/2007, anexo), isenções de PF (LCI/LCA, Lei 11.033/2004, art. 3º; poupança, Lei 8.981/1995, art. 68). Propostas que ainda não valem entram em `pendencias` e só aparecem em aviso. O arquivo tem revisão como o catálogo e nasce `pendente`.
2. `simular_renda_fixa` só simula o **passado** (resgate até hoje), com dados do SGS: CDI (12) e Selic (11) diários, IPCA (433) e poupança (195). Convenções escritas na resposta:
   - Pós-fixado: fator diário `1 + p x r_d` em cada dia útil `d` com aplicação <= d < resgate.
   - Prefixado: `(1 + i)^(du/252)`, com os dias úteis contados pelas datas publicadas do CDI.
   - IPCA+: IPCA pró-rata por dias corridos de cada mês, só com IPCA já divulgado (mês faltando vira erro, nunca projeção).
   - Poupança: encadeia a rentabilidade oficial de cada aniversário; depósitos nos dias 29 a 31 fazem aniversário no dia 1.
   - IOF sobre o rendimento antes de 30 dias; IR sobre o rendimento menos o IOF; centavos só no fim.
3. `taxa_equivalente` converte entre isento e tributado pelo IR do prazo: em % do CDI pela aproximação de mercado `taxa / (1 - IR)`; em % a.a., gross-up sobre o rendimento do período.
4. Toda resposta das duas ferramentas traz o aviso de que é cálculo educativo com dado público, não recomendação de investimento.

## Alternativas

- Alíquotas no código: mais simples, mas uma mudança de lei passaria sem revisão e sem data.
- Simular o futuro com taxa projetada: seria previsão do servidor; fica para cenário explícito com o Focus (thread de Focus e Tesouro) ou taxa informada.
- Replicar o VNA do Tesouro para IPCA+: depende dos dados do Tesouro Direto (domínio novo, ADR próprio).

## Consequências

- Uma mudança de lei exige editar o YAML e revisar; o teste da tabela falha se a lei mudar sem o teste mudar.
- Resultados podem diferir em centavos de bancos e da B3 (fator truncado em 8 ou 16 casas); a resposta avisa.
- Quando o projeto de 11/12/2026 for sancionado, LCI/LCA emitidas a partir de 2027 passam a ter IR de 5%, o que pede o campo de data de emissão na simulação.
