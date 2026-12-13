# 0017. Histórico do Copom, agenda curada e painel de mercado

- Status: proposta
- Data: 2026-12-13

## Contexto

Quem acompanha mercado pergunta todo dia "quando é o próximo Copom", "quantos cortes no ciclo" e "como estão Selic, CDI, IPCA e dólar hoje". Sem ferramenta, o assistente chuta a data da reunião e faz várias chamadas para montar um boletim.

## Decisão

1. `historico_copom` deriva as decisões da série 432 (meta Selic por dia de vigência): cada mudança de valor é uma alta ou um corte, em pontos-base. A reunião de cada decisão e as **manutenções** vêm da agenda curada, porque a 432 não muda quando a meta é mantida. Nenhuma fonte nova.
2. `catalogo/agenda.yaml` guarda as reuniões do Copom de 2026 e 2027, com a fonte de cada data (atas do BCB para 2026 quando disponíveis, matérias que reproduzem o calendário oficial nos demais casos). Revisão `pendente`; revisada à mão a cada ano. Reuniões extraordinárias não são previstas. As datas de divulgação do IPCA e do IPCA-15 entram quando o calendário do IBGE for conferido.
3. `proximos_eventos` lê só a agenda e avisa quando ela acaba.
4. `painel_mercado` devolve numa chamada o último valor de meta Selic (432), Selic efetiva (1178), CDI ao ano (12, anualizar), IPCA do mês (433) e em 12 meses (13522), juro real ex-post em 12 meses (4390 x 433) e dólar (1), cada um com a própria data, revisão e citação, mais a próxima reunião.
5. Ferramentas sem parâmetro obrigatório recebem um parâmetro de data ou tipo obrigatório que aceita `null`, para manter o custo de chamada parecido com o das outras no TDQS (ADR 0010).

## Alternativas

- Raspar o calendário do site do BCB: domínio e formato novos, com ADR próprio; a agenda curada basta enquanto são 8 datas por ano.
- Juro real ex-ante no painel: depende do Focus (thread de Focus e Tesouro, ADR 0015).

## Consequências

- Uma vez por ano alguém precisa acrescentar o calendário do ano seguinte; um teste confere 8 reuniões por ano, todas numa quarta-feira.
- Antes de 2026, o histórico mostra só as mudanças, sem manutenções nem data da reunião.
