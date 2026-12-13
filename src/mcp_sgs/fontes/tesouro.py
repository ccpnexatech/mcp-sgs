"""Adaptador das taxas e preços do Tesouro Direto (Tesouro Transparente). ADR 0016.

Desligado por padrão: o servidor só registra a ferramenta com ``MCP_SGS_TESOURO=1``.
Domínio: ``https://www.tesourotransparente.gov.br``, conjunto "Taxas dos Títulos
Ofertados pelo Tesouro Direto", licença ODbL. O arquivo é um CSV único com todo o
histórico (separador ``;``, vírgula decimal, datas dd/mm/aaaa), atualizado no primeiro
dia útil depois do fechamento do mercado secundário. O adaptador baixa o arquivo, guarda
uma cópia na pasta de cache por 12 horas e filtra em memória: nenhum texto do usuário
entra na URL.

Título numa lista fechada. Valores lidos como ``Decimal``; campo vazio vira ``None``
(título fora de oferta naquele dia), sem estimativa.
"""

from __future__ import annotations

import contextlib
import csv
import io
import os
import tempfile
import threading
import time
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from mcp_sgs.fontes.sgs import TENTATIVAS, ClienteHttp, ClienteUrllib, LimitadorPorMinuto
from mcp_sgs.nucleo.cache import pasta_padrao
from mcp_sgs.nucleo.fonte import ErroFonte, PeriodoInvalido

HOST_TESOURO = "www.tesourotransparente.gov.br"
URL_CONJUNTO = (
    f"https://{HOST_TESOURO}/ckan/dataset/taxas-dos-titulos-ofertados-pelo-tesouro-direto"
)
URL_CSV = (
    f"https://{HOST_TESOURO}/ckan/dataset/df56aa42-484a-4a59-8184-7676580c81e3/resource/"
    "796d2059-14e9-44e3-80c9-2d9e30b405c1/download/precotaxatesourodireto.csv"
)
NOME_FONTE_TESOURO = (
    "Tesouro Nacional, Tesouro Transparente: Taxas dos Títulos Ofertados pelo Tesouro Direto"
)
LICENCA_TESOURO = "ODbL-1.0 (Licença Aberta para Bases de Dados, Tesouro Transparente)"
TAMANHO_MAXIMO_CSV = 64 * 1024 * 1024  # 64 MiB: o arquivo traz o histórico inteiro
TIMEOUT_CSV_S = 60.0
TTL_ARQUIVO = timedelta(hours=12)
MAX_LINHAS = 1000
NOME_ARQUIVO_CACHE = "tesouro-direto-precotaxa.csv"

TituloTesouro = Literal[
    "Tesouro Selic",
    "Tesouro Prefixado",
    "Tesouro Prefixado com Juros Semestrais",
    "Tesouro IPCA+",
    "Tesouro IPCA+ com Juros Semestrais",
    "Tesouro IGPM+ com Juros Semestrais",
    "Tesouro Renda+ Aposentadoria Extra",
    "Tesouro Educa+",
]
TITULOS: tuple[str, ...] = (
    "Tesouro Selic",
    "Tesouro Prefixado",
    "Tesouro Prefixado com Juros Semestrais",
    "Tesouro IPCA+",
    "Tesouro IPCA+ com Juros Semestrais",
    "Tesouro IGPM+ com Juros Semestrais",
    "Tesouro Renda+ Aposentadoria Extra",
    "Tesouro Educa+",
)
COLUNAS = (
    "Tipo Titulo",
    "Data Vencimento",
    "Data Base",
    "Taxa Compra Manha",
    "Taxa Venda Manha",
    "PU Compra Manha",
    "PU Venda Manha",
    "PU Base Manha",
)


class CotacaoTesouro(BaseModel):
    model_config = ConfigDict(frozen=True)

    titulo: str
    vencimento: date
    data_base: date = Field(description="Dia a que taxas e preços se referem (manhã).")
    taxa_compra: Decimal | None = Field(description="Taxa para o investidor comprar, % a.a.")
    taxa_venda: Decimal | None = Field(description="Taxa de venda antecipada ao Tesouro, % a.a.")
    pu_compra: Decimal | None = Field(description="Preço unitário de compra, R$.")
    pu_venda: Decimal | None = Field(description="Preço unitário de venda antecipada, R$.")
    pu_base: Decimal | None = Field(description="Preço unitário base, R$.")


