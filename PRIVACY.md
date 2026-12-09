# Privacidade

**Por padrão, nada sai da sua máquina além das consultas à API do Banco Central.**

## Fase 1 (local, stdio)

- As consultas vão direto do seu computador para `https://api.bcb.gov.br`.
- O cache e o log ficam na sua máquina. O log não guarda dados pessoais.
- A ferramenta `reportar_lacuna` grava relatos só localmente, e só se você ativar. Os campos são fechados (tipo, código da série, transformação, detalhe de até 280 caracteres e versão) para evitar dados pessoais.

## Conector remoto (fase 2, ainda não existe)

Esta seção será detalhada antes do lançamento. Compromissos já assumidos:

- Acesso anônimo com limite por IP.
- Se houver chave gratuita, o e-mail fica separado das contagens e nunca é ligado ao conteúdo das consultas.
- Consentimento separado para comunicação comercial e exclusão a pedido, conforme a LGPD.
