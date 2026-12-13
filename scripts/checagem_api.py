"""Checagem contra a API real do SGS (roda na CI agendada, nunca nos testes).

1. Baixa de novo cada referência de testes/referencias/ e compara valor a valor.
2. Para cada série do catálogo, busca os últimos 2 anos e confere se a série existe
   e se as datas batem com a periodicidade declarada.

3. Confere se a API Olinda (Focus, fase 3) responde no formato esperado.
4. Confere se o CSV do Tesouro Direto baixa, tem as colunas e dado recente (ADR 0016).

Sai com código 1 se algo divergir. Só acessa https://api.bcb.gov.br,
https://olinda.bcb.gov.br (ADR 0008) e https://www.tesourotransparente.gov.br (ADR 0016).
"""

from __future__ import annotations

import json
import sys
import tempfile
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from mcp_sgs.fontes.focus import FonteFocus
from mcp_sgs.fontes.sgs import ClienteUrllib, FonteSGS, LimitadorPorMinuto, interpretar
from mcp_sgs.fontes.tesouro import FonteTesouro
from mcp_sgs.nucleo.catalogo import Periodicidade, catalogo_padrao

RAIZ = Path(__file__).resolve().parents[1]


def checar_referencias(cliente: ClienteUrllib) -> list[str]:
    problemas = []
    for arquivo in sorted((RAIZ / "testes" / "referencias").glob("sgs-*.json")):
        doc = json.loads(arquivo.read_text(encoding="utf-8"))
        resposta = cliente.get(doc["url"], 30.0)
        if resposta.status != 200:
            problemas.append(f"{arquivo.name}: HTTP {resposta.status}")
            continue
        guardado = {o.data: o.valor for o in interpretar(json.dumps(doc["dados"]).encode())}
        atual = {o.data: o.valor for o in interpretar(resposta.corpo)}
        if guardado != atual:
            diferencas = sorted(
                d for d in guardado.keys() | atual.keys() if guardado.get(d) != atual.get(d)
            )
            problemas.append(
                f"{arquivo.name}: {len(diferencas)} valores mudaram (ex.: {diferencas[:3]}). "
                "Pode ser revisão oficial: confira e atualize a referência num PR."
            )
    return problemas


def checar_catalogo(fonte: FonteSGS) -> list[str]:
    problemas = []
    hoje = datetime.now(UTC).date()
    for serie in catalogo_padrao().series:
        anos = 6 if serie.periodicidade == Periodicidade.ANUAL else 2
        inicio = hoje - timedelta(days=365 * anos)
        try:
            resultado = fonte.obter(serie.codigo, inicio, hoje)
        except Exception as erro:
            problemas.append(f"{serie.codigo}: erro {erro}")
            continue
        datas = [o.data for o in resultado.observacoes]
        if not datas:
            problemas.append(f"{serie.codigo}: sem valores nos últimos {anos} anos")
            continue
        if serie.periodicidade in (Periodicidade.MENSAL, Periodicidade.TRIMESTRAL) and any(
            d.day != 1 for d in datas
        ):
            problemas.append(
                f"{serie.codigo}: declarada {serie.periodicidade}, datas fora do dia 1"
            )
        if serie.periodicidade == Periodicidade.ANUAL and any(
            (d.month, d.day) != (1, 1) for d in datas
        ):
            problemas.append(f"{serie.codigo}: declarada anual, datas fora de 1º de janeiro")
        if serie.periodicidade == Periodicidade.DIARIA and len(datas) < 100:
            problemas.append(f"{serie.codigo}: declarada diária, só {len(datas)} valores")
        ultimo = max(datas)
        limite = {"diaria": 15, "mensal": 200, "trimestral": 300, "anual": 800}
        if (hoje - ultimo).days > limite[serie.periodicidade.value]:
            problemas.append(f"{serie.codigo}: último valor em {ultimo:%d/%m/%Y} (série parada?)")
    return problemas


def checar_focus() -> list[str]:
    hoje = datetime.now(UTC).date()
    try:
        r = FonteFocus().anuais("IPCA", hoje.year, hoje - timedelta(days=30), hoje)
    except Exception as erro:
        return [f"Focus: erro {erro}"]
    problemas = [] if r.expectativas else ["Focus: nenhuma expectativa de IPCA nos últimos 30 dias"]
    try:
        r12 = FonteFocus().inflacao_12_meses("IPCA", hoje - timedelta(days=30), hoje)
        if not r12.expectativas:
            problemas.append("Focus: nenhuma expectativa de IPCA 12 meses nos últimos 30 dias")
        rs = FonteFocus().selic_por_reuniao(None, hoje - timedelta(days=14), hoje)
        if not rs.trajetoria_ultima_coleta:
            problemas.append("Focus: nenhuma expectativa de Selic por reunião nos últimos 14 dias")
    except Exception as erro:
        problemas.append(f"Focus (ADR 0015): erro {erro}")
    return problemas


def checar_tesouro() -> list[str]:
    """ADR 0016: o CSV do Tesouro Transparente baixa, tem as colunas e dado recente."""
    with tempfile.TemporaryDirectory() as pasta:
        try:
            r = FonteTesouro(pasta=Path(pasta)).obter("Tesouro Selic")
        except Exception as erro:
            return [f"Tesouro Direto: erro {erro}"]
    hoje = datetime.now(UTC).date()
    if r.data_mais_recente is None or (hoje - r.data_mais_recente).days > 10:
        return [f"Tesouro Direto: Data Base mais recente é {r.data_mais_recente}"]
    return []


def main() -> int:
    cliente = ClienteUrllib()
    fonte = FonteSGS(cliente=cliente, limitador=LimitadorPorMinuto(limite=20))
    problemas = (
        checar_referencias(cliente) + checar_catalogo(fonte) + checar_focus() + checar_tesouro()
    )
    print(f"Checagem de {date.today():%d/%m/%Y}: {len(problemas)} problema(s).")
    for p in problemas:
        print(f"- {p}")
    return 1 if problemas else 0


if __name__ == "__main__":
    sys.exit(main())
