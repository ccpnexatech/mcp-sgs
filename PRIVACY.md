# Privacidade

**Por padrão, nada sai da sua máquina além das consultas à API do Banco Central.**

## Fase 1 (local, stdio)

- As consultas vão direto do seu computador para `https://api.bcb.gov.br`.
- O cache e o log ficam na sua máquina. O log não guarda dados pessoais.
- A ferramenta `reportar_lacuna` grava relatos só localmente, e só se você ativar. Os campos são fechados (tipo, código da série, transformação, detalhe de até 280 caracteres e versão) para evitar dados pessoais.

## Conector remoto (fase 2, código pronto, ainda não publicado)

Esta seção será completada com a plataforma de hospedagem antes do lançamento. O que o código já faz:

- Acesso anônimo com limite por IP. O IP é transformado num código (HMAC com segredo aleatório que muda a cada reinício) e fica só na memória; nada é gravado em disco.
- O log de acesso do servidor fica desligado. A plataforma de hospedagem pode ter logs próprios de borda, que serão descritos aqui.
- O registro de lacunas não funciona no servidor remoto.
- Não há cadastro, cookie nem autenticação no degrau anônimo.

Compromissos para os próximos degraus:

- Se houver chave gratuita, o e-mail fica separado das contagens e nunca é ligado ao conteúdo das consultas.
- Consentimento separado para comunicação comercial e exclusão a pedido, conforme a LGPD.
