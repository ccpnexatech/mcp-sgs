"""Bateria de perguntas do portão da fase 1: gabarito oficial e avaliação.

Mede acerto numérico e custo por resposta correta de modelos com e sem a ferramenta.

Uso:
    python -m mcp_sgs.bateria gabarito            # baixa o gabarito do SGS (rede)
    python -m mcp_sgs.bateria avaliar respostas.jsonl

Formato de cada linha de respostas.jsonl (o modelo responde; uma pessoa ou um script
extrai o número):
    {"id": "...", "modelo": "...", "com_ferramenta": true, "valor": "4.83",
     "custo_usd": "0.0123"}
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field

from mcp_sgs.nucleo.servico import ServicoSeries

PASTA = Path(__file__).resolve().parents[2] / "bateria"


class Gabarito(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    codigo: int
    inicio: date
    fim: date
    transformacao: str | None = None


class Pergunta(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str = Field(pattern=r"^[a-z0-9-]+$")
    pergunta: str
    gabarito: Gabarito
    tolerancia: Decimal = Field(ge=0)


class ValorEsperado(BaseModel):
    id: str
    valor: Decimal | None
    unidade: str
    urls: list[str]
    consultado_em: datetime


class Resposta(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str
    modelo: str
    com_ferramenta: bool
    valor: str | None = None
    custo_usd: Decimal = Decimal(0)


class Placar(BaseModel):
    modelo: str
    com_ferramenta: bool
    perguntas: int
    acertos: int
    taxa_acerto: Decimal
    custo_total_usd: Decimal
    custo_por_resposta_correta_usd: Decimal | None


def carregar_perguntas(caminho: Path | None = None) -> list[Pergunta]:
    dados = yaml.safe_load((caminho or PASTA / "perguntas.yaml").read_text(encoding="utf-8"))
    perguntas = [Pergunta.model_validate(p) for p in dados["perguntas"]]
    ids = [p.id for p in perguntas]
    if len(set(ids)) != len(ids):
        raise ValueError("IDs repetidos na bateria.")
    return perguntas


def montar_gabarito(perguntas: list[Pergunta], servico: ServicoSeries) -> list[ValorEsperado]:
    esperados = []
    for p in perguntas:
        g = p.gabarito
        r = servico.obter(g.codigo, g.inicio, g.fim, g.transformacao)
        no_fim = [o for o in r.observacoes if o.data == g.fim]
        esperados.append(
            ValorEsperado(
                id=p.id,
                valor=no_fim[0].valor if no_fim else None,
                unidade=r.unidade,
                urls=[u for prov in r.proveniencia for u in prov.urls],
                consultado_em=r.proveniencia[0].consultado_em,
            )
        )
    return esperados


def _numero(texto: str | None) -> Decimal | None:
    if texto is None:
        return None
    limpo = texto.strip().replace("%", "").replace(" ", "")
    if "," in limpo:  # formato brasileiro: 1.234,56
        limpo = limpo.replace(".", "").replace(",", ".")
    try:
        valor = Decimal(limpo)
    except InvalidOperation:
        return None
    return valor if valor.is_finite() else None


def avaliar(
    perguntas: list[Pergunta], esperados: list[ValorEsperado], respostas: list[Resposta]
) -> list[Placar]:
    por_id = {p.id: p for p in perguntas}
    gabarito = {e.id: e.valor for e in esperados}
    grupos: dict[tuple[str, bool], list[tuple[bool, Decimal]]] = defaultdict(list)
    for r in respostas:
        if r.id not in por_id:
            continue
        esperado = gabarito.get(r.id)
        obtido = _numero(r.valor)
        certo = (
            esperado is not None
            and obtido is not None
            and abs(obtido - esperado) <= por_id[r.id].tolerancia
        )
        grupos[(r.modelo, r.com_ferramenta)].append((certo, r.custo_usd))
    placares = []
    for (modelo, ferramenta), itens in sorted(grupos.items()):
        acertos = sum(1 for certo, _ in itens if certo)
        custo = sum((c for _, c in itens), Decimal(0))
        placares.append(
            Placar(
                modelo=modelo,
                com_ferramenta=ferramenta,
                perguntas=len(itens),
                acertos=acertos,
                taxa_acerto=(Decimal(acertos) / Decimal(len(itens))).quantize(Decimal("0.0001")),
                custo_total_usd=custo,
                custo_por_resposta_correta_usd=(
                    (custo / acertos).quantize(Decimal("0.000001")) if acertos else None
                ),
            )
        )
    return placares


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m mcp_sgs.bateria")
    sub = parser.add_subparsers(dest="comando", required=True)
    sub.add_parser("gabarito", help="Baixa o gabarito oficial do SGS (usa a rede).")
    p_avaliar = sub.add_parser("avaliar", help="Avalia um arquivo de respostas.")
    p_avaliar.add_argument("respostas", type=Path)
    args = parser.parse_args(argv)

    perguntas = carregar_perguntas()
    arquivo_gabarito = PASTA / "gabarito.json"
    if args.comando == "gabarito":
        from mcp_sgs.fontes.sgs import FonteSGS
        from mcp_sgs.nucleo.catalogo import catalogo_padrao

        servico = ServicoSeries(FonteSGS(), catalogo_padrao())
        esperados = montar_gabarito(perguntas, servico)
        arquivo_gabarito.write_text(
            json.dumps(
                {
                    "gerado_em": datetime.now(UTC).isoformat(),
                    "esperados": [e.model_dump(mode="json") for e in esperados],
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        faltando = [e.id for e in esperados if e.valor is None]
        print(f"Gabarito com {len(esperados)} perguntas; sem valor: {faltando or 'nenhuma'}.")
        return 1 if faltando else 0

    esperados = [
        ValorEsperado.model_validate(e)
        for e in json.loads(arquivo_gabarito.read_text(encoding="utf-8"))["esperados"]
    ]
    respostas = [
        Resposta.model_validate_json(linha)
        for linha in args.respostas.read_text(encoding="utf-8").splitlines()
        if linha.strip()
    ]
    for placar in avaliar(perguntas, esperados, respostas):
        print(placar.model_dump_json())
    return 0


if __name__ == "__main__":
    sys.exit(main())
