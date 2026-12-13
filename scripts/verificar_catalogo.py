"""Verificação automática do catálogo contra a API real do SGS.

Roda no workflow "Verificação do catálogo" (manual e mensal), nunca nos testes.
Para cada série do catálogo: confere se o código responde, se as datas batem com a
periodicidade declarada, se a série está atualizada, se há datas sem valor, onde a
série começa e se as quebras registradas caem dentro dela. Para as séries com
valores de referência em testes/referencias/, compara valor a valor.

Grava catalogo/verificacao.json e regenera as fichas (scripts/gerar_fichas.py).
O resultado entra no repositório só por PR. Esta verificação não substitui a
revisão humana: ela só decide entre "pendente" e "verificada_automaticamente".

Só acessa https://api.bcb.gov.br (ADR 0004).
"""

from __future__ import annotations

import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

from gerar_fichas import main as gerar_fichas
from mcp_sgs.fontes.sgs import ClienteUrllib, FonteSGS, LimitadorPorMinuto, interpretar
from mcp_sgs.nucleo.catalogo import catalogo_padrao
from mcp_sgs.nucleo.revisao import Checagem, Verificacao, VerificacaoSerie, verificar_serie

RAIZ = Path(__file__).resolve().parents[1]
ARQUIVO = RAIZ / "catalogo" / "verificacao.json"


def checar_referencias(cliente: ClienteUrllib) -> dict[int, Checagem]:
    resultado: dict[int, Checagem] = {}
    for arquivo in sorted((RAIZ / "testes" / "referencias").glob("sgs-*.json")):
        doc = json.loads(arquivo.read_text(encoding="utf-8"))
        resposta = cliente.get(doc["url"], 30.0)
        if resposta.status != 200:
            resultado[doc["codigo"]] = Checagem(
                nome="valores_de_referencia", ok=False, detalhe=f"HTTP {resposta.status}"
            )
            continue
        guardado = {o.data: o.valor for o in interpretar(json.dumps(doc["dados"]).encode())}
        atual = {o.data: o.valor for o in interpretar(resposta.corpo)}
        diferentes = sorted(
            d for d in guardado.keys() | atual.keys() if guardado.get(d) != atual.get(d)
        )
        resultado[doc["codigo"]] = Checagem(
            nome="valores_de_referencia",
            ok=not diferentes,
            detalhe=(
                f"{len(guardado)} valores de {arquivo.name} iguais aos da API"
                if not diferentes
                else f"{len(diferentes)} valores diferentes de {arquivo.name}"
            ),
        )
    return resultado


def main() -> int:
    cliente = ClienteUrllib()
    fonte = FonteSGS(cliente=cliente, limitador=LimitadorPorMinuto(limite=20))
    referencias = checar_referencias(cliente)
    series: dict[int, VerificacaoSerie] = {}
    for serie in catalogo_padrao().series:
        try:
            v = verificar_serie(serie, fonte)
        except Exception as erro:  # registra e segue para as outras séries
            v = VerificacaoSerie(
                verificado_em=datetime.now(UTC),
                checagens=(Checagem(nome="responde", ok=False, detalhe=f"erro: {erro}"),),
            )
        if serie.codigo in referencias:
            v = v.model_copy(update={"checagens": (*v.checagens, referencias[serie.codigo])})
        series[serie.codigo] = v

    verificacao = Verificacao(gerado_em=datetime.now(UTC), series=series)
    ARQUIVO.write_text(
        verificacao.model_dump_json(indent=2, exclude_none=True) + "\n", encoding="utf-8"
    )
    gerar_fichas()

    falhas = [(c, v) for c, v in series.items() if not v.passou]
    linhas = [
        f"## Verificação do catálogo em {verificacao.gerado_em:%d/%m/%Y}",
        "",
        f"{len(series) - len(falhas)} de {len(series)} séries passaram em todas as checagens.",
        "",
    ]
    for codigo, v in falhas:
        erros = "; ".join(f"{c.nome}: {c.detalhe}" for c in v.checagens if not c.ok)
        linhas.append(f"- {codigo}: {erros}")
    resumo = "\n".join(linhas) + "\n"
    print(resumo)
    if destino := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(destino, "a", encoding="utf-8") as f:
            f.write(resumo)
    return 0


if __name__ == "__main__":
    sys.exit(main())
