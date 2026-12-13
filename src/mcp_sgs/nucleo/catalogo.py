"""Leitura e validação do catálogo curado (catalogo/sgs.yaml) e busca por termo."""

from __future__ import annotations

import re
import unicodedata
from datetime import date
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
    """Revisão humana. Só um revisor metodológico muda ``status`` para ``revisada``."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    status: Literal["pendente", "revisada"]
    por: str | None = None
    em: date | None = None

    @model_validator(mode="after")
    def _revisada_tem_revisor(self) -> Revisao:
        if self.status == "revisada" and not (self.por and self.em):
            raise ValueError("Série revisada precisa do nome do revisor e da data (por, em).")
        return self


def _url_oficial(url: str) -> str:
    if not url.startswith("https://"):
        raise ValueError(f"Fonte precisa ser URL https: {url}")
    return url


class Quebra(BaseModel):
    """Mudança de metodologia, base ou cobertura que afeta a comparação no tempo."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    data: date
    descricao: str = Field(min_length=10)
    fonte: str

    @field_validator("fonte")
    @classmethod
    def _fonte_https(cls, valor: str) -> str:
        return _url_oficial(valor)


class UsoLegal(BaseModel):
    """Uso em lei, norma ou contrato (ex.: IGP-M em aluguel)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    descricao: str = Field(min_length=10)
    fonte: str

    @field_validator("fonte")
    @classmethod
    def _fonte_https(cls, valor: str) -> str:
        return _url_oficial(valor)


class Metodologia(BaseModel):
    """Ficha metodológica. Campo vazio ou ``None`` quer dizer "ainda não levantado"."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    documentacao: tuple[str, ...] = ()
    revisavel: bool | None = None
    sobre_revisoes: str = ""
    quebras: tuple[Quebra, ...] = ()
    quebras_levantadas: bool = False
    divulgacao: str = ""
    antecessora: int | None = Field(default=None, gt=0)
    sucessora: int | None = Field(default=None, gt=0)
    usos_legais: tuple[UsoLegal, ...] = ()
    outras_fontes: tuple[str, ...] = ()

    @field_validator("documentacao")
    @classmethod
    def _documentacao_https(cls, valor: tuple[str, ...]) -> tuple[str, ...]:
        return tuple(_url_oficial(u) for u in valor)

    @model_validator(mode="after")
    def _quebras_exigem_levantamento(self) -> Metodologia:
        if self.quebras and not self.quebras_levantadas:
            raise ValueError("Há quebras registradas: marque quebras_levantadas: true.")
        return self

    def lacunas(self) -> list[str]:
        """O que falta na ficha para ela estar completa (antes da revisão humana)."""
        faltam = []
        if not self.documentacao:
            faltam.append("documentação oficial (nota metodológica)")
        if self.revisavel is None:
            faltam.append("se os valores publicados podem ser revisados")
        if not self.quebras_levantadas:
            faltam.append("levantamento de quebras de série")
        if not self.divulgacao:
            faltam.append("calendário ou defasagem de divulgação")
        return faltam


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
    metodologia: Metodologia = Field(default_factory=Metodologia)
    revisao: Revisao

    @model_validator(mode="after")
    def _revisada_tem_ficha_completa(self) -> Serie:
        if self.revisao.status == "revisada" and self.metodologia.lacunas():
            raise ValueError(
                f"Série {self.codigo} marcada revisada com ficha incompleta: "
                + "; ".join(self.metodologia.lacunas())
            )
        return self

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
