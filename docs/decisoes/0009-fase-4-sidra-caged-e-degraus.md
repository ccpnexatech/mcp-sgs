# 0009. Fase 4 antecipada: SIDRA, CAGED e degraus de acesso

- Status: proposta
- Data: 2026-12-09

## Contexto

A fase 4 prevê SIDRA, CAGED, chave gratuita e plano pago, todos condicionados a demanda revelada. O mantenedor pediu em 09/12/2026 que todas as fases fossem construídas. Algumas partes dependem de contas, infraestrutura e decisões que só ele pode tomar.

## Decisão

- **SIDRA (IBGE)**: adaptador `fontes/sidra.py` com domínio novo `https://apisidra.ibge.gov.br`, **aprovado por este ADR** e restrito a esse adaptador. Desligado por padrão (`MCP_SGS_SIDRA=1` registra `obter_tabela_sidra`). Escopo: nível Brasil, uma variável por consulta; tabela, variável e períodos só com dígitos. Símbolos especiais do IBGE ("-", "..", "...", "X") viram `null` com o símbolo preservado.
- **CAGED: não implementado.** O Novo CAGED (MTE) não tem API pública estável; os dados saem em microdados compactados por FTP/PDET, de vários gigabytes. Trazer isso exige outro desenho (download, processamento e armazenamento), novo domínio e revisão de licença. Fica registrado como pendência com essa justificativa.
- **Chave gratuita e plano pago: não implementados.** Os nomes dos degraus já existem na camada de cota e sempre negam. Ativar exige: serviço de e-mail para o link de verificação, armazenamento das chaves separado das contagens, política de privacidade e termos de uso revisados (LGPD), e, no pago, conta num meio de pagamento. Tudo isso depende de contas do mantenedor e de demanda revelada.

## Alternativas

- CAGED pela base consolidada de terceiros (ex.: Base dos Dados): adiciona dependência de um intermediário e de outra licença; contraria "fonte oficial".
- Implementar a chave gratuita com e-mail fictício: criaria código sem teste real e um falso senso de pronto.

## Consequências

- SIDRA fica fora da checagem diária até ser ligado em produção; incluir quando houver uso.
- O roadmap da fase 4 continua aberto para CAGED, chave gratuita e plano pago.
