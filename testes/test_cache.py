"""Testes do cache local."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest

from mcp_sgs.nucleo.cache import CacheEmDisco, CacheEmMemoria, FonteComCache, chave
from mcp_sgs.nucleo.fonte import Observacao, Proveniencia, ResultadoSerie

AGORA = datetime(2026, 12, 9, 12, 0, tzinfo=UTC)


def resultado(consultado_em: datetime = AGORA) -> ResultadoSerie:
    return ResultadoSerie(
        codigo=433,
        inicio=date(2024, 1, 1),
        fim=date(2024, 2, 1),
        observacoes=(Observacao(data=date(2024, 1, 1), valor=Decimal("0.42")),),
        proveniencia=Proveniencia(
            fonte="SGS",
            codigo=433,
            urls=("https://api.bcb.gov.br/x",),
            consultado_em=consultado_em,
            licenca="ODbL-1.0",
        ),
    )


class FonteContadora:
    def __init__(self) -> None:
        self.chamadas = 0

    def obter(self, codigo: int, inicio: date, fim: date) -> ResultadoSerie:
        self.chamadas += 1
        return resultado()


def test_disco_ida_e_volta_preserva_decimal(tmp_path: Path) -> None:
    cache = CacheEmDisco(tmp_path)
    cache.gravar("sgs-433-20240101-20240201", resultado())
    lido = cache.ler("sgs-433-20240101-20240201")
    assert lido == resultado()
    assert lido is not None and lido.observacoes[0].valor == Decimal("0.42")


def test_disco_ignora_arquivo_corrompido(tmp_path: Path) -> None:
    (tmp_path / "sgs-1-20240101-20240201.json").write_text("{quebrado")
    assert CacheEmDisco(tmp_path).ler("sgs-1-20240101-20240201") is None


@pytest.mark.parametrize("ruim", ["../fora", "a/b", "x.json"])
def test_disco_recusa_chave_perigosa(tmp_path: Path, ruim: str) -> None:
    with pytest.raises(ValueError):
        CacheEmDisco(tmp_path).ler(ruim)


def test_chave_so_tem_numeros() -> None:
    assert chave(433, date(2024, 1, 1), date(2024, 12, 31)) == "sgs-433-20240101-20241231"


def test_fonte_com_cache_reaproveita_dentro_do_ttl() -> None:
    contadora = FonteContadora()
    fonte = FonteComCache(contadora, CacheEmMemoria(), agora=lambda: AGORA + timedelta(hours=1))
    primeiro = fonte.obter(433, date(2024, 1, 1), date(2024, 2, 1))
    segundo = fonte.obter(433, date(2024, 1, 1), date(2024, 2, 1))
    assert contadora.chamadas == 1
    assert not primeiro.proveniencia.do_cache
    assert segundo.proveniencia.do_cache
    assert segundo.proveniencia.consultado_em == AGORA  # data real da consulta


def test_fonte_com_cache_expira() -> None:
    contadora = FonteContadora()
    repo = CacheEmMemoria()
    repo.gravar(
        chave(433, date(2024, 1, 1), date(2024, 2, 1)), resultado(AGORA - timedelta(days=1))
    )
    FonteComCache(contadora, repo, agora=lambda: AGORA).obter(
        433, date(2024, 1, 1), date(2024, 2, 1)
    )
    assert contadora.chamadas == 1
