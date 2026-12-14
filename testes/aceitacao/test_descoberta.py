"""Passos de descoberta.feature: buscar_serie, descrever_serie e listar_transformacoes."""

from __future__ import annotations

import re
from typing import Any

from pytest_bdd import given, parsers, scenarios, then, when

from testes.aceitacao.conftest import Mundo

scenarios("funcionalidades/descoberta.feature")


def _codigos(texto: str) -> list[int]:
    return [int(c) for c in re.findall(r"\d+", texto)]


def _serie(mundo: Mundo, codigo: int) -> dict[str, Any]:
    return next(s for s in mundo.resposta["series"] if s["codigo"] == codigo)


def _nomes_transformacoes(mundo: Mundo) -> list[str]:
    return [t["nome"] for t in mundo.resposta["transformacoes"]]


# ------------------------------------------------------------------ contexto


@given("que o catálogo curado está carregado")
def catalogo_carregado(mundo: Mundo) -> None:
    mundo.dados = {}


# --------------------------------------------------------------------- ações


@when(parsers.parse('busco o termo "{termo}"'))
def buscar(mundo: Mundo, termo: str) -> None:
    mundo.chamar("buscar_serie", {"termo": termo})


@when(parsers.parse("descrevo a série {codigo:d}"))
def descrever(mundo: Mundo, codigo: int) -> None:
    mundo.chamar("descrever_serie", {"codigo": codigo})


@when(parsers.parse("listo as transformações da série {codigo:d}"))
def listar_da_serie(mundo: Mundo, codigo: int) -> None:
    mundo.chamar("listar_transformacoes", {"codigo": codigo})


# ---------------------------------------------------------------- buscar_serie


@then(parsers.parse("recebo {quantidade:d} séries"))
def recebo_n_series(mundo: Mundo, quantidade: int) -> None:
    assert len(mundo.resposta["series"]) == quantidade


@then(parsers.parse("a primeira é a série {codigo:d}"))
def primeira_serie(mundo: Mundo, codigo: int) -> None:
    assert mundo.resposta["series"][0]["codigo"] == codigo


@then(parsers.parse('a série {codigo:d} se chama "{nome}"'))
def serie_se_chama(mundo: Mundo, codigo: int, nome: str) -> None:
    assert _serie(mundo, codigo)["nome"] == nome


@then(parsers.parse('a série {codigo:d} tem unidade "{unidade}" e periodicidade "{periodicidade}"'))
def serie_unidade_periodicidade(
    mundo: Mundo, codigo: int, unidade: str, periodicidade: str
) -> None:
    serie = _serie(mundo, codigo)
    assert serie["unidade"] == unidade
    assert serie["periodicidade"] == periodicidade


@then(
    parsers.parse(
        "o catálogo aponta a série oficial {oficial:d} como equivalente do acumulado em 12 meses"
    )
)
def equivalente_acumulado(mundo: Mundo, oficial: int) -> None:
    primeira = mundo.resposta["series"][0]
    assert primeira["equivalentes_oficiais"]["acumulado_12_meses"] == oficial


@then(parsers.parse("a lista contém as séries {codigos}"))
def lista_contem(mundo: Mundo, codigos: str) -> None:
    recebidos = {s["codigo"] for s in mundo.resposta["series"]}
    assert set(_codigos(codigos)) <= recebidos


@then(parsers.parse('a série {codigo:d} vem marcada como "{unidade}" e não como "{outra}"'))
def serie_marcada_como(mundo: Mundo, codigo: int, unidade: str, outra: str) -> None:
    assert _serie(mundo, codigo)["unidade"] == unidade != outra


@then(parsers.parse("a série {codigo:d} é descrita como prévia do IPCA"))
def serie_previa(mundo: Mundo, codigo: int) -> None:
    assert "prévia do ipca" in _serie(mundo, codigo)["notas"].lower()


@then(parsers.parse("a série {codigo:d} (INPC) é descrita como usada em reajuste de salário"))
def serie_inpc_salario(mundo: Mundo, codigo: int) -> None:
    serie = _serie(mundo, codigo)
    assert "INPC" in serie["nome"]
    assert "reajustes de salário" in serie["notas"]


@then("recebo uma lista vazia")
def lista_vazia(mundo: Mundo) -> None:
    assert mundo.resposta["series"] == []


@then("a resposta diz que nenhuma série corresponde ao termo")
def nenhuma_corresponde(mundo: Mundo) -> None:
    assert "Nenhuma série do catálogo corresponde ao termo" in mundo.resposta["observacao"]


@then("a resposta sugere usar o código direto em obter_serie")
def sugere_obter_serie(mundo: Mundo) -> None:
    assert "obter_serie direto" in mundo.resposta["observacao"]


@then("a resposta sugere reportar_lacuna")
def sugere_lacuna(mundo: Mundo) -> None:
    assert "reportar_lacuna" in mundo.resposta["observacao"]


@then(parsers.parse("recebo as séries {codigos}"))
def recebo_as_series(mundo: Mundo, codigos: str) -> None:
    assert [s["codigo"] for s in mundo.resposta["series"]] == _codigos(codigos)


@then(
    parsers.parse(
        'a série {codigo:d} é a meta definida pelo Copom, em "{unidade}", {periodicidade}'
    )
)
def serie_meta(mundo: Mundo, codigo: int, unidade: str, periodicidade: str) -> None:
    serie = _serie(mundo, codigo)
    assert "meta Selic definida pelo Copom" in serie["nome"]
    assert serie["unidade"] == unidade
    assert serie["periodicidade"] == {"diária": "diaria"}.get(periodicidade, periodicidade)


