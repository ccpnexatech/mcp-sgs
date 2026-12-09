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
    nome: str
    descricao: str
    unidade: str
    tipos_aceitos: frozenset[TipoValor]
    so_mensal: bool
    meses_anteriores: int
    funcao: Callable[[Sequence[Observacao]], list[Observacao]]
    usa_deflator: bool = False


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


def _so_para_registro(_: Sequence[Observacao]) -> list[Observacao]:
    raise ErroTransformacao("Deflação precisa da série deflatora; use deflacionar().")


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
        ),
        Transformacao(
            nome="variacao_12_meses",
            descricao="Variação % contra o mesmo mês do ano anterior (níveis mensais).",
            unidade="%",
            tipos_aceitos=frozenset({TipoValor.NIVEL}),
            so_mensal=True,
            meses_anteriores=12,
            funcao=variacao_12_meses,
        ),
        Transformacao(
            nome="acumulado_12_meses",
            descricao="Taxa mensal acumulada nos últimos 12 meses (juros compostos).",
            unidade="% em 12 meses",
            tipos_aceitos=frozenset({TipoValor.TAXA}),
            so_mensal=True,
            meses_anteriores=11,
            funcao=acumulado_12_meses,
        ),
        Transformacao(
            nome="acumulado_no_periodo",
            descricao="Taxa acumulada do início do período pedido até cada data.",
            unidade="% acumulado no período",
            tipos_aceitos=frozenset({TipoValor.TAXA}),
            so_mensal=False,
            meses_anteriores=0,
            funcao=acumulado_no_periodo,
        ),
        Transformacao(
            nome="numero_indice",
            descricao="Número-índice encadeado das taxas, com a primeira data = 100.",
            unidade="índice (primeira data = 100)",
            tipos_aceitos=frozenset({TipoValor.TAXA}),
            so_mensal=False,
            meses_anteriores=0,
            funcao=numero_indice,
        ),
        Transformacao(
            nome="rebasear",
            descricao="Nível rebaseado com a primeira data = 100.",
            unidade="índice (primeira data = 100)",
            tipos_aceitos=frozenset({TipoValor.NIVEL}),
            so_mensal=False,
            meses_anteriores=0,
            funcao=rebasear,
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
