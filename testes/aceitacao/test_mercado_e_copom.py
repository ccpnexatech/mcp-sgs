"""Passos de mercado_e_copom.feature: painel_mercado, proximos_eventos e
historico_copom."""

from __future__ import annotations

from datetime import date
from typing import Any

from pytest_bdd import given, parsers, scenarios, then, when

from testes.aceitacao.conftest import Mundo
from testes.aceitacao.dados import mercado_sintetico

scenarios("funcionalidades/mercado_e_copom.feature")

INDICADORES = {
    "meta Selic": "Meta Selic",
    "Selic efetiva": "Selic efetiva ao ano",
    "CDI ao ano": "CDI ao ano (base 252)",
    "IPCA do mês": "IPCA do mês",
    "IPCA em 12 meses": "IPCA em 12 meses",
    "juro real": "Juro real ex-post em 12 meses (Selic x IPCA)",
    "dólar": "Dólar (venda)",
}
MENSAIS = {433, 13522, 4390}


def _itens(mundo: Mundo) -> list[dict[str, Any]]:
    itens: list[dict[str, Any]] = mundo.resposta["itens"]
    return itens


# --------------------------------------------------------------------- ações


@given("que o SGS está fora do ar")
def sgs_fora(mundo: Mundo) -> None:
    mundo.fora_do_ar = True


@when("peço o painel de mercado de hoje")
@when("peço o painel de mercado")
def pedir_painel(mundo: Mundo) -> None:
    if not mundo.fora_do_ar:
        mundo.dados = mercado_sintetico(mundo.hoje)
    mundo.chamar("painel_mercado", {"data": None})


@when(parsers.parse("consulto os próximos eventos do {tipo}"))
@when(parsers.parse("consulto os próximos eventos de {tipo}"))
def proximos(mundo: Mundo, tipo: str) -> None:
    mundo.chamar("proximos_eventos", {"tipo": tipo.lower().replace("-", "_")})


@when(parsers.parse("peço o histórico do Copom desde {ano:d}"))
def historico(mundo: Mundo, ano: int) -> None:
    mundo.dados = mercado_sintetico(mundo.hoje)
    mundo.chamar("historico_copom", {"data_inicial": f"{ano}-01-01"})


# ------------------------------------------------------------------- painel


@then(parsers.re(r"recebo (?P<lista>meta Selic, .+)"))
def recebo_indicadores(mundo: Mundo, lista: str) -> None:
    pedidos = [p.strip() for p in lista.replace(" e ", ", ").split(",")]
    assert set(pedidos) == set(INDICADORES), pedidos
    assert {i["indicador"] for i in _itens(mundo)} == set(INDICADORES.values())


@then("cada item traz valor, data de referência e proveniência")
def item_completo(mundo: Mundo) -> None:
    # A proveniência fica na lista do painel, ligada ao item pelo código da série.
    codigos_com_fonte = {p["codigo"] for p in mundo.resposta["proveniencia"]}
    for item in _itens(mundo):
        assert item["valor"] is not None, item["indicador"]
        assert item["data"] is not None, item["indicador"]
        assert item["erro"] is None, item["indicador"]
        assert item["codigo"] in codigos_com_fonte, item["indicador"]


@then("os itens mensais vêm com data anterior ao dia de hoje")
def mensais_atrasados(mundo: Mundo) -> None:
    mensais = [i for i in _itens(mundo) if i["codigo"] in MENSAIS]
    assert len(mensais) == len(MENSAIS)
    for item in mensais:
        assert date.fromisoformat(item["data"]) < mundo.hoje.replace(day=1), item["indicador"]


@then("a resposta traz a próxima reunião do Copom")
def painel_proxima_reuniao(mundo: Mundo) -> None:
    reuniao = mundo.resposta["proxima_reuniao_copom"]
    assert reuniao is not None and reuniao["tipo"] == "copom"
    assert date.fromisoformat(reuniao["data"]) >= mundo.hoje


@then(
    "a resposta deve sinalizar falha total ao cliente automatizado ou cada item deve vir com "
    "valor nulo e o erro preenchido"
)
def falha_total_sinalizada(mundo: Mundo) -> None:
    resultado = mundo.resultado
    assert resultado is not None
    if resultado.is_error:
        assert "nenhum indicador foi coletado" in mundo.texto
        return
    itens = _itens(mundo)
    assert len(itens) == len(INDICADORES)
    for item in itens:
        assert item["valor"] is None and item["erro"], item["indicador"]


