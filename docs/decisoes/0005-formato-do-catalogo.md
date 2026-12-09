# 0005. Formato do catálogo e séries fora dele

- Status: proposta
- Data: 2026-12-09

## Contexto

A carta prevê um catálogo de cerca de 30 séries, tratado como dado e revisado por economistas. O formato estava "a confirmar em ADR". Também não estava decidido o que fazer quando o usuário pede uma série que não está no catálogo.

## Decisão

- `catalogo/sgs.yaml` com esquema estrito (Pydantic, campos extras proibidos): código, nome, unidade, periodicidade, `tipo_valor` (`taxa`, `nivel` ou `outro`), fonte primária, tema, termos de busca, notas, `equivalentes` e `revisao`.
- **`tipo_valor` decide as transformações permitidas.** Taxas aceitam acumulados e número-índice; níveis aceitam variações, rebase e deflação; `outro` (taxas anualizadas, acumulados prontos, razões) não aceita transformação. Isso impede, por exemplo, "acumular" a meta Selic em % a.a.
- **`equivalentes`** aponta a série oficial que já traz o cálculo (ex.: IPCA 433 → acumulado em 12 meses 13522). A resposta recomenda a série oficial.
- **Toda entrada começa com `revisao.status: pendente`.** As 27 séries iniciais foram montadas pelo assistente de IA e conferidas só quanto à existência e à periodicidade na API; nome, unidade e notas aguardam um revisor metodológico. As ferramentas mostram esse status ao usuário.
- **Séries fora do catálogo** podem ser consultadas por código, com aviso explícito de que os metadados não foram revisados e **sem transformações**, porque não se sabe a unidade.
- **Câmbio (PTAX) fica fora do catálogo da fase 1**, conforme o escopo (fase 3).

## Alternativas

- Bloquear séries fora do catálogo: mais seguro, mas o usuário ficaria sem o dado oficial e o modelo tenderia a responder de memória, o que é pior para a exatidão.
- Permitir transformações em séries fora do catálogo: arriscado, porque acumular um valor em % a.a. como se fosse % a.m. gera número errado com aparência de certo.

## Consequências

- O portão da fase 1 depende da revisão metodológica do catálogo.
- Novas séries entram por PR com revisão metodológica (modelo de issue `serie.yml`).
