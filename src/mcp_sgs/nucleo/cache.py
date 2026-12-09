"""Cache local atrás de uma interface Repositório.

O servidor só escreve na pasta de cache (regra de segurança da fase 1). A chave é
montada só com inteiros e datas, então nenhum texto do usuário vira nome de arquivo.
A proveniência guardada mantém a data real da consulta à fonte e marca ``do_cache``.
"""

from __future__ import annotations

import contextlib
import os
import sys
import tempfile
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Protocol

from pydantic import ValidationError

from mcp_sgs.nucleo.fonte import Fonte, ResultadoSerie

TTL_PADRAO = timedelta(hours=12)


class Repositorio(Protocol):
    def ler(self, chave: str) -> ResultadoSerie | None: ...

    def gravar(self, chave: str, resultado: ResultadoSerie) -> None: ...


def chave(codigo: int, inicio: date, fim: date) -> str:
    return f"sgs-{int(codigo)}-{inicio:%Y%m%d}-{fim:%Y%m%d}"


def pasta_padrao() -> Path:
    """Pasta de cache: ``MCP_SGS_CACHE``, senão a pasta de cache do sistema."""
    explicita = os.environ.get("MCP_SGS_CACHE")
    if explicita:
        return Path(explicita).expanduser()
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(base) / "mcp-sgs" / "cache"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Caches" / "mcp-sgs"
    base = os.environ.get("XDG_CACHE_HOME") or str(Path.home() / ".cache")
    return Path(base) / "mcp-sgs"


class CacheEmMemoria:
    def __init__(self) -> None:
        self._dados: dict[str, ResultadoSerie] = {}

    def ler(self, chave: str) -> ResultadoSerie | None:
        return self._dados.get(chave)

    def gravar(self, chave: str, resultado: ResultadoSerie) -> None:
        self._dados[chave] = resultado


class CacheEmDisco:
    """Um arquivo JSON por consulta. Escrita atômica; arquivo corrompido é ignorado."""

    def __init__(self, pasta: Path | None = None) -> None:
        self._pasta = (pasta or pasta_padrao()).resolve()

    def _caminho(self, chave: str) -> Path:
        if not chave.replace("-", "").isalnum():
            raise ValueError("Chave de cache inválida.")
        caminho = (self._pasta / f"{chave}.json").resolve()
        if caminho.parent != self._pasta:
            raise ValueError("Chave de cache fora da pasta de cache.")
        return caminho

    def ler(self, chave: str) -> ResultadoSerie | None:
        caminho = self._caminho(chave)
        try:
            return ResultadoSerie.model_validate_json(caminho.read_bytes())
        except (OSError, ValidationError, ValueError):
            return None

    def gravar(self, chave: str, resultado: ResultadoSerie) -> None:
        self._pasta.mkdir(parents=True, exist_ok=True)
        caminho = self._caminho(chave)
        descritor, temporario = tempfile.mkstemp(dir=self._pasta, suffix=".tmp")
        try:
            with os.fdopen(descritor, "wb") as arquivo:
                arquivo.write(resultado.model_dump_json().encode())
            os.replace(temporario, caminho)
        except BaseException:
            Path(temporario).unlink(missing_ok=True)
            raise


class FonteComCache:
    """Decorador de Fonte: consulta o repositório antes de ir à rede."""

    def __init__(
        self,
        fonte: Fonte,
        repositorio: Repositorio,
        ttl: timedelta = TTL_PADRAO,
        agora: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._fonte = fonte
        self._repositorio = repositorio
        self._ttl = ttl
        self._agora = agora

    def obter(self, codigo: int, inicio: date, fim: date) -> ResultadoSerie:
        k = chave(codigo, inicio, fim)
        guardado = self._repositorio.ler(k)
        if guardado is not None and self._agora() - guardado.proveniencia.consultado_em < self._ttl:
            proveniencia = guardado.proveniencia.model_copy(update={"do_cache": True})
            return guardado.model_copy(update={"proveniencia": proveniencia})
        resultado = self._fonte.obter(codigo, inicio, fim)
        # Cache é otimização: falha de disco não derruba a consulta.
        with contextlib.suppress(OSError):
            self._repositorio.gravar(k, resultado)
        return resultado