class RespostaTesouro(BaseModel):
    model_config = ConfigDict(frozen=True)

    titulo: str
    vencimento: date | None
    inicio: date | None
    fim: date | None
    cotacoes: list[CotacaoTesouro]
    vencimentos_disponiveis: list[date] = Field(
        description="Vencimentos do título com cotação na data mais recente do arquivo."
    )
    data_mais_recente: date | None = Field(description="Última Data Base do arquivo.")
    fonte: str
    url: str
    pagina_do_conjunto: str
    consultado_em: datetime
    do_cache: bool
    licenca: str
    avisos: list[str]
    como_citar: str


def _data(texto: str) -> date:
    dia, mes, ano = texto.strip().split("/")
    return date(int(ano), int(mes), int(dia))


def _numero(texto: str | None) -> Decimal | None:
    if texto is None:
        return None
    limpo = texto.strip()
    if not limpo:
        return None
    try:
        return Decimal(limpo.replace(".", "").replace(",", "."))
    except InvalidOperation as erro:
        raise ValueError(limpo) from erro


def _decodificar(corpo: bytes) -> str:
    try:
        return corpo.decode("utf-8-sig")
    except UnicodeDecodeError:
        return corpo.decode("latin-1")


def interpretar_csv(corpo: bytes) -> list[CotacaoTesouro]:
    if len(corpo) > TAMANHO_MAXIMO_CSV:
        raise ErroFonte("Arquivo do Tesouro Direto maior que o limite de segurança.")
    leitor = csv.DictReader(io.StringIO(_decodificar(corpo)), delimiter=";")
    cabecalho = tuple((c or "").strip() for c in (leitor.fieldnames or ()))
    if any(coluna not in cabecalho for coluna in COLUNAS):
        raise ErroFonte("Formato inesperado no arquivo do Tesouro Direto (colunas).")
    resultado: list[CotacaoTesouro] = []
    try:
        for linha in leitor:
            campos = {(k or "").strip(): v for k, v in linha.items()}
            titulo = (campos["Tipo Titulo"] or "").strip()
            if not titulo:
                continue
            resultado.append(
                CotacaoTesouro(
                    titulo=titulo,
                    vencimento=_data(campos["Data Vencimento"] or ""),
                    data_base=_data(campos["Data Base"] or ""),
                    taxa_compra=_numero(campos["Taxa Compra Manha"]),
                    taxa_venda=_numero(campos["Taxa Venda Manha"]),
                    pu_compra=_numero(campos["PU Compra Manha"]),
                    pu_venda=_numero(campos["PU Venda Manha"]),
                    pu_base=_numero(campos["PU Base Manha"]),
                )
            )
    except (ValueError, TypeError) as erro:
        raise ErroFonte("Formato inesperado no arquivo do Tesouro Direto (valores).") from erro
    if not resultado:
        raise ErroFonte("O arquivo do Tesouro Direto veio sem linhas.")
    return resultado


