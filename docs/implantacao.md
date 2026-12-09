# Implantação do conector remoto (fase 2)

> Nada aqui foi publicado. A implantação exige conta na plataforma, domínio e decisão de hospedagem, que são do mantenedor.

## Antes de publicar

- [ ] Decidir hospedagem (ADR 0007): contêiner com uma instância, ou serverless com cota compartilhada.
- [ ] Definir os limites do degrau anônimo (`MCP_SGS_COTA_MINUTO`, `MCP_SGS_COTA_DIA`).
- [ ] Atualizar `PRIVACY.md` com a plataforma escolhida e o que ela registra (logs de borda).
- [ ] Rodar a bateria com a ferramenta: 100% de acerto (portão da fase 1).

## Opção A: contêiner (recomendada para começar)

```bash
docker build -t mcp-sgs .
docker run --rm -p 8000:8000 \
  -e MCP_SGS_HOSTS_PERMITIDOS="sgs.seudominio.org" \
  -e MCP_SGS_ORIGENS_PERMITIDAS="https://claude.ai" \
  -e MCP_SGS_CONFIAR_PROXY=1 \
  mcp-sgs
```

A imagem roda como usuário sem privilégios, escuta em `0.0.0.0:8000` dentro do contêiner e grava cache só em `/tmp/mcp-sgs`. Coloque atrás de um proxy com TLS (a própria plataforma, Caddy ou similar). `MCP_SGS_CONFIAR_PROXY=1` só se o proxy reescrever `X-Forwarded-For`.

O endpoint MCP fica em `https://sgs.seudominio.org/mcp`.

## Opção B: Vercel ou Cloudflare

- A função precisa servir o app ASGI de `mcp_sgs.transporte.http.criar_app(ConfigHttp.do_ambiente(...))`.
- A cota em memória não é compartilhada entre instâncias: só use esta opção com cota em armazenamento compartilhado (novo ADR).
- Cloudflare Workers em Python tem restrições de bibliotecas; validar o SDK de MCP antes.

## Depois de publicar

- Testar com `npx @modelcontextprotocol/inspector` apontando para a URL.
- Conferir que `Host` e `Origin` estranhos são recusados e que o 429 aparece ao estourar a cota.
