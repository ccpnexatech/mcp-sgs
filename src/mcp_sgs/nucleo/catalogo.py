"""Leitura e validação do catálogo curado (catalogo/sgs.yaml) e busca por termo."""

from __future__ import annotations

import re
import unicodedata
from enum import StrEnum
from functools import cache
from importlib import resources
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from mcp_sgs.nucleo.transformacoes import REGISTRO, TipoValor

MAX_RESULTADOS = 10


class Periodicidade(StrEnum):
    DIARIA = "diaria"
    MENSAL = "mensal"
    TRIMESTRAL = "trimestral"
    ANUAL = "anual"


class Revisao(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    status: Literal["pendente", "revisada"]
    por: str | None = None

    @model_validator(mode="after")
    def _revisada_tem_revisor(self) -> Revisao:
        if self.status == "revisada" and not self.por:
            raise ValueError("Série revisada precisa do nome do revisor.")
        return self


class Serie(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    codigo: int = Field(gt=0)
    nome: str = Field(min_length=3)
    unidade: str
    periodicidade: Periodicidade
    tipo_valor: TipoValor
    fonte_primaria: str
    tema: Literal[
        "precos", "juros", "atividade", "trabalho", "fiscal", "credito", "externo", "cambio"
    ]
    termos: tuple[str, ...] = ()
    notas: str = ""
    equivalentes: dict[str, int] = Field(default_factory=dict)
    revisao: Revisao

    @field_validator("equivalentes")
    @classmethod
    def _equivalentes_validos(cls, valor: dict[str, int]) -> dict[str, int]:
        for nome in valor:
            if nome not in REGISTRO:
                raise ValueError(f"Transformação desconhecida em equivalentes: {nome}")
        return valor

    def transformacoes_permitidas(self) -> list[str]:
        permitidas = []
        for nome, t in REGISTRO.items():
            if self.tipo_valor not in t.tipos_aceitos:
                continue
            if t.so_mensal and self.periodicidade != Periodicidade.MENSAL:
                continue
            if t.periodicidades is not None and self.periodicidade.value not in t.periodicidades:
                continue
            if t.temas_aceitos is not None and self.tema not in t.temas_aceitos:
                continue
            permitidas.append(nome)
        return permitidas


class Catalogo(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    versao: int
    series: tuple[Serie, ...]

    @model_validator(mode="after")
    def _codigos_unicos(self) -> Catalogo:
        codigos = [s.codigo for s in self.series]
        repetidos = {c for c in codigos if codigos.count(c) > 1}
        if repetidos:
            raise ValueError(f"Códigos repetidos no catálogo: {sorted(repetidos)}")
        for serie in self.series:
            for codigo in serie.equivalentes.values():
                if codigo not in codigos:
                    raise ValueError(f"Equivalente {codigo} de {serie.codigo} fora do catálogo.")
        return self

    def por_codigo(self, codigo: int) -> Serie | None:
        return next((s for s in self.series if s.codigo == codigo), None)

    def buscar(self, termo: str, limite: int = MAX_RESULTADOS) -> list[Serie]:
        """Busca sem acento e sem caixa; pontua termos, nome, notas e código."""
        consulta = normalizar(termo)
        palavras = [p for p in consulta.split() if len(p) > 1 or p.isdigit()]
        if not palavras:
            return []
        pontuadas: list[tuple[int, int, Serie]] = []
        for posicao, serie in enumerate(self.series):
            pontos = _pontuar(serie, consulta, palavras)
            if pontos > 0:
                pontuadas.append((-pontos, posicao, serie))
        pontuadas.sort(key=lambda t: (t[0], t[1]))
        return [s for _, _, s in pontuadas[: max(1, min(limite, MAX_RESULTADOS))]]


def normalizar(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", " ", sem_acento.lower()).strip()


def _pontuar(serie: Serie, consulta: str, palavras: list[str]) -> int:
    if consulta == str(serie.codigo):
        return 1000
    termos = [normalizar(t) for t in serie.termos]
    nome = normalizar(serie.nome)
    notas = normalizar(serie.notas)
    pontos = 0
    if consulta in termos:
        pontos += 50
    elif any(consulta in t for t in termos):
        pontos += 20
    if consulta in nome:
        pontos += 15
    palavras_termos = set(" ".join(termos).split())
    palavras_nome = set(nome.split())
    palavras_notas = set(notas.split())
    for p in palavras:
        if p in palavras_termos:
            pontos += 5
        if p in palavras_nome:
            pontos += 3
        if p in palavras_notas:
            pontos += 1
    return pontos


def _texto_catalogo() -> str:
    empacotado = resources.files("mcp_sgs").joinpath("catalogo", "sgs.yaml")
    if empacotado.is_file():
        return empacotado.read_text(encoding="utf-8")
    repositorio = Path(__file__).resolve().parents[3] / "catalogo" / "sgs.yaml"
    return repositorio.read_text(encoding="utf-8")


def ler_catalogo(texto: str) -> Catalogo:
    return Catalogo.model_validate(yaml.safe_load(texto))


@cache
def catalogo_padrao() -> Catalogo:
    return ler_catalogo(_texto_catalogo())
