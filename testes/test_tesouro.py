"""Testes do adaptador do Tesouro Direto (ADR 0016), sem rede.

O CSV abaixo é fictício: imita o formato do arquivo oficial (separador ';', vírgula
decimal, datas dd/mm/aaaa), mas os números não são cotações reais.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import anyio
import pytest

from mcp_sgs.fontes.sgs import ClienteUrllib, LimitadorPorMinuto, RespostaHttp
from mcp_sgs.fontes.tesouro import URL_CSV, FonteTesouro, interpretar_csv
from mcp_sgs.nucleo.fonte import ErroFonte, PeriodoInvalido
from mcp_sgs.nucleo.lacunas import RegistroLacunas
from mcp_sgs.servidor import criar_servidor
from testes.falsos import FonteFalsa

CABECALHO = (
    "Tipo Titulo;Data Vencimento;Data Base;Taxa Compra Manha;Taxa Venda Manha;"
    "PU Compra Manha;PU Venda Manha;PU Base Manha\n"
)
CSV = (
    CABECALHO
    + "Tesouro IPCA+;15/05/2035;10/12/2026;7,10;7,22;2.345,67;2.320,11;2.319,90\n"
    + "Tesouro IPCA+;15/08/2050;10/12/2026;7,05;7,17;1.012,34;1.001,00;1.000,80\n"
    + "Tesouro IPCA+;15/05/2035;09/12/2026;7,08;7,20;2.350,00;2.324,00;2.323,80\n"
    + "Tesouro Selic;01/03/2029;10/12/2026;0,05;0,07;17.000,12;16.990,00;16.989,50\n"
    + "Tesouro Prefixado;01/01/2027;10/12/2026;;13,90;;987,65;987,40\n"
).encode("latin-1")

AGORA = datetime(2026, 12, 11, 12, 0, tzinfo=UTC)


class Cliente:
    def __init__(self, respostas: list[RespostaHttp]) -> None:
        self.respostas = respostas
        self.urls: list[str] = []

    def get(self, url: str, timeout: float) -> RespostaHttp:
        self.urls.append(url)
        return self.respostas.pop(0)


def fonte(cliente: Cliente, pasta: Path, agora: datetime = AGORA) -> FonteTesouro:
    return FonteTesouro(
        cliente, pasta, LimitadorPorMinuto(1000), agora=lambda: agora, dormir=lambda _s: None
    )


def test_interpretar_csv_decimal_e_vazio() -> None:
    linhas = interpretar_csv(CSV)
    assert len(linhas) == 5
    primeira = linhas[0]
    assert primeira.titulo == "Tesouro IPCA+" and primeira.vencimento == date(2035, 5, 15)
    assert primeira.taxa_compra == Decimal("7.10") and primeira.pu_compra == Decimal("2345.67")
    prefixado = linhas[-1]
    assert prefixado.taxa_compra is None and prefixado.taxa_venda == Decimal("13.90")


def test_interpretar_csv_utf8_com_bom() -> None:
    assert len(interpretar_csv(b"\xef\xbb\xbf" + CSV.decode("latin-1").encode())) == 5


def test_formato_inesperado() -> None:
    with pytest.raises(ErroFonte, match="colunas"):
        interpretar_csv(b"a;b;c\n1;2;3\n")
    with pytest.raises(ErroFonte, match="valores"):
        interpretar_csv((CABECALHO + "Tesouro Selic;xx;10/12/2026;1;1;1;1;1\n").encode())
    with pytest.raises(ErroFonte, match="sem linhas"):
        interpretar_csv(CABECALHO.encode())


def test_sem_datas_devolve_a_mais_recente(tmp_path: Path) -> None:
    cliente = Cliente([RespostaHttp(200, CSV)])
    r = fonte(cliente, tmp_path).obter("Tesouro IPCA+")
    assert {c.data_base for c in r.cotacoes} == {date(2026, 12, 10)}
    assert [c.vencimento for c in r.cotacoes] == [date(2035, 5, 15), date(2050, 8, 15)]
    assert r.vencimentos_disponiveis == [date(2035, 5, 15), date(2050, 8, 15)]
    assert r.data_mais_recente == date(2026, 12, 10)
    assert cliente.urls == [URL_CSV] and r.do_cache is False
    assert "ODbL" in r.licenca and "Tesouro Transparente" in r.como_citar
    assert any("não recomendação" in a for a in r.avisos)


def test_periodo_e_vencimento(tmp_path: Path) -> None:
    r = fonte(Cliente([RespostaHttp(200, CSV)]), tmp_path).obter(
        "Tesouro IPCA+", date(2035, 5, 15), date(2026, 12, 1), date(2026, 12, 31)
    )
    assert [c.data_base for c in r.cotacoes] == [date(2026, 12, 9), date(2026, 12, 10)]


def test_vencimento_inexistente_avisa(tmp_path: Path) -> None:
    r = fonte(Cliente([RespostaHttp(200, CSV)]), tmp_path).obter("Tesouro Selic", date(2030, 1, 1))
    assert not r.cotacoes and any("vencimentos_disponiveis" in a for a in r.avisos)


def test_lista_fechada_e_periodo(tmp_path: Path) -> None:
    f = fonte(Cliente([]), tmp_path)
    with pytest.raises(PeriodoInvalido):
        f.obter("Tesouro Bitcoin")
    with pytest.raises(PeriodoInvalido):
        f.obter("Tesouro Selic", None, date(2026, 2, 1), date(2026, 1, 1))


def test_cache_em_disco_evita_novo_download(tmp_path: Path) -> None:
    fonte(Cliente([RespostaHttp(200, CSV)]), tmp_path).obter("Tesouro Selic")
    assert (tmp_path / "tesouro-direto-precotaxa.csv").exists()
    cliente = Cliente([])
    r = fonte(cliente, tmp_path, datetime.now(UTC)).obter("Tesouro Selic")
    assert cliente.urls == [] and r.do_cache is True


def test_cache_vencido_baixa_de_novo(tmp_path: Path) -> None:
    fonte(Cliente([RespostaHttp(200, CSV)]), tmp_path).obter("Tesouro Selic")
    cliente = Cliente([RespostaHttp(200, CSV)])
    fonte(cliente, tmp_path, datetime.now(UTC) + timedelta(hours=13)).obter("Tesouro Selic")
    assert cliente.urls == [URL_CSV]


def test_retentativa_e_recusa(tmp_path: Path) -> None:
    cliente = Cliente([RespostaHttp(503, b""), RespostaHttp(200, CSV)])
    fonte(cliente, tmp_path).obter("Tesouro Selic")
    assert len(cliente.urls) == 2
    with pytest.raises(ErroFonte, match="HTTP 302"):
        fonte(Cliente([RespostaHttp(302, b"")]), tmp_path / "outra").obter("Tesouro Selic")


def test_cliente_padrao_so_fala_com_o_tesouro() -> None:
    with pytest.raises(ErroFonte, match="Domínio"):
        ClienteUrllib(frozenset({"www.tesourotransparente.gov.br"})).get(
            "https://api.bcb.gov.br/x", 1.0
        )


def test_ferramenta_so_com_tesouro_ligado(tmp_path: Path) -> None:
    async def _nomes(srv: Any) -> set[str]:
        return {t.name for t in await srv.list_tools()}

    desligado = criar_servidor(fonte=FonteFalsa({}), lacunas=RegistroLacunas(pasta=tmp_path))
    assert "obter_tesouro_direto" not in anyio.run(_nomes, desligado)
    ligado = criar_servidor(
        fonte=FonteFalsa({}),
        lacunas=RegistroLacunas(pasta=tmp_path),
        tesouro=fonte(Cliente([RespostaHttp(200, CSV)]), tmp_path),
    )
    assert "obter_tesouro_direto" in anyio.run(_nomes, ligado)

    async def _chamar() -> Any:
        return await ligado.call_tool("obter_tesouro_direto", {"titulo": "Tesouro Selic"})

    r = anyio.run(_chamar)
    assert r.structured_content["cotacoes"][0]["taxa_compra"] == "0.05"