@then("os avisos não podem ser o único sinal de que nada foi coletado")
def avisos_nao_bastam(mundo: Mundo) -> None:
    resultado = mundo.resultado
    assert resultado is not None
    conteudo = resultado.structured_content
    sinal_estruturado = conteudo is not None and any(
        i.get("erro") for i in conteudo.get("itens", [])
    )
    assert resultado.is_error or sinal_estruturado


@then("a resposta avisa que juro real ex-ante contra o Focus não entra no painel")
def avisa_ex_ante(mundo: Mundo) -> None:
    assert "Juro real ex-ante (contra a expectativa do Focus) não entra no painel" in (
        mundo.avisos()
    )


@then("a resposta avisa que índices mensais saem semanas depois do mês de referência")
def avisa_mensais(mundo: Mundo) -> None:
    assert "índices mensais saem semanas depois do mês de referência" in mundo.avisos()


# ------------------------------------------------------------------- agenda


@then(parsers.parse("o primeiro evento é {dia}, descrito como reunião de {descricao}"))
def primeiro_evento(mundo: Mundo, dia: str, descricao: str) -> None:
    evento = mundo.resposta["eventos"][0]
    assert evento["data"] == dia
    assert f"Reunião do Copom ({descricao})" == evento["descricao"]


@then("a resposta traz a URL da fonte de cada data")
def url_de_cada_data(mundo: Mundo) -> None:
    eventos = mundo.resposta["eventos"]
    assert eventos
    assert all(e["fonte_url"].startswith("https://") for e in eventos)


@then("a resposta avisa que a agenda foi curada à mão e não está revisada")
def agenda_a_mao(mundo: Mundo) -> None:
    avisos = mundo.avisos()
    assert "Agenda curada à mão" in avisos
    assert "ainda sem revisão" in avisos


@then("a resposta avisa que reuniões extraordinárias não estão previstas")
def extraordinarias(mundo: Mundo) -> None:
    assert "reuniões extraordinárias não estão previstas" in mundo.avisos()


@then(parsers.parse("a resposta informa até quando a agenda vai ({dia})"))
def agenda_vai_ate(mundo: Mundo, dia: str) -> None:
    assert mundo.resposta["agenda_vai_ate"] == dia


@then("recebo lista vazia")
def lista_vazia(mundo: Mundo) -> None:
    assert mundo.resposta["eventos"] == []


@then("a resposta avisa que as datas de IPCA e IPCA-15 ainda não estão na agenda")
def sem_ipca(mundo: Mundo) -> None:
    assert "datas de divulgação do IPCA e do IPCA-15 ainda não estão na agenda" in (mundo.avisos())


@then("a resposta orienta consultar o calendário do IBGE")
def calendario_ibge(mundo: Mundo) -> None:
    assert "calendário do IBGE" in mundo.avisos()


# ---------------------------------------------------------------- histórico


@then("recebo as decisões em pontos-base, com alta, corte ou manutenção")
def decisoes_pb(mundo: Mundo) -> None:
    decisoes = mundo.resposta["decisoes"]
    assert decisoes
    assert {d["tipo"] for d in decisoes} == {"alta", "corte", "manutencao"}
    for d in decisoes:
        assert isinstance(d["variacao_pb"], int)
        assert (d["variacao_pb"] > 0) == (d["tipo"] == "alta")
        assert (d["variacao_pb"] == 0) == (d["tipo"] == "manutencao")


@then("recebo a meta atual e desde quando vale")
def meta_atual(mundo: Mundo) -> None:
    r = mundo.resposta
    assert r["meta_atual"] is not None
    assert r["meta_atual_desde"] is not None


@then("recebo o ciclo atual e a próxima reunião")
def ciclo_e_reuniao(mundo: Mundo) -> None:
    r = mundo.resposta
    assert r["ciclo_atual"] is not None
    assert r["proxima_reuniao"] is not None
    assert date.fromisoformat(r["proxima_reuniao"]["data"]) >= mundo.hoje


@then(parsers.parse("a resposta avisa que manutenções só aparecem de {ano:d} em diante"))
def manutencoes_desde(mundo: Mundo, ano: int) -> None:
    avisos = mundo.avisos()
    assert "Manutenções só aparecem para reuniões da agenda curada" in avisos
    assert f"de 01/{ano}" in avisos
