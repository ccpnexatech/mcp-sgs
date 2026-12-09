"""Ponto de entrada do comando ``mcp-sgs``: stdio (padrão) ou HTTP (fase 2)."""

from __future__ import annotations

import argparse

from mcp_sgs import __version__


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog="mcp-sgs",
        description="Servidor MCP com as séries oficiais do SGS do Banco Central.",
    )
    parser.add_argument("--version", action="version", version=f"mcp-sgs {__version__}")
    parser.add_argument(
        "--transporte",
        choices=["stdio", "http"],
        default="stdio",
        help="stdio para uso local (padrão); http para o conector remoto.",
    )
    parser.add_argument("--host", default="127.0.0.1", help="Só com --transporte http.")
    parser.add_argument("--porta", type=int, default=8000, help="Só com --transporte http.")
    args = parser.parse_args(argv)

    if args.transporte == "http":
        from mcp_sgs.transporte.http import ConfigHttp, rodar

        rodar(ConfigHttp.do_ambiente(args.host, args.porta))
        return

    from mcp_sgs.servidor import criar_servidor

    criar_servidor().run("stdio")


if __name__ == "__main__":
    main()
