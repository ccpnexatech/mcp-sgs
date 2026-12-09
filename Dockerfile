# Imagem do conector remoto (fase 2). Build reprodutível a partir do uv.lock.
FROM python:3.12-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    MCP_SGS_CACHE=/tmp/mcp-sgs

COPY --from=ghcr.io/astral-sh/uv:0.11 /uv /usr/local/bin/uv

WORKDIR /app
COPY pyproject.toml uv.lock README.md LICENSE ./
COPY src ./src
COPY catalogo ./catalogo
RUN uv sync --locked --no-dev

RUN useradd --system --uid 10001 mcp
USER mcp

EXPOSE 8000
CMD ["/app/.venv/bin/mcp-sgs", "--transporte", "http", "--host", "0.0.0.0", "--porta", "8000"]
