"""Adaptador do SIDRA (IBGE) pela API ``apisidra.ibge.gov.br``. Fase 4.

Desligado por padrão: a ferramenta só é registrada com ``MCP_SGS_SIDRA=1``.
Escopo inicial: nível Brasil (``n1/all``), uma variável por consulta. Tabela,
variável e períodos são só dígitos, então nenhum texto do usuário entra na URL.

Valores especiais do SIDRA ("-", "..", "...", "X") viram None com o símbolo
preservado em ``simbolo``: o IBGE usa X para dado sigiloso e "-" para zero absoluto
sem arredondamento, por isso nada é convertido em número.
"""

from __future__ import annotations

import json
import re
import time
from collections.abc import Callable
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation

from pydantic import BaseModel, ConfigDict

from mcp_sgs.fontes.sgs import (
    TAMANHO_MAXIMO_RESPOSTA,
    TENTATIVAS,
    TIMEOUT_S,
    ClienteHttp,
    ClienteUrllib,
    LimitadorPorMinuto,
)
from mcp_sgs.nucleo.fonte import ErroFonte, PeriodoInvalido

HOST_SIDRA = "apisidra.ibge.gov.br"
NOME_FONTE_SIDRA = "IBGE, Sistema IBGE de Recuperação Automática (SIDRA)"
LICENCA_SIDRA = "Dados públicos do IBGE; cite a fonte (Lei 12.527/2011)"
_PERIODO = re.compile(r"^\d{4}(\d{2})?$")
_ROTULOS_PERIODO = (
    "Mês (Código)",
    "Trimestre (Código)",
    "Ano (Código)",
    "Trimestre Móvel (Código)",
)


class ValorSidra(BaseModel):
    model_config = ConfigDict(frozen=True)

    periodo: str
    periodo_nome: str
    valor: Decimal | None
    simbolo: str | None = None


class RespostaSidra(BaseModel):
    model_config = ConfigDict(frozen=True)

    tabela: int
    variavel: int
    variavel_nome: str
    unidade: str
    valores: list[ValorSidra]
    fonte: str
    url: str
    consultado_em: datetime
    licenca: str


def montar_url(tabela: int, variavel: int, inicio: str, fim: str) -> str:
    if tabela <= 0 or variavel <= 0:
        raise PeriodoInvalido("Tabela e variável devem ser inteiros positivos.")
    if not (_PERIODO.match(inicio) and _PERIODO.match(fim)) or len(inicio) != len(fim):
        raise PeriodoInvalido("Períodos no formato AAAA ou AAAAMM, ambos no mesmo formato.")
    if inicio > fim:
        raise PeriodoInvalido("O período inicial é posterior ao final.")
    return f"https://{HOST_SIDRA}/values/t/{tabela}/n1/all/v/{variavel}/p/{inicio}-{fim}"


def interpretar(corpo: bytes) -> tuple[str, str, list[ValorSidra]]:
    if len(corpo) > TAMANHO_MAXIMO_RESPOSTA:
        raise ErroFonte("Resposta do SIDRA maior que o limite de segurança.")
    try:
        linhas = json.loads(corpo)
        cabecalho, dados = linhas[0], linhas[1:]
        chave_periodo = next(k for k, v in cabecalho.items() if v in _ROTULOS_PERIODO)
        chave_nome = chave_periodo[:-1] + "N"
        chave_var = next(k for k, v in cabecalho.items() if v == "Variável")
        valores = []
        for linha in dados:
            bruto = str(linha["V"]).strip()
            try:
                valor: Decimal | None = Decimal(bruto)
                simbolo = None
            except InvalidOperation:
                valor, simbolo = None, bruto
            valores.append(
                ValorSidra(
                    periodo=str(linha[chave_periodo]),
                    periodo_nome=str(linha.get(chave_nome, "")),
                    valor=valor,
                    simbolo=simbolo,
                )
            )
        nome_var = str(dados[0][chave_var]) if dados else ""
        unidade = str(dados[0].get("MN", "")) if dados else ""
        return nome_var, unidade, valores
    except (ValueError, KeyError, TypeError, IndexError, StopIteration) as erro:
        raise ErroFonte("Formato inesperado na resposta do SIDRA.") from erro


class FonteSidra:
    def __init__(
        self,
        cliente: ClienteHttp | None = None,
        limitador: LimitadorPorMinuto | None = None,
        agora: Callable[[], datetime] = lambda: datetime.now(UTC),
        dormir: Callable[[float], None] = time.sleep,
    ) -> None:
        self._cliente = cliente or ClienteUrllib(frozenset({HOST_SIDRA}))
        self._limitador = limitador or LimitadorPorMinuto()
        self._agora = agora
        self._dormir = dormir

    def obter(self, tabela: int, variavel: int, inicio: str, fim: str) -> RespostaSidra:
        url = montar_url(tabela, variavel, inicio, fim)
        agora = self._agora()
        ultimo = "erro desconhecido"
        for tentativa in range(TENTATIVAS):
            if tentativa:
                self._dormir(2.0**tentativa)
            self._limitador.aguardar()
            try:
                resposta = self._cliente.get(url, TIMEOUT_S)
            except OSError as erro:
                ultimo = f"falha de rede ({type(erro).__name__})"
                continue
            if resposta.status == 200:
                nome, unidade, valores = interpretar(resposta.corpo)
                return RespostaSidra(
                    tabela=tabela,
                    variavel=variavel,
                    variavel_nome=nome,
                    unidade=unidade,
                    valores=valores,
                    fonte=NOME_FONTE_SIDRA,
                    url=url,
                    consultado_em=agora,
                    licenca=LICENCA_SIDRA,
                )
            if resposta.status in (429, 500, 502, 503, 504):
                ultimo = f"HTTP {resposta.status}"
                continue
            raise ErroFonte(f"O SIDRA recusou a consulta (HTTP {resposta.status}).")
        raise ErroFonte(f"O SIDRA não respondeu após {TENTATIVAS} tentativas: {ultimo}.")
