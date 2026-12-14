"""Testes do histórico do Copom, da agenda curada e do painel (sem rede)."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

import pytest

from mcp_sgs.nucleo.catalogo import catalogo_padrao
from mcp_sgs.nucleo.copom import (
    Agenda,
    Evento,
    RevisaoAgenda,
    agenda_padrao,
    historico_copom,
    painel_mercado,
    proximos_eventos,
)
from mcp_sgs.nucleo.fonte import ErroFonte, Observacao, ResultadoSerie
from mcp_sgs.nucleo.revisao import Verificacao
from mcp_sgs.nucleo.servico import ServicoSeries
from testes.falsos import FonteFalsa, mensal

HOJE = date(2026, 12, 13)


def diaria(trechos: list[tuple[date, date, str]]) -> list[Observacao]:
    """Meta Selic por dia corrido, como a série 432."""
    saida = []
    for ini, fim, valor in trechos:
        d = ini
        while d <= fim:
            saida.append(Observacao(data=d, valor=Decimal(valor)))
            d += timedelta(days=1)
    return saida


def agenda(*datas: date) -> Agenda:
    return Agenda(
        versao=1,
        eventos=tuple(
            Evento(data=d, tipo="copom", descricao="Reunião", fonte_url="https://exemplo")
            for d in datas
        ),
        revisao=RevisaoAgenda(status="pendente"),
    )


def servico(dados: dict[int, list[Observacao]]) -> ServicoSeries:
    return ServicoSeries(
        FonteFalsa(dados), catalogo_padrao(), hoje=lambda: HOJE, verificacao=Verificacao()
    )


def test_agenda_padrao_tem_8_reunioes_por_ano_com_fonte() -> None:
    a = agenda_padrao()
    for ano in (2026, 2027):
        datas = [e.data for e in a.eventos if e.tipo == "copom" and e.data.year == ano]
        assert len(datas) == 8 and datas == sorted(datas)
        assert all(d.weekday() == 2 for d in datas)  # decisão sempre numa quarta-feira
    assert all(e.fonte_url.startswith("https://") for e in a.eventos)


def test_proximos_eventos_e_fim_da_agenda() -> None:
    r = proximos_eventos(HOJE, "copom", 2)
    assert [e.data for e in r.eventos] == [date(2027, 1, 27), date(2027, 3, 17)]
    vazio = proximos_eventos(date(2028, 6, 1), "copom")
    assert vazio.eventos == [] and any("vai só até" in a for a in vazio.avisos)
    assert any("IBGE" in a for a in proximos_eventos(HOJE, "ipca").avisos)


def test_historico_deriva_altas_cortes_e_manutencoes() -> None:
    meta = diaria(
        [
            (date(2026, 1, 1), date(2026, 1, 29), "15.00"),
            (date(2026, 1, 30), date(2026, 3, 19), "14.75"),  # corte de 25 pb (reunião 28/01)
            (date(2026, 3, 20), date(2026, 6, 18), "14.25"),  # corte de 50 pb (reunião 18/03)
            (date(2026, 6, 19), date(2026, 12, 12), "14.25"),
        ]
    )
    reunioes = agenda(
        date(2026, 1, 28),
        date(2026, 3, 18),
        date(2026, 6, 17),
        date(2026, 9, 16),
        date(2027, 1, 27),
    )
    r = historico_copom(servico({432: meta}), date(2026, 1, 1), None, reunioes)
    tipos = [(d.tipo, d.variacao_pb, d.data_reuniao) for d in r.decisoes]
    assert tipos == [
        ("corte", -25, date(2026, 1, 28)),
        ("corte", -50, date(2026, 3, 18)),
        ("manutencao", 0, date(2026, 6, 17)),
        ("manutencao", 0, date(2026, 9, 16)),
    ]
    assert r.meta_atual == Decimal("14.25") and r.meta_atual_desde == date(2026, 3, 20)
    assert r.ciclo_atual is not None and r.ciclo_atual.tipo == "estavel"
    assert r.proxima_reuniao is not None and r.proxima_reuniao.data == date(2027, 1, 27)


def test_ciclo_de_alta_soma_pontos_base() -> None:
    meta = diaria(
        [
            (date(2026, 1, 1), date(2026, 2, 5), "10.50"),
            (date(2026, 2, 6), date(2026, 3, 20), "11.00"),
            (date(2026, 3, 21), date(2026, 12, 12), "11.75"),
        ]
    )
    r = historico_copom(servico({432: meta}), date(2026, 1, 1), None, agenda(date(2027, 1, 27)))
    assert [d.variacao_pb for d in r.decisoes] == [50, 75]
    assert r.ciclo_atual is not None
    assert (r.ciclo_atual.tipo, r.ciclo_atual.variacao_acumulada_pb) == ("alta", 125)
    assert r.decisoes[0].data_reuniao is None  # reunião fora da agenda curada


def test_painel_tem_um_item_por_indicador_com_data() -> None:
    dias = diaria([(date(2026, 12, 1), date(2026, 12, 12), "15.00")])
    dados = {
        432: dias,
        1178: diaria([(date(2026, 12, 1), date(2026, 12, 12), "14.90")]),
        12: [Observacao(data=date(2026, 12, 11), valor=Decimal("0.055131"))],
        433: mensal(date(2025, 1, 1), ["0.5"] * 23),
        13522: mensal(date(2026, 9, 1), ["4.5", "4.4", "4.3"]),
        4390: mensal(date(2025, 1, 1), ["1.2"] * 23),
        1: [Observacao(data=date(2026, 12, 12), valor=Decimal("5.40"))],
    }
    r = painel_mercado(servico(dados), None, agenda(date(2027, 1, 27)))
    por_nome = {i.indicador: i for i in r.itens}
    assert len(r.itens) == 7
    assert por_nome["Meta Selic"].valor == Decimal("15.00")
    assert por_nome["CDI ao ano (base 252)"].valor == Decimal("14.9000")
    assert por_nome["IPCA em 12 meses"].data == date(2026, 11, 1)
    assert por_nome["Juro real ex-post em 12 meses (Selic x IPCA)"].valor is not None
    assert r.proxima_reuniao_copom is not None
    assert len(r.como_citar) == 7


class FonteParcial(FonteFalsa):
    """Falha só para os códigos indicados."""

    def __init__(self, dados: dict[int, list[Observacao]], fora: set[int]) -> None:
        super().__init__(dados)
        self.fora = fora

    def obter(self, codigo: int, inicio: date, fim: date) -> ResultadoSerie:
        if codigo in self.fora:
            raise ErroFonte(f"HTTP 503 na série {codigo}")
        return super().obter(codigo, inicio, fim)


def test_painel_item_que_falha_vem_com_valor_nulo_e_erro() -> None:
    dados = {1: [Observacao(data=date(2026, 12, 12), valor=Decimal("5.40"))]}
    fonte = FonteParcial(dados, fora={432})
    srv = ServicoSeries(fonte, catalogo_padrao(), hoje=lambda: HOJE, verificacao=Verificacao())
    r = painel_mercado(srv, None, agenda(date(2027, 1, 27)))
    por_nome = {i.indicador: i for i in r.itens}
    assert len(r.itens) == 7
    meta = por_nome["Meta Selic"]
    assert meta.valor is None and meta.data is None
    assert meta.erro is not None and "503" in meta.erro
    assert meta.unidade == "% a.a."
    assert por_nome["CDI ao ano (base 252)"].unidade == "% a.a."
    assert por_nome["Dólar (venda)"].erro is None
    assert por_nome["Dólar (venda)"].valor == Decimal("5.40")


def test_painel_sem_nenhum_indicador_levanta_erro() -> None:
    codigos = {432, 1178, 12, 433, 13522, 4390, 1}
    srv = ServicoSeries(
        FonteParcial({}, fora=codigos),
        catalogo_padrao(),
        hoje=lambda: HOJE,
        verificacao=Verificacao(),
    )
    with pytest.raises(ErroFonte, match="nenhum indicador foi coletado"):
        painel_mercado(srv, None, agenda(date(2027, 1, 27)))