class FonteTesouro:
    """Baixa o CSV do Tesouro Transparente (com cópia em disco por 12 h) e filtra."""

    def __init__(
        self,
        cliente: ClienteHttp | None = None,
        pasta: Path | None = None,
        limitador: LimitadorPorMinuto | None = None,
        agora: Callable[[], datetime] = lambda: datetime.now(UTC),
        dormir: Callable[[float], None] = time.sleep,
    ) -> None:
        self._cliente = cliente or ClienteUrllib(
            frozenset({HOST_TESOURO}), tamanho_maximo=TAMANHO_MAXIMO_CSV, aceita="text/csv"
        )
        self._pasta = pasta if pasta is not None else pasta_padrao()
        self._limitador = limitador or LimitadorPorMinuto(5)
        self._agora = agora
        self._dormir = dormir
        self._trava = threading.Lock()
        self._memoria: tuple[datetime, bool, list[CotacaoTesouro]] | None = None

    @property
    def _arquivo(self) -> Path:
        return self._pasta / NOME_ARQUIVO_CACHE

    def _ler_disco(self, agora: datetime) -> tuple[datetime, bytes] | None:
        try:
            momento = datetime.fromtimestamp(self._arquivo.stat().st_mtime, UTC)
            if agora - momento > TTL_ARQUIVO:
                return None
            return momento, self._arquivo.read_bytes()
        except OSError:
            return None

    def _gravar_disco(self, corpo: bytes) -> None:
        with contextlib.suppress(OSError):
            self._pasta.mkdir(parents=True, exist_ok=True)
            descritor, temporario = tempfile.mkstemp(dir=self._pasta, suffix=".tmp")
            try:
                with os.fdopen(descritor, "wb") as saida:
                    saida.write(corpo)
                Path(temporario).replace(self._arquivo)
            finally:
                with contextlib.suppress(OSError):
                    Path(temporario).unlink()

    def _baixar(self) -> bytes:
        ultimo = "erro desconhecido"
        for tentativa in range(TENTATIVAS):
            if tentativa:
                self._dormir(2.0**tentativa)
            self._limitador.aguardar()
            try:
                resposta = self._cliente.get(URL_CSV, TIMEOUT_CSV_S)
            except OSError as erro:
                ultimo = f"falha de rede ({type(erro).__name__})"
                continue
            if resposta.status == 200:
                return resposta.corpo
            if resposta.status in (429, 500, 502, 503, 504):
                ultimo = f"HTTP {resposta.status}"
                continue
            raise ErroFonte(f"O Tesouro Transparente recusou o download (HTTP {resposta.status}).")
        raise ErroFonte(
            f"O Tesouro Transparente não respondeu após {TENTATIVAS} tentativas: {ultimo}."
        )

    def _cotacoes(self) -> tuple[datetime, bool, list[CotacaoTesouro]]:
        with self._trava:
            agora = self._agora()
            if self._memoria is not None and agora - self._memoria[0] <= TTL_ARQUIVO:
                momento, _, linhas = self._memoria
                return momento, True, linhas
            em_disco = self._ler_disco(agora)
            if em_disco is not None:
                momento, corpo = em_disco
                do_cache = True
            else:
                corpo = self._baixar()
                momento, do_cache = agora, False
                self._gravar_disco(corpo)
            linhas = interpretar_csv(corpo)
            self._memoria = (momento, do_cache, linhas)
            return momento, do_cache, linhas

    def obter(
        self,
        titulo: str,
        vencimento: date | None = None,
        inicio: date | None = None,
        fim: date | None = None,
    ) -> RespostaTesouro:
        if titulo not in TITULOS:
            raise PeriodoInvalido(f"Título fora da lista: {titulo!r}.")
        if inicio is not None and fim is not None and inicio > fim:
            raise PeriodoInvalido("A data inicial é posterior à data final.")
        momento, do_cache, todas = self._cotacoes()
        do_titulo = [c for c in todas if c.titulo == titulo]
        mais_recente = max((c.data_base for c in todas), default=None)
        vencimentos = sorted({c.vencimento for c in do_titulo if c.data_base == mais_recente})
        avisos = [
            "Taxas e preços da manhã do dia (Data Base), publicados pelo Tesouro Nacional no "
            "dia útil seguinte. Não são a cotação em tempo real do site do Tesouro Direto.",
            "Taxa de compra: o que o investidor contrata ao comprar. Taxa de venda: a usada "
            "na venda antecipada ao Tesouro. Campo vazio: título fora de oferta naquele dia.",
            "Dado público para cálculo e comparação, não recomendação de investimento.",
        ]
        if inicio is None and fim is None:
            # Sem período: a última Data Base disponível para o título.
            ultima = max((c.data_base for c in do_titulo), default=None)
            selecionadas = [c for c in do_titulo if c.data_base == ultima]
        else:
            selecionadas = [
                c
                for c in do_titulo
                if (inicio is None or c.data_base >= inicio) and (fim is None or c.data_base <= fim)
            ]
        if vencimento is not None:
            selecionadas = [c for c in selecionadas if c.vencimento == vencimento]
            if not any(c.vencimento == vencimento for c in do_titulo):
                avisos.append(
                    f"Nenhuma cotação de {titulo} com vencimento {vencimento:%d/%m/%Y} no "
                    "arquivo. Veja vencimentos_disponiveis."
                )
        selecionadas.sort(key=lambda c: (c.data_base, c.vencimento))
        if len(selecionadas) > MAX_LINHAS:
            raise PeriodoInvalido(
                f"A consulta gera {len(selecionadas)} linhas (limite {MAX_LINHAS}). "
                "Informe o vencimento ou reduza o período."
            )
        if not selecionadas:
            avisos.append("Nenhuma cotação para o título no período pedido.")
        citacao = (
            f"Fonte: {NOME_FONTE_TESOURO}, arquivo consultado em {momento:%d/%m/%Y}. "
            f"Licença ODbL. {URL_CONJUNTO}"
        )
        return RespostaTesouro(
            titulo=titulo,
            vencimento=vencimento,
            inicio=inicio,
            fim=fim,
            cotacoes=selecionadas,
            vencimentos_disponiveis=vencimentos,
            data_mais_recente=mais_recente,
            fonte=NOME_FONTE_TESOURO,
            url=URL_CSV,
            pagina_do_conjunto=URL_CONJUNTO,
            consultado_em=momento,
            do_cache=do_cache,
            licenca=LICENCA_TESOURO,
            avisos=avisos,
            como_citar=citacao,
        )
