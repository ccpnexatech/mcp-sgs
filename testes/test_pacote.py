"""Teste de fumaça: garante que o pacote importa e expõe a versão."""

import mcp_sgs


def test_pacote_expoe_versao() -> None:
    assert isinstance(mcp_sgs.__version__, str)
