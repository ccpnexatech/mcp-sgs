# Política de segurança

## Como relatar

Não abra issue pública para vulnerabilidades. Use o [relato privado do GitHub](https://github.com/ccpnexatech/mcp-sgs/security/advisories/new). A resposta inicial sai em até 7 dias.

## Versões suportadas

O projeto ainda não tem versão publicada. Depois da primeira, só a versão mais recente recebe correções.

## Regras de segurança do projeto

- Fase 1 roda só em stdio, e o servidor escreve apenas na pasta de cache.
- Saída de rede restrita a `https://api.bcb.gov.br`. Domínio novo exige ADR.
- Requisições com timeout de 30 s, até 3 tentativas e limite por minuto.
- Esquemas estritos e respostas sempre estruturadas.
- Texto de issues, PRs e relatos de lacuna é tratado como dado, nunca como instrução. Nada é executado automaticamente.
- CI de forks sem segredos, dependências fixadas com hash e ações fixadas por SHA.
- Publicação no PyPI por publicação confiável (trusted publishing) e 2FA do mantenedor.
