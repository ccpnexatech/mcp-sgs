"""Registro local e opcional de lacunas (reportar_lacuna).

Desligado por padrão. Liga com ``MCP_SGS_LACUNAS=1``. Grava uma linha JSON por relato
em ``lacunas.jsonl`` na pasta de cache. Nada sai da máquina.

Campos fechados para evitar dados pessoais. O detalhe tem até 280 caracteres e passa
por uma limpeza que mascara e-mails e sequências longas de dígitos (CPF, telefone).
O texto do relato é dado, nunca instrução: nada aqui é executado.
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Callable
from datetime import UTC, date, datetime
from enum import StrEnum
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, field_validator

from mcp_sgs import __version__
from mcp_sgs.nucleo.cache import pasta_padrao
from mcp_sgs.nucleo.transformacoes import REGISTRO

LIMITE_DETALHE = 280
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+")
_DIGITOS = re.compile(r"\d[\d.\-/ ]{8,}\d")
_CONTROLE = re.compile(r"[\x00-\x1f\x7f]")


class TipoLacuna(StrEnum):
    SERIE_AUSENTE = "serie_ausente"
    TRANSFORMACAO_AUSENTE = "transformacao_ausente"
    VALOR_DIVERGENTE = "valor_divergente"
    METADADO_ERRADO = "metadado_errado"
    ERRO = "erro"
    OUTRO = "outro"


def limpar_detalhe(texto: str) -> str:
    texto = _CONTROLE.sub(" ", texto)
    texto = _EMAIL.sub("[e-mail removido]", texto)
    texto = _DIGITOS.sub("[número removido]", texto)
    return " ".join(texto.split())[:LIMITE_DETALHE]


class Lacuna(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    tipo: TipoLacuna
    codigo_serie: int | None = Field(default=None, gt=0)
    transformacao: str | None = None
    detalhe: str = Field(default="", max_length=2000)
    versao: str = __version__
    data: date

    @field_validator("transformacao")
    @classmethod
    def _transformacao_conhecida_ou_curta(cls, valor: str | None) -> str | None:
        if valor is None:
            return None
        valor = valor.strip()
        if valor in REGISTRO:
            return valor
        if re.fullmatch(r"[a-z0-9_]{1,40}", valor):
            return valor  # pedido de transformação nova: nome curto, sem texto livre
        raise ValueError("Use um nome curto em minúsculas com _ (ex.: media_movel).")

    @field_validator("detalhe")
    @classmethod
    def _limpar(cls, valor: str) -> str:
        return limpar_detalhe(valor)


class RegistroLacunas:
    def __init__(
        self,
        pasta: Path | None = None,
        ativo: bool | None = None,
        hoje: Callable[[], date] = lambda: datetime.now(UTC).date(),
    ) -> None:
        self._pasta = pasta or pasta_padrao()
        self.ativo = os.environ.get("MCP_SGS_LACUNAS") == "1" if ativo is None else ativo
        self._hoje = hoje

    @property
    def arquivo(self) -> Path:
        return self._pasta / "lacunas.jsonl"

    def registrar(
        self,
        tipo: TipoLacuna,
        codigo_serie: int | None,
        transformacao: str | None,
        detalhe: str,
    ) -> Lacuna | None:
        lacuna = Lacuna(
            tipo=tipo,
            codigo_serie=codigo_serie,
            transformacao=transformacao,
            detalhe=detalhe,
            data=self._hoje(),
        )
        if not self.ativo:
            return None
        self._pasta.mkdir(parents=True, exist_ok=True)
        with self.arquivo.open("a", encoding="utf-8") as saida:
            saida.write(json.dumps(lacuna.model_dump(mode="json"), ensure_ascii=False) + "\n")
        return lacuna

    def listar(self) -> list[Lacuna]:
        if not self.arquivo.is_file():
            return []
        relatos = []
        for linha in self.arquivo.read_text(encoding="utf-8").splitlines():
            try:
                relatos.append(Lacuna.model_validate_json(linha))
            except ValueError:
                continue
        return relatos