@then(parsers.parse('a série {codigo:d} é a Selic diária em "{unidade}"'))
def serie_selic_diaria(mundo: Mundo, codigo: int, unidade: str) -> None:
    serie = _serie(mundo, codigo)
    assert "Selic (taxa diária)" in serie["nome"]
    assert serie["unidade"] == unidade


@then(parsers.parse('a série {codigo:d} é a Selic acumulada no mês, em "{unidade}"'))
def serie_selic_mes(mundo: Mundo, codigo: int, unidade: str) -> None:
    serie = _serie(mundo, codigo)
    assert "Selic acumulada no mês" in serie["nome"]
    assert serie["unidade"] == unidade


@then(parsers.parse("a nota da série {codigo:d} orienta buscar a taxa efetiva nas séries {outras}"))
def nota_taxa_efetiva(mundo: Mundo, codigo: int, outras: str) -> None:
    notas = _serie(mundo, codigo)["notas"]
    assert "taxa efetivamente praticada" in notas
    assert set(_codigos(outras)) <= set(_codigos(notas))


# ------------------------------------------------------------- descrever_serie


@then("recebo erro dizendo que a série não está no catálogo curado")
def erro_fora_do_catalogo(mundo: Mundo) -> None:
    assert mundo.resultado is not None and mundo.resultado.is_error
    assert "não está no catálogo curado" in mundo.texto


@then("o erro informa que obter_serie ainda busca os valores, sem metadados revisados")
def erro_orienta_obter(mundo: Mundo) -> None:
    assert "obter_serie ainda consegue buscar os valores, sem metadados revisados" in mundo.texto


@then("nenhum metadado é inventado")
def nenhum_metadado(mundo: Mundo) -> None:
    assert mundo.resultado is not None
    assert mundo.resultado.structured_content is None


@then(parsers.parse('a unidade é "{unidade}" e a fonte primária é "{fonte}"'))
def unidade_e_fonte(mundo: Mundo, unidade: str, fonte: str) -> None:
    assert mundo.resposta["unidade"] == unidade
    assert mundo.resposta["fonte_primaria"] == fonte


@then(
    parsers.parse("a ficha registra a quebra de série de {dia} (estrutura de pesos da POF {pof})")
)
def ficha_quebra(mundo: Mundo, dia: str, pof: str) -> None:
    quebras = mundo.resposta["metodologia"]["quebras"]
    quebra = next(q for q in quebras if q["data"] == dia)
    assert f"POF {pof}" in quebra["descricao"]
    assert quebra["fonte"].startswith("https://")


@then("a ficha informa que o IBGE não revisa a variação mensal já publicada")
def ficha_nao_revisa(mundo: Mundo) -> None:
    metodologia = mundo.resposta["metodologia"]
    assert metodologia["revisavel"] is False
    assert "não revisa a variação mensal já publicada" in metodologia["sobre_revisoes"]


@then("a ficha traz a documentação oficial do IBGE")
def ficha_documentacao(mundo: Mundo) -> None:
    documentos = mundo.resposta["metodologia"]["documentacao"]
    assert documentos
    assert all(
        d.startswith(("https://www.ibge.gov.br/", "https://ftp.ibge.gov.br/")) for d in documentos
    )


@then(
    parsers.parse(
        "a ficha cita o uso legal do IPCA como índice supletivo (art. 389 do Código Civil, "
        "Lei {lei})"
    )
)
def ficha_uso_legal(mundo: Mundo, lei: str) -> None:
    usos = mundo.resposta["metodologia"]["usos_legais"]
    uso = next(u for u in usos if "supletivo" in u["descricao"])
    assert "art. 389 do Código Civil" in uso["descricao"]
    assert f"Lei {lei}" in uso["descricao"]
    assert uso["fonte"].startswith("https://www.planalto.gov.br/")


@then(parsers.parse('o nível de revisão é "{nivel}" e lista o que falta conferir'))
def nivel_revisao(mundo: Mundo, nivel: str) -> None:
    revisao = mundo.resposta["revisao"]
    assert revisao["nivel"] == nivel
    assert revisao["falta_conferir"]


# -------------------------------------------------------- listar_transformacoes


@then(parsers.parse("recebo {quantidade:d} transformações"))
def recebo_n_transformacoes(mundo: Mundo, quantidade: int) -> None:
    assert len(mundo.resposta["transformacoes"]) == quantidade


@then(parsers.re(r"estão presentes (?P<nomes>.+)"))
def estao_presentes(mundo: Mundo, nomes: str) -> None:
    esperados = set(re.findall(r"[a-z0-9_]+_[a-z0-9_]+|anualizar", nomes))
    assert esperados
    assert esperados <= set(_nomes_transformacoes(mundo))


@then(parsers.parse("{transformacao} aponta a série oficial equivalente {oficial:d}"))
def aponta_equivalente(mundo: Mundo, transformacao: str, oficial: int) -> None:
    t = next(t for t in mundo.resposta["transformacoes"] if t["nome"] == transformacao)
    assert t["serie_oficial_equivalente"] == oficial


@then(parsers.parse("recebo apenas {primeira} e {segunda}"))
def recebo_apenas(mundo: Mundo, primeira: str, segunda: str) -> None:
    assert sorted(_nomes_transformacoes(mundo)) == sorted([primeira, segunda])


@then(parsers.parse("{transformacao} não está na lista"))
def nao_esta(mundo: Mundo, transformacao: str) -> None:
    assert transformacao not in _nomes_transformacoes(mundo)
