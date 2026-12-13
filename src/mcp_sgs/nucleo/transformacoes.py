"""Transformações como funções puras registradas por nome (Strategy).

Regras:

- Toda conta usa ``Decimal`` com 28 dígitos de precisão; nada passa por ``float``.
- O resultado é arredondado para ``CASAS_DECIMAIS`` casas (meio para cima), só no fim.
- Cada transformação declara de que tipo de série precisa (taxa ou nível), a
  periodicidade exigida e quantos períodos anteriores ao início ela consome, para
  o serviço buscar o histórico extra.
- Uma observação sem valor, ou um mês faltando na sequência, gera ``None`` naquela
  data em vez de um número inventado.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Context, Decimal, localcontext
from enum import StrEnum

from mcp_sgs.nucleo.fonte import Observacao

CASAS_DECIMAIS = 4
_QUANTUM = Decimal(1).scaleb(-CASAS_DECIMAIS)
_CEM = Decimal(100)
_UM = Decimal(1)
_CONTEXTO = Context(prec=28, rounding=ROUND_HALF_UP)


class TipoValor(StrEnum):
    """Natureza do número da série; decide quais transformações fazem sentido."""

    TAXA = "taxa"  # variação percentual por período (ex.: IPCA % a.m.)
    NIVEL = "nivel"  # nível ou número-índice (ex.: IBC-Br, saldo em R$)
    OUTRO = "outro"  # taxa anualizada, acumulado pronto, razão: sem transformação


class ErroTransformacao(ValueError):
    """Transformação incompatível com a série ou com os dados recebidos."""


@dataclass(frozen=True)
class Transformacao:
    """Metadados e função de uma transformação.

    ``periodicidades`` restringe as periodicidades aceitas (None = qualquer uma,
    respeitado ``so_mensal``). ``temas_aceitos`` restringe o tema da série no
    catálogo (None = qualquer). ``resultado`` diz a natureza do número que sai
    (None = a mesma da série de entrada). ``agrega_mensal`` marca as agregações de
    série diária em mensal (o serviço começa no dia 1 do mês e avisa mês incompleto).
    ``funcao_periodica`` recebe também a periodicidade; ``funcao_com_inflacao``
    recebe também as taxas mensais da série de inflação.
    """

    nome: str
    descricao: str
    unidade: str
    tipos_aceitos: frozenset[TipoValor]
    so_mensal: bool
    meses_anteriores: int
    funcao: Callable[[Sequence[Observacao]], list[Observacao]]
    usa_deflator: bool = False
    formula: str = ""
    quando_usar: str = ""
    periodicidades: frozenset[str] | None = None
    temas_aceitos: frozenset[str] | None = None
    resultado: TipoValor | None = None
    agrega_mensal: bool = False
    funcao_periodica: Callable[[Sequence[Observacao], str], list[Observacao]] | None = None
    funcao_com_inflacao: (
        Callable[[Sequence[Observacao], Sequence[Observacao]], list[Observacao]] | None
    ) = None


def _arredondar(valor: Decimal) -> Decimal:
    return valor.quantize(_QUANTUM, rounding=ROUND_HALF_UP)


def _indice_mes(dia: date) -> int:
    return dia.year * 12 + dia.month - 1


def _verificar_mensal(observacoes: Sequence[Observacao]) -> None:
    for obs in observacoes:
        if obs.data.day != 1:
            raise ErroTransformacao(
                "Esta transformação exige série mensal (datas no dia 1 de cada mês)."
            )
    meses = [_indice_mes(o.data) for o in observacoes]
    if len(set(meses)) != len(meses) or meses != sorted(meses):
        raise ErroTransformacao("Observações mensais repetidas ou fora de ordem.")


def variacao_percentual(observacoes: Sequence[Observacao]) -> list[Observacao]:
    """Variação % de um nível em relação à observação anterior: (x_t / x_{t-1} - 1) x 100.

    A primeira observação não tem anterior e sai com valor None.
    """
    resultado: list[Observacao] = []
    anterior: Decimal | None = None
    with localcontext(_CONTEXTO):
        for i, obs in enumerate(observacoes):
            valor: Decimal | None = None
            if i > 0 and obs.valor is not None and anterior is not None and anterior != 0:
                valor = _arredondar((obs.valor / anterior - _UM) * _CEM)
            resultado.append(Observacao(data=obs.data, valor=valor))
            anterior = obs.valor
    return resultado


def variacao_12_meses(observacoes: Sequence[Observacao]) -> list[Observacao]:
    """Variação % de um nível mensal contra o mesmo mês do ano anterior."""
    _verificar_mensal(observacoes)
    por_mes = {_indice_mes(o.data): o.valor for o in observacoes}
    resultado: list[Observacao] = []
    with localcontext(_CONTEXTO):
        for obs in observacoes:
            base = por_mes.get(_indice_mes(obs.data) - 12)
            valor: Decimal | None = None
            if obs.valor is not None and base is not None and base != 0:
                valor = _arredondar((obs.valor / base - _UM) * _CEM)
            resultado.append(Observacao(data=obs.data, valor=valor))
    return resultado


def acumulado_12_meses(observacoes: Sequence[Observacao]) -> list[Observacao]:
    """Taxa mensal acumulada em 12 meses: [prod(1 + r_k / 100) - 1] x 100, k = t-11..t.

    Exige os 12 meses consecutivos com valor; senão a data sai com None.
    """
    _verificar_mensal(observacoes)
    por_mes = {_indice_mes(o.data): o.valor for o in observacoes}
    resultado: list[Observacao] = []
    with localcontext(_CONTEXTO):
        for obs in observacoes:
            m = _indice_mes(obs.data)
            taxas = [t for k in range(m - 11, m + 1) if (t := por_mes.get(k)) is not None]
            valor: Decimal | None = None
            if len(taxas) == 12:
                fator = _UM
                for t in taxas:
                    fator *= _UM + t / _CEM
                valor = _arredondar((fator - _UM) * _CEM)
            resultado.append(Observacao(data=obs.data, valor=valor))
    return resultado


def acumulado_no_periodo(observacoes: Sequence[Observacao]) -> list[Observacao]:
    """Taxa acumulada desde a primeira observação do período até cada data.

    Valor em t: [prod(1 + r_k / 100) - 1] x 100 para k do início até t. Uma taxa
    ausente interrompe a conta: dali em diante sai None.
    """
    resultado: list[Observacao] = []
    fator: Decimal | None = _UM
    with localcontext(_CONTEXTO):
        for obs in observacoes:
            if fator is not None and obs.valor is not None:
                fator *= _UM + obs.valor / _CEM
            else:
                fator = None
            valor = None if fator is None else _arredondar((fator - _UM) * _CEM)
            resultado.append(Observacao(data=obs.data, valor=valor))
    return resultado


def numero_indice(observacoes: Sequence[Observacao]) -> list[Observacao]:
    """Número-índice encadeado a partir de taxas, com a primeira data = 100.

    I_0 = 100 e I_t = I_{t-1} x (1 + r_t / 100). A taxa da primeira data não entra
    (é a base). Uma taxa ausente interrompe o encadeamento.
    """
    resultado: list[Observacao] = []
    indice: Decimal | None = None
    with localcontext(_CONTEXTO):
        for i, obs in enumerate(observacoes):
            if i == 0:
                indice = _CEM
            elif indice is not None and obs.valor is not None:
                indice *= _UM + obs.valor / _CEM
            else:
                indice = None
            resultado.append(
                Observacao(data=obs.data, valor=None if indice is None else _arredondar(indice))
            )
    return resultado


def rebasear(observacoes: Sequence[Observacao]) -> list[Observacao]:
    """Rebaseia um nível para que a primeira observação valha 100."""
    base = observacoes[0].valor if observacoes else None
    if base is None or base == 0:
        raise ErroTransformacao("A primeira observação precisa ter valor diferente de zero.")
    with localcontext(_CONTEXTO):
        return [
            Observacao(
                data=o.data,
                valor=None if o.valor is None else _arredondar(o.valor / base * _CEM),
            )
            for o in observacoes
        ]


def deflacionar(
    nominais: Sequence[Observacao],
    taxas_inflacao: Sequence[Observacao],
    data_base: date | None = None,
) -> list[Observacao]:
    """Leva valores nominais mensais a preços de ``data_base`` (padrão: último mês).

    Monta um índice de preços encadeado a partir das taxas mensais do deflator
    (I_t = I_{t-1} x (1 + r_t / 100)) e calcula real_t = nominal_t x I_base / I_t.
    Convenção: o valor de cada mês está a preços daquele mês (índice de fim de mês).
    """
    _verificar_mensal(nominais)
    _verificar_mensal(taxas_inflacao)
    if not nominais:
        return []
    with localcontext(_CONTEXTO):
        indice: dict[int, Decimal] = {}
        nivel: Decimal | None = _CEM
        for obs in taxas_inflacao:
            if nivel is not None and obs.valor is not None:
                nivel *= _UM + obs.valor / _CEM
                indice[_indice_mes(obs.data)] = nivel
            else:
                nivel = None
        mes_base = _indice_mes(data_base or nominais[-1].data)
        if mes_base not in indice:
            raise ErroTransformacao("O deflator não cobre o mês-base pedido.")
        base = indice[mes_base]
        resultado: list[Observacao] = []
        for obs in nominais:
            i_t = indice.get(_indice_mes(obs.data))
            valor = None
            if obs.valor is not None and i_t is not None:
                valor = _arredondar(obs.valor * base / i_t)
            resultado.append(Observacao(data=obs.data, valor=valor))
    return resultado


def _media_movel(observacoes: Sequence[Observacao], janela: int) -> list[Observacao]:
    _verificar_mensal(observacoes)
    por_mes = {_indice_mes(o.data): o.valor for o in observacoes}
    resultado: list[Observacao] = []
    with localcontext(_CONTEXTO):
        for obs in observacoes:
            m = _indice_mes(obs.data)
            valores = [v for k in range(m - janela + 1, m + 1) if (v := por_mes.get(k)) is not None]
            valor = (
                _arredondar(sum(valores, Decimal(0)) / janela) if len(valores) == janela else None
            )
            resultado.append(Observacao(data=obs.data, valor=valor))
    return resultado


def media_movel_3_meses(observacoes: Sequence[Observacao]) -> list[Observacao]:
    """Média aritmética dos últimos 3 meses (t-2..t); exige os 3 com valor."""
    return _media_movel(observacoes, 3)


def media_movel_12_meses(observacoes: Sequence[Observacao]) -> list[Observacao]:
    """Média aritmética dos últimos 12 meses (t-11..t); exige os 12 com valor."""
    return _media_movel(observacoes, 12)


PERIODOS_POR_ANO = {"diaria": 252, "mensal": 12}


def anualizar(observacoes: Sequence[Observacao], periodicidade: str) -> list[Observacao]:
    """Taxa por período levada a taxa ao ano por juros compostos.

    [(1 + r / 100)^n - 1] x 100, com n = 252 para taxa diária (dias úteis, convenção
    do BCB para Selic e CDI) e n = 12 para taxa mensal.
    """
    n = PERIODOS_POR_ANO.get(periodicidade)
    if n is None:
        raise ErroTransformacao("Só é possível anualizar taxas diárias ou mensais.")
    with localcontext(_CONTEXTO):
        return [
            Observacao(
                data=o.data,
                valor=None
                if o.valor is None
                else _arredondar(((_UM + o.valor / _CEM) ** n - _UM) * _CEM),
            )
            for o in observacoes
        ]


def _por_mes(observacoes: Sequence[Observacao]) -> list[tuple[date, list[Decimal | None]]]:
    grupos: dict[date, list[Decimal | None]] = {}
    anterior: date | None = None
    for obs in observacoes:
        if anterior is not None and obs.data < anterior:
            raise ErroTransformacao("Observações diárias fora de ordem.")
        anterior = obs.data
        grupos.setdefault(date(obs.data.year, obs.data.month, 1), []).append(obs.valor)
    return list(grupos.items())


def media_mensal(observacoes: Sequence[Observacao]) -> list[Observacao]:
    """Média aritmética dos valores diários publicados em cada mês (data = dia 1)."""
    resultado: list[Observacao] = []
    with localcontext(_CONTEXTO):
        for mes, valores in _por_mes(observacoes):
            presentes = [v for v in valores if v is not None]
            valor = _arredondar(sum(presentes, Decimal(0)) / len(presentes)) if presentes else None
            resultado.append(Observacao(data=mes, valor=valor))
    return resultado


def fim_de_mes(observacoes: Sequence[Observacao]) -> list[Observacao]:
    """Último valor diário publicado em cada mês (data = dia 1 do mês)."""
    resultado: list[Observacao] = []
    for mes, valores in _por_mes(observacoes):
        presentes = [v for v in valores if v is not None]
        resultado.append(Observacao(data=mes, valor=presentes[-1] if presentes else None))
    return resultado


def acumulado_mensal(observacoes: Sequence[Observacao]) -> list[Observacao]:
    """Taxa diária composta em cada mês: [prod(1 + r_d / 100) - 1] x 100.

    Um dia sem valor deixa o mês sem valor (None), para não subestimar o acumulado.
    """
    resultado: list[Observacao] = []
    with localcontext(_CONTEXTO):
        for mes, valores in _por_mes(observacoes):
            valor: Decimal | None = None
            if valores and all(v is not None for v in valores):
                fator = _UM
                for v in valores:
                    assert v is not None  # noqa: S101
                    fator *= _UM + v / _CEM
                valor = _arredondar((fator - _UM) * _CEM)
            resultado.append(Observacao(data=mes, valor=valor))
    return resultado


def _fisher(nominal: Decimal, inflacao: Decimal) -> Decimal:
    """Taxa real pela equação de Fisher: [(1 + i) / (1 + pi) - 1] x 100, em %."""
    return ((_UM + nominal / _CEM) / (_UM + inflacao / _CEM) - _UM) * _CEM


def _fatores_12_meses(observacoes: Sequence[Observacao]) -> dict[int, Decimal]:
    """Fator acumulado em 12 meses (sem arredondar) por mês, só onde há 12 valores."""
    por_mes = {_indice_mes(o.data): o.valor for o in observacoes}
    fatores: dict[int, Decimal] = {}
    for m in por_mes:
        taxas = [t for k in range(m - 11, m + 1) if (t := por_mes.get(k)) is not None]
        if len(taxas) == 12:
            fator = _UM
            for t in taxas:
                fator *= _UM + t / _CEM
            fatores[m] = fator
    return fatores


def juro_real(nominais: Sequence[Observacao], inflacao: Sequence[Observacao]) -> list[Observacao]:
    """Juro real mensal ex-post: Fisher entre a taxa nominal do mês e a inflação do mês.

    real_t = [(1 + i_t / 100) / (1 + pi_t / 100) - 1] x 100. Nunca subtração simples.
    """
    _verificar_mensal(nominais)
    _verificar_mensal(inflacao)
    pi = {_indice_mes(o.data): o.valor for o in inflacao}
    resultado: list[Observacao] = []
    with localcontext(_CONTEXTO):
        for obs in nominais:
            p = pi.get(_indice_mes(obs.data))
            valor = None
            if obs.valor is not None and p is not None:
                valor = _arredondar(_fisher(obs.valor, p))
            resultado.append(Observacao(data=obs.data, valor=valor))
    return resultado


def juro_real_12_meses(
    nominais: Sequence[Observacao], inflacao: Sequence[Observacao]
) -> list[Observacao]:
    """Juro real ex-post em 12 meses: Fisher entre os acumulados de 12 meses.

    real_t = [prod(1 + i_k / 100) / prod(1 + pi_k / 100) - 1] x 100, k = t-11..t.
    """
    _verificar_mensal(nominais)
    _verificar_mensal(inflacao)
    resultado: list[Observacao] = []
    with localcontext(_CONTEXTO):
        f_nom = _fatores_12_meses(nominais)
        f_pi = _fatores_12_meses(inflacao)
        for obs in nominais:
            m = _indice_mes(obs.data)
            valor = None
            if m in f_nom and m in f_pi:
                valor = _arredondar((f_nom[m] / f_pi[m] - _UM) * _CEM)
            resultado.append(Observacao(data=obs.data, valor=valor))
    return resultado


def _so_para_registro(_: Sequence[Observacao]) -> list[Observacao]:
    raise ErroTransformacao("Esta transformação precisa de outra série; use o serviço.")


_NIVEL_OU_OUTRO = frozenset({TipoValor.NIVEL, TipoValor.OUTRO})
_SO_DIARIA = frozenset({"diaria"})

REGISTRO: dict[str, Transformacao] = {
    t.nome: t
    for t in (
        Transformacao(
            nome="variacao_percentual",
            descricao="Variação % em relação ao período anterior (séries em nível).",
            unidade="%",
            tipos_aceitos=frozenset({TipoValor.NIVEL}),
            so_mensal=False,
            meses_anteriores=1,
            funcao=variacao_percentual,
            formula="(x_t / x_{t-1} - 1) x 100",
            quando_usar="Quanto um nível (crédito, reservas, IBC-Br) mudou de um período ao outro.",
            resultado=TipoValor.TAXA,
        ),
        Transformacao(
            nome="variacao_12_meses",
            descricao="Variação % contra o mesmo mês do ano anterior (níveis mensais).",
            unidade="%",
            tipos_aceitos=frozenset({TipoValor.NIVEL}),
            so_mensal=True,
            meses_anteriores=12,
            funcao=variacao_12_meses,
            formula="(x_t / x_{t-12} - 1) x 100",
            quando_usar=(
                "Crescimento interanual sem efeito sazonal, ex.: saldo de crédito ou IBC-Br "
                "contra o mesmo mês do ano anterior."
            ),
            resultado=TipoValor.OUTRO,
        ),
        Transformacao(
            nome="acumulado_12_meses",
            descricao="Taxa mensal acumulada nos últimos 12 meses (juros compostos).",
            unidade="% em 12 meses",
            tipos_aceitos=frozenset({TipoValor.TAXA}),
            so_mensal=True,
            meses_anteriores=11,
            funcao=acumulado_12_meses,
            formula="[prod(1 + r_k / 100) - 1] x 100, k = t-11..t",
            quando_usar=(
                "Inflação ou juro acumulado em 12 meses, a medida usada para comparar com a "
                "meta de inflação e em reajustes anuais."
            ),
            resultado=TipoValor.OUTRO,
        ),
        Transformacao(
            nome="acumulado_no_periodo",
            descricao="Taxa acumulada do início do período pedido até cada data.",
            unidade="% acumulado no período",
            tipos_aceitos=frozenset({TipoValor.TAXA}),
            so_mensal=False,
            meses_anteriores=0,
            funcao=acumulado_no_periodo,
            formula="[prod(1 + r_k / 100) - 1] x 100, do início do período até t",
            quando_usar="Inflação no ano até agora, ou juro acumulado desde uma data qualquer.",
            resultado=TipoValor.OUTRO,
        ),
        Transformacao(
            nome="numero_indice",
            descricao="Número-índice encadeado das taxas, com a primeira data = 100.",
            unidade="índice (primeira data = 100)",
            tipos_aceitos=frozenset({TipoValor.TAXA}),
            so_mensal=False,
            meses_anteriores=0,
            funcao=numero_indice,
            formula="I_0 = 100; I_t = I_{t-1} x (1 + r_t / 100)",
            quando_usar=(
                "Pôr taxas na mesma base 100 para comparar trajetórias em gráfico, ex.: IPCA "
                "contra IGP-M em comparar_series."
            ),
            resultado=TipoValor.NIVEL,
        ),
        Transformacao(
            nome="rebasear",
            descricao="Nível rebaseado com a primeira data = 100.",
            unidade="índice (primeira data = 100)",
            tipos_aceitos=frozenset({TipoValor.NIVEL}),
            so_mensal=False,
            meses_anteriores=0,
            funcao=rebasear,
            formula="x_t / x_0 x 100",
            quando_usar="Comparar níveis de unidades diferentes (R$, US$, índice) na mesma base.",
            resultado=TipoValor.NIVEL,
        ),
        Transformacao(
            nome="deflacionar",
            descricao="Valores nominais mensais a preços do último mês, pelo deflator.",
            unidade="mesma unidade, a preços do mês-base",
            tipos_aceitos=frozenset({TipoValor.NIVEL}),
            so_mensal=True,
            meses_anteriores=0,
            funcao=_so_para_registro,
            usa_deflator=True,
            formula="real_t = nominal_t x I_base / I_t, com I encadeado das taxas do deflator",
            quando_usar=(
                "Ver valores em R$ a preços de hoje (crescimento real do crédito ou do PIB "
                "nominal). Deflator padrão: IPCA (433)."
            ),
            resultado=TipoValor.NIVEL,
        ),
        Transformacao(
            nome="media_movel_3_meses",
            descricao="Média móvel de 3 meses (taxas ou níveis mensais).",
            unidade="mesma unidade, média de 3 meses",
            tipos_aceitos=frozenset({TipoValor.TAXA, TipoValor.NIVEL}),
            so_mensal=True,
            meses_anteriores=2,
            funcao=media_movel_3_meses,
            formula="(x_{t-2} + x_{t-1} + x_t) / 3",
            quando_usar=(
                "Tirar o ruído de um mês isolado e ver a tendência recente, ex.: média de 3 "
                "meses do núcleo do IPCA."
            ),
        ),
        Transformacao(
            nome="media_movel_12_meses",
            descricao="Média móvel de 12 meses (taxas ou níveis mensais).",
            unidade="mesma unidade, média de 12 meses",
            tipos_aceitos=frozenset({TipoValor.TAXA, TipoValor.NIVEL}),
            so_mensal=True,
            meses_anteriores=11,
            funcao=media_movel_12_meses,
            formula="(x_{t-11} + ... + x_t) / 12",
            quando_usar=(
                "Tendência de longo prazo sem sazonalidade. Para taxas, a média não é o "
                "acumulado: use acumulado_12_meses para a inflação do ano."
            ),
        ),
        Transformacao(
            nome="anualizar",
            descricao="Taxa diária (base 252) ou mensal (12 meses) levada a taxa ao ano.",
            unidade="% a.a.",
            tipos_aceitos=frozenset({TipoValor.TAXA}),
            so_mensal=False,
            meses_anteriores=0,
            funcao=_so_para_registro,
            funcao_periodica=anualizar,
            periodicidades=frozenset(PERIODOS_POR_ANO),
            formula="[(1 + r / 100)^n - 1] x 100; n = 252 (diária) ou 12 (mensal)",
            quando_usar=(
                "Ler a taxa de um dia ou de um mês na escala ao ano, ex.: IPCA do mês "
                "anualizado. Para Selic mensal, a série oficial 4189 usa dias úteis do mês "
                "(base 252) e difere deste cálculo com 12 meses."
            ),
            resultado=TipoValor.OUTRO,
        ),
        Transformacao(
            nome="media_mensal",
            descricao="Série diária agregada em mensal pela média dos dias publicados.",
            unidade="mesma unidade, média do mês",
            tipos_aceitos=_NIVEL_OU_OUTRO,
            so_mensal=False,
            meses_anteriores=0,
            funcao=media_mensal,
            periodicidades=_SO_DIARIA,
            agrega_mensal=True,
            formula="média aritmética dos valores diários do mês",
            quando_usar=(
                "Dólar médio do mês ou meta Selic média, para comparar com séries mensais "
                "(IPCA, crédito) em comparar_series."
            ),
        ),
        Transformacao(
            nome="fim_de_mes",
            descricao="Série diária agregada em mensal pelo último valor publicado no mês.",
            unidade="mesma unidade, último dia útil do mês",
            tipos_aceitos=_NIVEL_OU_OUTRO,
            so_mensal=False,
            meses_anteriores=0,
            funcao=fim_de_mes,
            periodicidades=_SO_DIARIA,
            agrega_mensal=True,
            formula="último valor diário publicado no mês",
            quando_usar=(
                "Câmbio ou meta Selic de fim de período, convenção de balanços e de "
                "relatórios de mercado."
            ),
        ),
        Transformacao(
            nome="acumulado_mensal",
            descricao="Taxa diária composta dentro de cada mês (ex.: Selic ou CDI do mês).",
            unidade="% a.m.",
            tipos_aceitos=frozenset({TipoValor.TAXA}),
            so_mensal=False,
            meses_anteriores=0,
            funcao=acumulado_mensal,
            periodicidades=_SO_DIARIA,
            agrega_mensal=True,
            formula="[prod(1 + r_d / 100) - 1] x 100, dias úteis do mês",
            quando_usar=(
                "Rendimento de um mês a 100% do CDI ou da Selic. Prefira as séries oficiais "
                "4390 (Selic) e 4391 (CDI) para citar."
            ),
            resultado=TipoValor.TAXA,
        ),
        Transformacao(
            nome="juro_real",
            descricao="Juro real mensal ex-post: taxa do mês descontada a inflação do mês.",
            unidade="% a.m. real",
            tipos_aceitos=frozenset({TipoValor.TAXA}),
            so_mensal=True,
            meses_anteriores=0,
            funcao=_so_para_registro,
            funcao_com_inflacao=juro_real,
            temas_aceitos=frozenset({"juros"}),
            formula="[(1 + i_t / 100) / (1 + pi_t / 100) - 1] x 100 (Fisher)",
            quando_usar=(
                "Quanto a Selic ou o CDI do mês rendeu acima da inflação. Inflação padrão: "
                "IPCA (433); troque em serie_deflatora."
            ),
            resultado=TipoValor.TAXA,
        ),
        Transformacao(
            nome="juro_real_12_meses",
            descricao="Juro real ex-post em 12 meses: acumulado nominal contra a inflação.",
            unidade="% real em 12 meses",
            tipos_aceitos=frozenset({TipoValor.TAXA}),
            so_mensal=True,
            meses_anteriores=11,
            funcao=_so_para_registro,
            funcao_com_inflacao=juro_real_12_meses,
            temas_aceitos=frozenset({"juros"}),
            formula="[prod(1 + i_k / 100) / prod(1 + pi_k / 100) - 1] x 100, k = t-11..t",
            quando_usar=(
                "O juro real que de fato se realizou nos últimos 12 meses, ex.: Selic (4390) "
                "contra IPCA (433). Não é o juro real ex-ante, que usa a expectativa."
            ),
            resultado=TipoValor.OUTRO,
        ),
    )
}


def obter_transformacao(nome: str) -> Transformacao:
    try:
        return REGISTRO[nome]
    except KeyError:
        opcoes = ", ".join(sorted(REGISTRO))
        raise ErroTransformacao(
            f"Transformação desconhecida: {nome!r}. Opções: {opcoes}."
        ) from None
