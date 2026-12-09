"""Transporte stdio (fase 1): ponto de entrada do comando ``mcp-sgs``."""

from __future__ import annotations

import argparse

from mcp_sgs import __version__


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog="mcp-sgs",
        description="Servidor MCP com as séries oficiais do SGS do Banco Central.",
    )
    parser.add_argument("--version", action="version", version=f"mcp-sgs {__version__}")
    parser.parse_args(argv)

    from mcp_sgs.servidor import criar_servidor

    criar_servidor().run("stdio")


if __name__ == "__main__":
    main()
