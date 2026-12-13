"""Gera docs/revisao/painel.md e docs/revisao/fichas/<codigo>.md.

Fonte: catalogo/sgs.yaml e catalogo/verificacao.json. Sem rede. Rode depois de
mudar o catálogo ou a verificação; o teste test_fichas_atualizadas falha se os
arquivos gerados estiverem desatualizados.

    uv run python scripts/gerar_fichas.py
"""

from __future__ import annotations

import sys
from pathlib import Path

from mcp_sgs.nucleo.catalogo import Catalogo, catalogo_padrao
from mcp_sgs.nucleo.revisao import (
    Verificacao,
    data_de_referencia,
    ficha_markdown,
    painel_markdown,
    verificacao_padrao,
)

RAIZ = Path(__file__).resolve().parents[1]
PASTA = RAIZ / "docs" / "revisao"


def arquivos(catalogo: Catalogo, verificacao: Verificacao) -> dict[Path, str]:
    hoje = data_de_referencia(verificacao)
    saida = {PASTA / "painel.md": painel_markdown(catalogo, verificacao, hoje)}
    for serie in catalogo.series:
        saida[PASTA / "fichas" / f"{serie.codigo}.md"] = ficha_markdown(serie, verificacao, hoje)
    return saida


def main() -> int:
    gerados = arquivos(catalogo_padrao(), verificacao_padrao())
    (PASTA / "fichas").mkdir(parents=True, exist_ok=True)
    validos = set(gerados)
    for antigo in (PASTA / "fichas").glob("*.md"):
        if antigo not in validos:
            antigo.unlink()
    for caminho, texto in gerados.items():
        caminho.write_text(texto, encoding="utf-8")
    print(f"{len(gerados)} arquivos gerados em {PASTA.relative_to(RAIZ)}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
