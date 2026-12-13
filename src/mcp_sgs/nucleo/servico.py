"""Serviço do núcleo: junta catálogo, fonte e transformações numa resposta pronta.

Independente de MCP: a camada de transporte só traduz entrada e saída.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from mcp_sgs.nucleo.catalogo import Catalogo, Metodologia, Periodicidade, Serie
from mcp_sgs.nucleo.fonte import Fonte, Observacao, PeriodoInvalido, Proveniencia
from mcp_sgs.nucleo.revisao import (
    NivelRevisao,
    SituacaoRevisao,
    Verificacao,
    avaliar,
    avisos_metodologicos,
    url_metadados,
    verificacao_padrao,
)
from mcp_sgs.nucleo.transformacoes import (
    REGISTRO,
    ErroTransformacao,
    TipoValor,
    deflacionar,
    obter_transformacao,
)

MAX_OBSERVACOES = 5000
DEFLATOR_PADRAO = 433
AVISO_FORA_DO_CATALOGO = (
    "Série fora do catálogo curado: nome, unidade e periodicidade não foram revisados. "
    "Transformações não estão disponíveis para ela."
)


class Ponto(BaseModel):
    model_config = ConfigDict(frozen=True)

    data: date
    valor: Decimal | None = Field(description="Valor exato como texto decimal; null se ausente.")
    data_fim: date | None = None


class MetadadosSerie(BaseModel):
    model_config = ConfigDict(frozen=True)

    codigo: int
    nome: str
    unidade: str
    periodicidade: str
    tipo_valor: str
    fonte_primaria: str
    tema: str
    notas: str
    transformacoes_permitidas: list[str]
    equivalentes_oficiais: dict[str, int]
    revisao_metodologica: NivelRevisao = Field(
        description="pendente | verificada_automaticamente | revisada (por humano)."
    )
    revisado_por: str | None
    url_metadados: str
    metodologia: Metodologia = Field(
        description="Ficha metodológica: documentação, quebras, revisões, divulgação."
    )
    revisao: SituacaoRevisao = Field(
        description="Detalhe da revisão: checagens automáticas e o que falta conferir."
    )


class RespostaSerie(BaseModel):
    model_config = ConfigDict(frozen=True)

    codigo: int
    nome: str
    unidade: str
    periodicidade: str
    inicio: date
    fim: date
    transformacao: str | None
    observacoes: list[Ponto]
    proveniencia: list[Proveniencia]
    avisos: list[str]
    como_citar: str


def metadados(serie: Serie, verificacao: Verificacao, hoje: date) -> MetadadosSerie:
    situacao = avaliar(serie, verificacao, hoje)
    return MetadadosSerie(
        codigo=serie.codigo,
        nome=serie.nome,
        unidade=serie.unidade,
        periodicidade=serie.periodicidade.value,
        tipo_valor=serie.tipo_valor.value,
        fonte_primaria=serie.fonte_primaria,
        tema=serie.tema,
        notas=serie.notas,
        transformacoes_permitidas=serie.transformacoes_permitidas(),
        equivalentes_oficiais=dict(serie.equivalentes),
        revisao_metodologica=situacao.nivel,
        revisado_por=situacao.revisado_por,
        url_metadados=url_metadados(serie.codigo),
        metodologia=serie.metodologia,
        revisao=situacao,
    )


def _produtor(serie: Serie | None) -> str:
    """Quem produz o dado vem antes do SGS na citação (ex.: "IBGE, via ")."""
    if serie is None or serie.fonte_primaria.startswith("BCB"):
        return ""
    return f"{serie.fonte_primaria}, via "


def _menos_meses(dia: date, meses: int) -> date:
    total = dia.year * 12 + dia.month - 1 - meses
    return date(total // 12, total % 12 + 1, 1)


def _fim_do_mes(dia: date) -> date:
    seguinte = date(dia.year + dia.month // 12, dia.month % 12 + 1, 1)
    return seguinte - timedelta(days=1)


def _inicio_padrao(fim: date, periodicidade: Periodicidade | None) -> date:
    if periodicidade == Periodicidade.DIARIA:
        return fim - timedelta(days=30)
    if periodicidade == Periodicidade.ANUAL:
        return date(fim.year - 10, 1, 1)
    return _menos_meses(date(fim.year, fim.month, 1), 12)


def _recuo(periodicidade: Periodicidade, meses_anteriores: int) -> Callable[[date], date]:
    """Quanto voltar antes do início para a transformação ter histórico."""
    if meses_anteriores == 0:
        return lambda d: d
    if periodicidade == Periodicidade.MENSAL:
        return lambda d: _menos_meses(date(d.year, d.month, 1), meses_anteriores)
    if periodicidade == Periodicidade.TRIMESTRAL:
        return lambda d: _menos_meses(date(d.year, d.month, 1), 3 * meses_anteriores)
    if periodicidade == Periodicidade.ANUAL:
        return lambda d: date(d.year - meses_anteriores, 1, 1)
    return lambda d: d - timedelta(days=10 * meses_anteriores)


class ServicoSeries:
    def __init__(
        self,
        fonte: Fonte,
        catalogo: Catalogo,
        hoje: Callable[[], date] = lambda: datetime.now(UTC).date(),
        verificacao: Verificacao | None = None,
    ) -> None:
        self._fonte = fonte
        self._catalogo = catalogo
        self._hoje = hoje
        self._verificacao = verificacao if verificacao is not None else verificacao_padrao()

    @property
    def catalogo(self) -> Catalogo:
        return self._catalogo

    def hoje(self) -> date:
        return self._hoje()

    def buscar(self, termo: str, limite: int = 10) -> list[MetadadosSerie]:
        hoje = self._hoje()
        return [metadados(s, self._verificacao, hoje) for s in self._catalogo.buscar(termo, limite)]

    def descrever(self, codigo: int) -> MetadadosSerie | None:
        serie = self._catalogo.por_codigo(codigo)
        return None if serie is None else metadados(serie, self._verificacao, self._hoje())

    def obter(
        self,
        codigo: int,
        inicio: date | None = None,
        fim: date | None = None,
        transformacao: str | None = None,
        data_base: date | None = None,
        serie_deflatora: int = DEFLATOR_PADRAO,
        *,
        max_observacoes: int = MAX_OBSERVACOES,
    ) -> RespostaSerie:
        serie = self._catalogo.por_codigo(codigo)
        avisos: list[str] = []
        hoje = self._hoje()
        fim = min(fim or hoje, hoje)
        inicio = inicio or _inicio_padrao(fim, serie.periodicidade if serie else None)
        if inicio > fim:
            raise PeriodoInvalido("A data inicial é posterior à data final.")
        if transformacao in REGISTRO and REGISTRO[transformacao].agrega_mensal:
            # Agregação mensal: o mês do início entra inteiro.
            inicio = date(inicio.year, inicio.month, 1)

        if serie is None:
            avisos.append(AVISO_FORA_DO_CATALOGO)
            if transformacao:
                raise ErroTransformacao(AVISO_FORA_DO_CATALOGO)
        else:
            avisos.extend(avisos_metodologicos(serie, inicio, fim, hoje, self._verificacao))

        if transformacao is None:
            resultado = self._fonte.obter(codigo, inicio, fim)
            observacoes = list(resultado.observacoes)
            proveniencias = [resultado.proveniencia]
            unidade = serie.unidade if serie else "não informada (série fora do catálogo)"
        else:
            assert serie is not None  # garantido acima  # noqa: S101
            observacoes, proveniencias, unidade = self._transformar(
                serie, transformacao, inicio, fim, data_base, serie_deflatora, avisos
            )

        observacoes = [o for o in observacoes if inicio <= o.data <= fim]
        if len(observacoes) > max_observacoes:
            raise PeriodoInvalido(
                f"O período gera {len(observacoes)} observações (limite {max_observacoes}). "
                "Peça um período menor."
            )
        if not observacoes:
            avisos.append("O SGS não tem valores para esta série no período pedido.")
        if any(o.valor is None for o in observacoes):
            avisos.append(
                "Algumas datas saíram sem valor (null): dado ausente na fonte ou histórico "
                "insuficiente para a transformação. Nenhum valor foi estimado."
            )

        nome = serie.nome if serie else f"Série {codigo} do SGS"
        return RespostaSerie(
            codigo=codigo,
            nome=nome,
            unidade=unidade,
            periodicidade=serie.periodicidade.value if serie else "não informada",
            inicio=inicio,
            fim=fim,
            transformacao=transformacao,
            observacoes=[
                Ponto(data=o.data, valor=o.valor, data_fim=o.data_fim) for o in observacoes
            ],
            proveniencia=proveniencias,
            avisos=avisos,
            como_citar=(
                f"{_produtor(serie)}Banco Central do Brasil, SGS, série {codigo} ({nome}). "
                f"Consultado em {proveniencias[0].consultado_em:%d/%m/%Y}. Licença ODbL."
            ),
        )

    def _transformar(
        self,
        serie: Serie,
        nome: str,
        inicio: date,
        fim: date,
        data_base: date | None,
        serie_deflatora: int,
        avisos: list[str],
    ) -> tuple[list[Observacao], list[Proveniencia], str]:
        t = obter_transformacao(nome)
        if nome not in serie.transformacoes_permitidas():
            permitidas = ", ".join(serie.transformacoes_permitidas()) or "nenhuma"
            raise ErroTransformacao(
                f"A transformação {nome!r} não se aplica à série {serie.codigo} "
                f"({serie.tipo_valor.value}, {serie.periodicidade.value}). "
                f"Permitidas: {permitidas}."
            )
        if nome in serie.equivalentes:
            oficial = serie.equivalentes[nome]
            avisos.append(
                f"Existe série oficial com este cálculo: {oficial}. Prefira-a para citar; "
                "o cálculo a partir de valores arredondados pode diferir na última casa."
            )
        busca_inicio = _recuo(serie.periodicidade, t.meses_anteriores)(inicio)
        resultado = self._fonte.obter(serie.codigo, busca_inicio, fim)
        proveniencias = [resultado.proveniencia]

        if t.funcao_com_inflacao is not None:
            inflacao = self._serie_inflacao(serie_deflatora)
            taxas = self._fonte.obter(inflacao.codigo, busca_inicio, fim)
            proveniencias.append(taxas.proveniencia)
            avisos.append(
                f"Juro real calculado pela equação de Fisher contra a série {inflacao.codigo} "
                f"({inflacao.nome}). É juro real ex-post (inflação realizada), não ex-ante."
            )
            return (
                t.funcao_com_inflacao(resultado.observacoes, taxas.observacoes),
                proveniencias,
                t.unidade,
            )

        if t.agrega_mensal:
            ultimo = max((o.data for o in resultado.observacoes), default=None)
            if (
                ultimo is not None
                and _fim_do_mes(ultimo) > ultimo
                and (fim < _fim_do_mes(fim) or fim >= self._hoje())
            ):
                avisos.append(
                    f"O mês {ultimo:%m/%Y} está incompleto: o valor usa só os dias publicados "
                    f"até {ultimo:%d/%m/%Y}."
                )

        if t.funcao_periodica is not None:
            return (
                t.funcao_periodica(resultado.observacoes, serie.periodicidade.value),
                proveniencias,
                t.unidade,
            )

        if t.usa_deflator:
            deflator = self._serie_inflacao(serie_deflatora)
            nominais = [o for o in resultado.observacoes if o.data >= inicio]
            if not nominais:
                return [], proveniencias, serie.unidade
            base = data_base or max(o.data for o in nominais)
            fim_deflator = max(base, nominais[-1].data)
            ini_deflator = min(nominais[0].data, base)
            taxas = self._fonte.obter(deflator.codigo, ini_deflator, fim_deflator)
            proveniencias.append(taxas.proveniencia)
            transformadas = deflacionar(nominais, taxas.observacoes, base)
            avisos.append(
                f"Deflacionado pela série {deflator.codigo} ({deflator.nome}), a preços de "
                f"{base:%m/%Y}."
            )
            return transformadas, proveniencias, f"{serie.unidade}, a preços de {base:%m/%Y}"

        return t.funcao(resultado.observacoes), proveniencias, t.unidade

    def _serie_inflacao(self, codigo: int) -> Serie:
        serie = self._catalogo.por_codigo(codigo)
        if (
            serie is None
            or serie.tipo_valor != TipoValor.TAXA
            or serie.periodicidade != Periodicidade.MENSAL
            or serie.tema != "precos"
        ):
            raise ErroTransformacao(
                "A série de inflação (serie_deflatora) precisa estar no catálogo e ser taxa "
                "mensal de preços (ex.: 433, IPCA; 7478, IPCA-15; 189, IGP-M)."
            )
        return serie
