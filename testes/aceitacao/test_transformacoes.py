"""Passos de transformacoes.feature: listar_transformacoes, resumir_serie,
comparar_series e obter_serie fora do catálogo."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

from pytest_bdd import parsers, scenarios, then, when

from testes.aceitacao.conftest import Mundo
from testes.aceitacao.dados import carregar_referencia, ipca_gravado

scenarios("funcionalidades/transformacoes.feature")

# Os dados gravados vão até 12/2024: o "hoje" desses cenários é o fim de 2024.
FIM_GRAVACAO = date(2024, 12, 31)


def _transformacao(mundo: Mundo, nome: str) -> dict[str, Any]:
    return next(t for t in mundo.resposta["transformacoes"] if t["nome"] == nome)


# --------------------------------------------------------------------- ações


@when("listo todas as transformações")
def listar_todas(mundo: Mundo) -> None:
    mundo.chamar("listar_transformacoes", {"codigo": None})


@when(parsers.parse("listo as transformações da série {codigo:d}"))
def listar_da_serie(mundo: Mundo, codigo: int) -> None:
    mundo.chamar("listar_transformacoes", {"codigo": codigo})


@when(parsers.parse('resumo a série {codigo:d} com a transformação "{transformacao}"'))
def resumir(mundo: Mundo, codigo: int, transformacao: str) -> None:
    mundo.dados = ipca_gravado()
    mundo.hoje = FIM_GRAVACAO
    mundo.chamar("resumir_serie", {"codigo": codigo, "transformacao": transformacao})


@when(
    parsers.parse(
        "comparo a série {codigo:d} com {transformacao} contra a série oficial {oficial:d}"
    )
)
def comparar(mundo: Mundo, codigo: int, transformacao: str, oficial: int) -> None:
    mundo.dados = ipca_gravado()
    mundo.hoje = FIM_GRAVACAO
    mundo.chamar(
        "comparar_series",
        {"codigos": [codigo, oficial], "transformacoes": [transformacao, None]},
    )


@when(parsers.parse("peço valores da série {codigo:d}"))
def obter_fora(mundo: Mundo, codigo: int) -> None:
    mundo.dados = {codigo: carregar_referencia("sgs-433-2023-2024.json")}
    mundo.hoje = FIM_GRAVACAO
    mundo.chamar("obter_serie", {"codigo": codigo})


# ------------------------------------------------------------- catálogo


@then(parsers.parse("recebo {quantidade:d} transformações"))
def recebo_n(mundo: Mundo, quantidade: int) -> None:
    assert len(mundo.resposta["transformacoes"]) == quantidade


@then("cada uma traz nome, fórmula, quando usar, unidade do resultado e tipos de série aceitos")
def autoexplicativas(mundo: Mundo) -> None:
    for t in mundo.resposta["transformacoes"]:
        for campo in ("nome", "formula", "quando_usar", "unidade_resultado", "tipos_de_serie"):
            assert t[campo], (t["nome"], campo)


@then("acumulado_12_meses avisa que usa juros compostos")
def avisa_compostos(mundo: Mundo) -> None:
    assert "juros compostos" in _transformacao(mundo, "acumulado_12_meses")["descricao"]


@then("media_movel_12_meses avisa que a média não é o acumulado")
def avisa_media(mundo: Mundo) -> None:
    assert (
        "a média não é o acumulado" in _transformacao(mundo, "media_movel_12_meses")["quando_usar"]
    )


@then(parsers.parse("anualizar avisa que difere da série oficial {oficial:d} para Selic mensal"))
def avisa_anualizar(mundo: Mundo, oficial: int) -> None:
    texto = _transformacao(mundo, "anualizar")["quando_usar"]
    assert "Para Selic mensal" in texto
    assert f"série oficial {oficial}" in texto
    assert "difere" in texto


@then(parsers.parse("{transformacao} aponta a série oficial {oficial:d}"))
def aponta(mundo: Mundo, transformacao: str, oficial: int) -> None:
    assert _transformacao(mundo, transformacao)["serie_oficial_equivalente"] == oficial


# ------------------------------------------------------------ resumir_serie


@then("recebo último valor, data, mínimo, máximo, média e mediana do período")
def resumo_estatisticas(mundo: Mundo) -> None:
    r = mundo.resposta
    assert r["ultimo"]["valor"] is not None and r["ultimo"]["data"]
    for campo in ("minimo", "maximo"):
        assert r[campo]["valor"] is not None
    assert r["media"] is not None and r["mediana"] is not None


@then("recebo o acumulado em 12 meses e a variação no período")
def resumo_acumulado(mundo: Mundo) -> None:
    r = mundo.resposta
    assert r["ultimos_12_meses"] is not None
    assert r["variacao_no_periodo"] is not None or r["acumulado_no_periodo"] is not None


@then("recebo a citação da fonte e a data da consulta")
def resumo_citacao(mundo: Mundo) -> None:
    r = mundo.resposta
    assert "Banco Central do Brasil, SGS, série" in r["como_citar"]
    assert "Consultado em" in r["como_citar"]
    assert all(p["consultado_em"] for p in r["proveniencia"])


@then("o resultado não difere do IBGE além do arredondamento")
def resumo_bate_ibge(mundo: Mundo) -> None:
    ultimo = mundo.resposta["ultimo"]
    oficial = {o.data: o.valor for o in carregar_referencia("sgs-13522-2023-2024.json")}
    esperado = oficial[date.fromisoformat(ultimo["data"])]
    assert esperado is not None
    assert abs(Decimal(ultimo["valor"]) - esperado) <= Decimal("0.01")


# ---------------------------------------------------------- comparar_series


@then(parsers.parse("a diferença fica dentro de {limite} p.p."))
def diferenca_dentro(mundo: Mundo, limite: str) -> None:
    maximo = Decimal(limite.replace(",", "."))
    linhas = mundo.resposta["linhas"]
    assert linhas
    for linha in linhas:
        calculado, oficial = (Decimal(v) for v in linha["valores"])
        assert abs(calculado - oficial) <= maximo, linha["data"]


@then("a resposta informa que a diferença vem do arredondamento das variações mensais")
def diferenca_arredondamento(mundo: Mundo) -> None:
    avisos = " ".join(mundo.resposta["avisos"])
    assert "série oficial com este cálculo: 13522" in avisos
    assert "valores arredondados" in avisos


# ------------------------------------------------- obter_serie fora do catálogo


@then("recebo os valores, se existirem")
def recebo_valores(mundo: Mundo) -> None:
    assert mundo.resposta["observacoes"]


@then("recebo um aviso de que a série não está no catálogo")
def aviso_fora(mundo: Mundo) -> None:
    assert any("fora do catálogo" in a for a in mundo.resposta["avisos"])


@then("nenhuma transformação é aplicada")
def sem_transformacao(mundo: Mundo) -> None:
    assert mundo.resposta["transformacao"] is None
