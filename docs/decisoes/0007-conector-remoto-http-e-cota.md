# 0007. Conector remoto: Streamable HTTP e cota anônima

- Status: proposta
- Data: 2026-12-09

## Contexto

A fase 2 abre um conector remoto anônimo. A carta exige TLS, validação de Origin e Host, OAuth 2.1 só se houver autenticação, nenhum repasse de token, camada de cota entre a porta HTTP e o núcleo, e só o degrau anônimo ligado no começo. A hospedagem (Vercel ou Cloudflare) e os valores dos limites estão em aberto.

## Decisão

- **Mesmo núcleo, segunda porta de entrada:** `mcp-sgs --transporte http` usa o Streamable HTTP do SDK oficial em modo **sem estado** e com **resposta JSON**, o que cabe em hospedagem serverless e em contêiner.
- **Validação de Host e Origin** com a proteção contra DNS rebinding do SDK; listas configuráveis por `MCP_SGS_HOSTS_PERMITIDOS` e `MCP_SGS_ORIGENS_PERMITIDAS`. Padrão: só localhost.
- **Sem autenticação no degrau anônimo**, logo sem OAuth e sem tokens a repassar.
- **Cota anônima por IP** (`MCP_SGS_COTA_MINUTO`, padrão 30; `MCP_SGS_COTA_DIA`, padrão 1000) num middleware ASGI antes do MCP. O IP vira um HMAC com segredo aleatório por processo e nunca é gravado; o log de acesso fica desligado. `X-Forwarded-For` só é lido com `MCP_SGS_CONFIAR_PROXY=1`.
- **Degraus `chave_gratuita` e `pago` existem só como nomes** e sempre negam; ativação depende de demanda revelada (fase 4).
- **`reportar_lacuna` não grava nada no servidor remoto**: o registro é desligado no modo HTTP.
- **TLS na borda** da plataforma de hospedagem.

## Alternativas

- Sessões com estado (SSE): pior para serverless e para escalar.
- Cota em armazenamento compartilhado (Redis/KV): necessária quando houver mais de uma instância (ver consequências), mas traz dependência e domínio novos.

## Consequências

- **A cota em memória vale por instância.** Em serverless com várias instâncias, o limite efetivo é multiplicado. Antes de abrir ao público, escolher entre (a) contêiner com uma instância ou (b) cota em armazenamento compartilhado, com ADR próprio para o domínio novo.
- A escolha da hospedagem continua com o mantenedor; o guia `docs/implantacao.md` descreve os dois caminhos.
