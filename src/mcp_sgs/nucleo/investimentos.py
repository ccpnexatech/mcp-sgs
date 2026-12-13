"""Simulação de renda fixa no histórico e taxa equivalente entre isento e tributado.

Tudo com dado público do SGS e regras de tributação de catalogo/tributacao.yaml
(ADR 0014). É cálculo de referência, nunca recomendação de investimento.

Convenções:

- Pós-fixado (% do CDI ou da Selic): fator diário 1 + p x r_d, em cada dia útil d
  com data_aplicacao <= d < data_resgate (a taxa do dia da aplicação rende, a do
  dia do resgate não).
- Prefixado: (1 + i)^(du / 252), com du = dias úteis do mesmo intervalo, contados
  pelas datas publicadas do CDI (série 12).
- IPCA+: IPCA pró-rata por dias corridos de cada mês do intervalo, vezes
  (1 + juro real)^(du / 252). Títulos reais usam VNA e IPCA projetado; aqui só entra
  IPCA já divulgado.
- Poupança: encadeia a rentabilidade oficial de cada aniversário (série 195).
- IOF sobre o rendimento antes de 30 dias corridos; IR sobre o rendimento menos o
  IOF, pela faixa de dias corridos. Valores em dinheiro arredondados para centavos
  só no fim.
"""

from __future__ import annotations

from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Context, Decimal, localcontext
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from mcp_sgs.nucleo.fonte import PeriodoInvalido, Proveniencia
from mcp_sgs.nucleo.servico import RespostaSerie, ServicoSeries
from mcp_sgs.nucleo.transformacoes import ErroTransformacao
from mcp_sgs.nucleo.tributacao import Tributacao, tributacao_padrao

Indexador = Literal["cdi", "selic", "prefixado", "ipca", "poupanca"]

SERIE_CDI = 12
SERIE_SELIC = 11
SERIE_IPCA = 433
SERIE_POUPANCA = 195
MAX_OBS = 12000
INICIO_DO_REAL = date(1994, 7, 1)
INICIO_POUPANCA_NOVA = date(2012, 5, 4)
LIMITE_SELIC_POUPANCA = Decimal("8.5")

_CTX = Context(prec=28, rounding=ROUND_HALF_UP)
_UM = Decimal(1)
_CEM = Decimal(100)
_DU_ANO = Decimal(252)
_Q4 = Decimal("0.0001")
_CENTAVO = Decimal("0.01")

AVISO_NAO_RECOMENDACAO = (
    "Cálculo com dados públicos do Banco Central e regras tributárias em vigor, para fins "
    "educativos. Não é recomendação de investimento nem garante rentabilidade futura; "
    "rentabilidade passada não se repete necessariamente."
)


def _q(valor: Decimal, quantum: Decimal = _Q4) -> Decimal:
    return valor.quantize(quantum, rounding=ROUND_HALF_UP)


def _pot(base: Decimal, expoente: Decimal) -> Decimal:
    """base^expoente para expoente fracionário, em precisão de 28 dígitos."""
    if expoente == 0:
        return _UM
    return (base.ln() * expoente).exp()


class Tributos(BaseModel):
    model_config = ConfigDict(frozen=True)

    dias_corridos: int
    percentual_iof: int = Field(description="% do rendimento devido de IOF (zero após 29 dias).")
    iof: Decimal
    aliquota_ir: Decimal = Field(description="Alíquota de IR aplicada, em %; zero se isento.")
    ir: Decimal
    isento_ir: bool
    fontes_legais: list[str]


def calcular_tributos(
    rendimento_bruto: Decimal,
    dias_corridos: int,
    isento_ir: bool,
    sem_iof: bool = False,
    regras: Tributacao | None = None,
) -> Tributos:
    """IOF e IR sobre o rendimento, em reais arredondados para centavos."""
    regras = regras or tributacao_padrao()
    ganho = max(rendimento_bruto, Decimal(0))
    pct_iof = 0 if sem_iof else regras.percentual_iof(dias_corridos)
    with localcontext(_CTX):
        iof = _q(ganho * pct_iof / _CEM, _CENTAVO)
        aliquota = Decimal(0) if isento_ir else regras.aliquota_ir(dias_corridos)
        ir = _q((ganho - iof) * aliquota / _CEM, _CENTAVO)
    fontes = [f"IR: {regras.ir_regressivo.fonte} ({regras.ir_regressivo.url})"]
    if not sem_iof:
        fontes.append(f"IOF: {regras.iof_regressivo.fonte} ({regras.iof_regressivo.url})")
    return Tributos(
        dias_corridos=dias_corridos,
        percentual_iof=pct_iof,
        iof=iof,
        aliquota_ir=aliquota,
        ir=ir,
        isento_ir=isento_ir,
        fontes_legais=fontes,
    )


# ------------------------------------------------------------------ simulação


class ComparacaoPoupanca(BaseModel):
    model_config = ConfigDict(frozen=True)

    valor_final: Decimal = Field(description="Poupança no mesmo período (isenta, sem IOF).")
    rentabilidade_pct: Decimal
    aniversarios: int = Field(description="Meses completos creditados.")
    diferenca_liquida: Decimal = Field(description="Valor líquido da simulação menos a poupança.")


class SimulacaoRendaFixa(BaseModel):
    model_config = ConfigDict(frozen=True)

    indexador: str
    taxa: Decimal | None = Field(
        description="% do indexador (cdi, selic) ou % a.a. (prefixado, juro real do ipca)."
    )
    isento_ir: bool
    data_aplicacao: date
    data_resgate: date
    dias_corridos: int
    dias_uteis: int
    valor_aplicado: Decimal
    valor_bruto: Decimal
    rendimento_bruto: Decimal
    tributos: Tributos
    valor_liquido: Decimal
    rentabilidade_bruta_pct: Decimal
    rentabilidade_liquida_pct: Decimal
    rentabilidade_liquida_ao_ano_pct: Decimal | None = Field(
        description="Líquida anualizada na base 252 dias úteis; null com menos de 1 dia útil."
    )
    ipca_no_periodo_pct: Decimal | None = Field(
        description="IPCA pró-rata no mesmo período; null se algum mês ainda não saiu."
    )
    rentabilidade_real_liquida_pct: Decimal | None = Field(
        description="Líquida descontado o IPCA do período, pela equação de Fisher."
    )
    poupanca: ComparacaoPoupanca | None
    regra: str
    proveniencia: list[Proveniencia]
    avisos: list[str]
    como_citar: list[str]


def _meses(inicio: date, fim: date) -> list[tuple[date, int, int]]:
    """(mês, dias do intervalo [inicio, fim) naquele mês, dias do mês)."""
    saida = []
    m = date(inicio.year, inicio.month, 1)
    while m < fim:
        seguinte = date(m.year + m.month // 12, m.month % 12 + 1, 1)
        ini, fim_m = max(inicio, m), min(fim, seguinte)
        saida.append((m, (fim_m - ini).days, (seguinte - m).days))
        m = seguinte
    return saida


def _fator_ipca(
    servico: ServicoSeries, inicio: date, fim: date
) -> tuple[Decimal | None, str | None, RespostaSerie | None]:
    meses = _meses(inicio, fim)
    if not meses:
        return _UM, None, None
    r = servico.obter(SERIE_IPCA, meses[0][0], meses[-1][0])
    por_mes = {p.data: p.valor for p in r.observacoes}
    fator = _UM
    with localcontext(_CTX):
        for mes, dias, dias_mes in meses:
            taxa = por_mes.get(mes)
            if taxa is None:
                return None, f"{mes:%m/%Y}", r
            fator *= _pot(_UM + taxa / _CEM, Decimal(dias) / Decimal(dias_mes))
    return fator, None, r


def rendimento_poupanca(meta_selic_aa: Decimal, tr_pct: Decimal) -> Decimal:
    """Rendimento de um mês da poupança nova (Lei 8.177/1991, art. 12, com a Lei 12.703/2012).

    Remuneração adicional: 0,5% a.m. se a meta Selic passa de 8,5% a.a.; senão 70% da
    meta, mensalizada: (1 + 0,7 x meta / 100)^(1/12) - 1. Composta com a TR do período:
    [(1 + adicional) x (1 + TR / 100) - 1] x 100, em %, 4 casas.
    """
    with localcontext(_CTX):
        if meta_selic_aa > LIMITE_SELIC_POUPANCA:
            adicional = Decimal("0.005")
        else:
            adicional = _pot(_UM + Decimal("0.7") * meta_selic_aa / _CEM, _UM / 12) - _UM
        return _q(((_UM + adicional) * (_UM + tr_pct / _CEM) - _UM) * _CEM)


def _aniversario(dia: date) -> date:
    """Depósitos nos dias 29, 30 e 31 fazem aniversário no dia 1 do mês seguinte."""
    if dia.day >= 29:
        return date(dia.year + dia.month // 12, dia.month % 12 + 1, 1)
    return dia


def fator_poupanca(
    servico: ServicoSeries, inicio: date, fim: date
) -> tuple[Decimal, int, RespostaSerie]:
    r = servico.obter(SERIE_POUPANCA, inicio, fim, max_observacoes=MAX_OBS)
    por_inicio = {p.data: p for p in r.observacoes}
    atual = _aniversario(inicio)
    fator, n = _UM, 0
    with localcontext(_CTX):
        while (p := por_inicio.get(atual)) and p.valor is not None and p.data_fim:
            if p.data_fim > fim:
                break
            fator *= _UM + p.valor / _CEM
            atual, n = p.data_fim, n + 1
    return fator, n, r


def simular_renda_fixa(
    servico: ServicoSeries,
    valor: Decimal,
    indexador: str,
    data_aplicacao: date,
    data_resgate: date | None = None,
    taxa: Decimal | None = None,
    isento_ir: bool = False,
) -> SimulacaoRendaFixa:
    hoje = servico.hoje()
    data_resgate = data_resgate or hoje
    if data_aplicacao < INICIO_DO_REAL:
        raise PeriodoInvalido("Simule a partir de 07/1994 (Plano Real).")
    if data_resgate <= data_aplicacao:
        raise PeriodoInvalido("A data de resgate precisa ser posterior à de aplicação.")
    if data_resgate > hoje:
        raise PeriodoInvalido(
            "A simulação usa só dados já publicados: a data de resgate vai no máximo até hoje."
        )
    if indexador in {"prefixado", "ipca"} and taxa is None:
        raise ErroTransformacao(
            "Informe taxa: % a.a. do prefixado, ou juro real % a.a. somado ao IPCA."
        )
    if indexador in {"cdi", "selic"}:
        taxa = Decimal(100) if taxa is None else taxa
    if indexador == "poupanca":
        taxa, isento_ir = None, True
        if data_aplicacao < INICIO_POUPANCA_NOVA:
            raise PeriodoInvalido(
                "A série 195 cobre só a poupança nova, com depósitos a partir de 04/05/2012."
            )

    avisos: list[str] = []
    respostas: list[RespostaSerie] = []
    ultimo_dia = data_resgate - timedelta(days=1)
    dias_corridos = (data_resgate - data_aplicacao).days

    serie_dias = SERIE_SELIC if indexador == "selic" else SERIE_CDI
    diaria = servico.obter(serie_dias, data_aplicacao, ultimo_dia, max_observacoes=MAX_OBS)
    respostas.append(diaria)
    dias = [p for p in diaria.observacoes if p.valor is not None]
    du = len(dias)
    if diaria.observacoes and diaria.observacoes[-1].data < ultimo_dia - timedelta(days=5):
        avisos.append(
            f"O SGS só tem a série {serie_dias} até {diaria.observacoes[-1].data:%d/%m/%Y}; "
            "os dias seguintes não entram na conta."
        )

    with localcontext(_CTX):
        if indexador in {"cdi", "selic"}:
            assert taxa is not None  # noqa: S101
            fator = _UM
            for p in dias:
                assert p.valor is not None  # noqa: S101
                fator *= _UM + p.valor / _CEM * taxa / _CEM
            regra = (
                f"{taxa}% do {'CDI' if indexador == 'cdi' else 'Selic'}: fator diário "
                "1 + p x r_d em cada dia útil d, com aplicação <= d < resgate."
            )
        elif indexador == "prefixado":
            assert taxa is not None  # noqa: S101
            fator = _pot(_UM + taxa / _CEM, Decimal(du) / _DU_ANO)
            regra = f"Prefixado a {taxa}% a.a.: (1 + i)^(du / 252), du = {du} dias úteis."
        elif indexador == "ipca":
            assert taxa is not None  # noqa: S101
            f_ipca, falta, r_ipca = _fator_ipca(servico, data_aplicacao, data_resgate)
            if r_ipca is not None:
                respostas.append(r_ipca)
            if f_ipca is None:
                raise PeriodoInvalido(
                    f"O IPCA de {falta} ainda não foi divulgado no SGS. Escolha uma data de "
                    "resgate até o fim do último mês divulgado."
                )
            fator = f_ipca * _pot(_UM + taxa / _CEM, Decimal(du) / _DU_ANO)
            regra = (
                f"IPCA + {taxa}% a.a.: IPCA pró-rata por dias corridos de cada mês x "
                "(1 + juro real)^(du / 252). Títulos do Tesouro usam VNA e IPCA projetado e "
                "podem diferir."
            )
        elif indexador == "poupanca":
            fator, n_aniv, r_poup = fator_poupanca(servico, data_aplicacao, data_resgate)
            respostas.append(r_poup)
            regra = (
                f"Poupança: rentabilidade oficial de cada aniversário (série 195), {n_aniv} "
                "meses completos; dias depois do último aniversário não rendem."
            )
        else:
            raise ErroTransformacao(
                f"Indexador desconhecido: {indexador!r}. Opções: cdi, selic, prefixado, ipca, "
                "poupanca."
            )

        bruto = _q(valor * fator, _CENTAVO)
        rendimento = bruto - valor
        regras = tributacao_padrao()
        tributos = calcular_tributos(
            rendimento, dias_corridos, isento_ir, sem_iof=indexador == "poupanca", regras=regras
        )
        liquido = bruto - tributos.iof - tributos.ir
        r_liq = liquido / valor - _UM
        ao_ano = _q((_pot(_UM + r_liq, _DU_ANO / du) - _UM) * _CEM) if du else None

        f_ipca_cmp, falta_cmp, r_ipca_cmp = (
            _fator_ipca(servico, data_aplicacao, data_resgate)
            if indexador != "ipca"
            else (f_ipca, None, None)
        )
        if r_ipca_cmp is not None:
            respostas.append(r_ipca_cmp)
        ipca_pct = real = None
        if f_ipca_cmp is not None:
            ipca_pct = _q((f_ipca_cmp - _UM) * _CEM)
            real = _q(((_UM + r_liq) / f_ipca_cmp - _UM) * _CEM)
        else:
            avisos.append(
                f"Rentabilidade real não calculada: o IPCA de {falta_cmp} ainda não saiu."
            )

        poupanca = None
        if indexador != "poupanca" and data_aplicacao < INICIO_POUPANCA_NOVA:
            avisos.append(
                "Comparação com a poupança omitida: a série 195 cobre só depósitos a partir "
                "de 04/05/2012 (regra nova)."
            )
        elif indexador != "poupanca":
            f_poup, n, r_poup = fator_poupanca(servico, data_aplicacao, data_resgate)
            respostas.append(r_poup)
            valor_poup = _q(valor * f_poup, _CENTAVO)
            poupanca = ComparacaoPoupanca(
                valor_final=valor_poup,
                rentabilidade_pct=_q((f_poup - _UM) * _CEM),
                aniversarios=n,
                diferenca_liquida=liquido - valor_poup,
            )

    if isento_ir and indexador != "poupanca":
        isencao = regras.isencao("lci_lca")
        if isencao:
            tributos.fontes_legais.append(f"Isenção: {isencao.fonte} ({isencao.url})")
        avisos.extend(p.descricao for p in regras.pendencias)
    if regras.revisao.status == "pendente":
        avisos.append(
            "A tabela de tributação (catalogo/tributacao.yaml) ainda não foi revisada por um "
            "especialista; confira as alíquotas nas leis citadas."
        )
    for r in respostas:
        avisos.extend(f"[série {r.codigo}] {a}" for a in r.avisos if "sem valor (null)" not in a)
    avisos.append(
        "Convenções de arredondamento de bancos e da B3 (fator truncado em 8 ou 16 casas) "
        "podem mudar o resultado em centavos."
    )
    avisos.append(AVISO_NAO_RECOMENDACAO)

    vistos: set[int] = set()
    proveniencia, citacoes = [], []
    for r in respostas:
        if r.codigo in vistos:
            continue
        vistos.add(r.codigo)
        proveniencia.extend(r.proveniencia)
        citacoes.append(r.como_citar)

    return SimulacaoRendaFixa(
        indexador=indexador,
        taxa=taxa,
        isento_ir=isento_ir,
        data_aplicacao=data_aplicacao,
        data_resgate=data_resgate,
        dias_corridos=dias_corridos,
        dias_uteis=du,
        valor_aplicado=valor,
        valor_bruto=bruto,
        rendimento_bruto=rendimento,
        tributos=tributos,
        valor_liquido=liquido,
        rentabilidade_bruta_pct=_q((bruto / valor - _UM) * _CEM),
        rentabilidade_liquida_pct=_q(r_liq * _CEM),
        rentabilidade_liquida_ao_ano_pct=ao_ano,
        ipca_no_periodo_pct=ipca_pct,
        rentabilidade_real_liquida_pct=real,
        poupanca=poupanca,
        regra=regra,
        proveniencia=proveniencia,
        avisos=list(dict.fromkeys(avisos)),
        como_citar=citacoes,
    )


# ------------------------------------------------------------ taxa equivalente


class TaxaEquivalente(BaseModel):
    model_config = ConfigDict(frozen=True)

    taxa_informada: Decimal
    forma: str
    sentido: str
    prazo_dias: int
    dias_uteis: int | None
    aliquota_ir: Decimal
    taxa_equivalente: Decimal
    formula: str
    fonte_legal: str
    avisos: list[str]


def taxa_equivalente(
    taxa: Decimal,
    forma: Literal["percentual_cdi", "ao_ano"],
    prazo_dias: int,
    sentido: Literal["isento_para_tributado", "tributado_para_isento"],
    dias_uteis: int | None = None,
) -> TaxaEquivalente:
    """Taxa que um título tributado precisa pagar para empatar com um isento, ou o contrário.

    O IR incide sobre o rendimento do período inteiro, pela faixa de dias corridos. Em %
    do CDI usa a aproximação de mercado taxa / (1 - IR); em % a.a., o gross-up é feito
    sobre o rendimento do período, (1 + i)^(du / 252).
    """
    if prazo_dias <= 0:
        raise PeriodoInvalido("O prazo precisa ter pelo menos 1 dia.")
    regras = tributacao_padrao()
    aliquota = regras.aliquota_ir(prazo_dias)
    avisos: list[str] = []
    with localcontext(_CTX):
        a = aliquota / _CEM
        if forma == "percentual_cdi":
            du = None
            if sentido == "isento_para_tributado":
                eq = taxa / (_UM - a)
                formula = "tributado = isento / (1 - IR)"
            else:
                eq = taxa * (_UM - a)
                formula = "isento = tributado x (1 - IR)"
            avisos.append(
                "Em % do CDI a conta é a aproximação usada no mercado: o efeito dos juros "
                "compostos sobre o IR muda o resultado em centésimos."
            )
        else:
            if dias_uteis is None:
                du = round(prazo_dias * 252 / 365)
                avisos.append(
                    f"Dias úteis estimados em {du} (prazo x 252 / 365); informe dias_uteis "
                    "para o valor exato."
                )
            else:
                du = dias_uteis
            if du <= 0:
                raise PeriodoInvalido("O prazo precisa ter pelo menos 1 dia útil.")
            n = Decimal(du) / _DU_ANO
            periodo = _pot(_UM + taxa / _CEM, n) - _UM
            periodo_eq = (
                periodo / (_UM - a) if sentido == "isento_para_tributado" else (periodo * (_UM - a))
            )
            eq = (_pot(_UM + periodo_eq, _UM / n) - _UM) * _CEM
            formula = (
                "rendimento do período r = (1 + i)^(du/252) - 1; tributado: r / (1 - IR); "
                "isento: r x (1 - IR); volta para % a.a. com (1 + r)^(252/du) - 1"
            )
    avisos.extend(p.descricao for p in regras.pendencias)
    avisos.append(
        "Só IR: não considera IOF (resgate antes de 30 dias), FGC, liquidez, carência nem "
        "risco do emissor."
    )
    avisos.append(AVISO_NAO_RECOMENDACAO)
    return TaxaEquivalente(
        taxa_informada=taxa,
        forma=forma,
        sentido=sentido,
        prazo_dias=prazo_dias,
        dias_uteis=du,
        aliquota_ir=aliquota,
        taxa_equivalente=_q(eq),
        formula=formula,
        fonte_legal=f"{regras.ir_regressivo.fonte} ({regras.ir_regressivo.url})",
        avisos=avisos,
    )
