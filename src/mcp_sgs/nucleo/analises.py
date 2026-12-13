"""Análises montadas sobre o serviço: comparar, resumir, corrigir valor e listar cálculos.

Toda análise busca os valores por ``ServicoSeries.obter``, série a série, e repassa
os avisos e a proveniência de cada uma. Assim as regras de revisão metodológica,
de período e de transformação valem igual para todas as ferramentas.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Context, Decimal, localcontext
from statistics import median
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from mcp_sgs.nucleo.catalogo import Periodicidade, Serie
from mcp_sgs.nucleo.fonte import PeriodoInvalido, Proveniencia
from mcp_sgs.nucleo.investimentos import INICIO_POUPANCA_NOVA, fator_poupanca
from mcp_sgs.nucleo.servico import DEFLATOR_PADRAO, Ponto, RespostaSerie, ServicoSeries
from mcp_sgs.nucleo.transformacoes import REGISTRO, ErroTransformacao, TipoValor

MAX_SERIES_COMPARADAS = 5
_CONTEXTO = Context(prec=28, rounding=ROUND_HALF_UP)
_UM = Decimal(1)
_CEM = Decimal(100)
_Q4 = Decimal("0.0001")
_CENTAVO = Decimal("0.01")
_Q_FATOR = Decimal("1e-10")
INICIO_DO_REAL = date(1994, 7, 1)


def _q(valor: Decimal, quantum: Decimal = _Q4) -> Decimal:
    return valor.quantize(quantum, rounding=ROUND_HALF_UP)


def _revisao(servico: ServicoSeries, codigo: int) -> str:
    meta = servico.descrever(codigo)
    return "fora_do_catalogo" if meta is None else meta.revisao_metodologica


def _periodicidade_efetiva(serie: Serie | None, transformacao: str | None) -> str:
    if serie is None:
        return "não informada"
    if transformacao and REGISTRO[transformacao].agrega_mensal:
        return Periodicidade.MENSAL.value
    return serie.periodicidade.value


def _natureza(serie: Serie | None, transformacao: str | None) -> TipoValor:
    if serie is None:
        return TipoValor.OUTRO
    if transformacao:
        return REGISTRO[transformacao].resultado or serie.tipo_valor
    return serie.tipo_valor


# ------------------------------------------------------------ listar_transformacoes


class InfoTransformacao(BaseModel):
    model_config = ConfigDict(frozen=True)

    nome: str
    descricao: str
    formula: str
    quando_usar: str
    unidade_resultado: str
    tipos_de_serie: list[str] = Field(description="taxa, nivel ou outro (ver descrever_serie).")
    periodicidades: list[str]
    temas: list[str] | None = Field(description="Temas do catálogo aceitos; null = todos.")
    usa_serie_de_inflacao: bool
    serie_oficial_equivalente: int | None = Field(
        default=None, description="Só com codigo: série oficial que já traz o mesmo cálculo."
    )


class ListaTransformacoes(BaseModel):
    model_config = ConfigDict(frozen=True)

    codigo: int | None
    transformacoes: list[InfoTransformacao]
    observacao: str


def listar_transformacoes(servico: ServicoSeries, codigo: int | None = None) -> ListaTransformacoes:
    serie = None
    if codigo is not None:
        serie = servico.catalogo.por_codigo(codigo)
        if serie is None:
            raise ErroTransformacao(
                f"A série {codigo} não está no catálogo curado; séries fora dele não aceitam "
                "transformação. Use buscar_serie para achar uma série do catálogo."
            )
    nomes = serie.transformacoes_permitidas() if serie else list(REGISTRO)
    itens = []
    for nome in nomes:
        t = REGISTRO[nome]
        if t.periodicidades is not None:
            periodicidades = sorted(t.periodicidades)
        elif t.so_mensal:
            periodicidades = ["mensal"]
        else:
            periodicidades = [p.value for p in Periodicidade]
        itens.append(
            InfoTransformacao(
                nome=nome,
                descricao=t.descricao,
                formula=t.formula,
                quando_usar=t.quando_usar,
                unidade_resultado=t.unidade,
                tipos_de_serie=sorted(v.value for v in t.tipos_aceitos),
                periodicidades=periodicidades,
                temas=None if t.temas_aceitos is None else sorted(t.temas_aceitos),
                usa_serie_de_inflacao=t.usa_deflator or t.funcao_com_inflacao is not None,
                serie_oficial_equivalente=serie.equivalentes.get(nome) if serie else None,
            )
        )
    if serie is not None and not itens:
        observacao = (
            f"A série {serie.codigo} ({serie.tipo_valor.value}, {serie.periodicidade.value}) "
            "já vem pronta e não aceita transformação: use obter_serie sem transformacao."
        )
    else:
        observacao = (
            "Passe o nome em transformacao de obter_serie, comparar_series ou resumir_serie. "
            "Todos os cálculos são feitos em código testado, com Decimal e sem estimar dados."
        )
    return ListaTransformacoes(codigo=codigo, transformacoes=itens, observacao=observacao)


# ------------------------------------------------------------------ comparar_series


class SerieComparada(BaseModel):
    model_config = ConfigDict(frozen=True)

    codigo: int
    nome: str
    unidade: str
    periodicidade: str
    transformacao: str | None
    revisao_metodologica: str
    observacoes: int


class LinhaComparacao(BaseModel):
    model_config = ConfigDict(frozen=True)

    data: date
    valores: list[Decimal | None] = Field(
        description="Um valor por série, na mesma ordem de series; null se ausente."
    )


class RespostaComparacao(BaseModel):
    model_config = ConfigDict(frozen=True)

    inicio: date
    fim: date
    alinhamento: Literal["intersecao", "uniao"]
    series: list[SerieComparada]
    linhas: list[LinhaComparacao]
    proveniencia: list[Proveniencia]
    avisos: list[str]
    como_citar: list[str]


def comparar(
    servico: ServicoSeries,
    codigos: Sequence[int],
    inicio: date | None = None,
    fim: date | None = None,
    transformacoes: Sequence[str | None] | None = None,
    alinhamento: Literal["intersecao", "uniao"] = "intersecao",
    serie_deflatora: int = DEFLATOR_PADRAO,
) -> RespostaComparacao:
    if not 2 <= len(codigos) <= MAX_SERIES_COMPARADAS:
        raise PeriodoInvalido(f"Compare de 2 a {MAX_SERIES_COMPARADAS} séries.")
    if len(set(codigos)) != len(codigos) and not transformacoes:
        raise PeriodoInvalido("Há séries repetidas; para repetir, use transformações diferentes.")
    lista: list[str | None] = list(transformacoes or [None])
    if len(lista) == 1:
        lista = lista * len(codigos)
    if len(lista) != len(codigos):
        raise PeriodoInvalido(
            "transformacoes deve ter 1 item (vale para todas) ou um item por série."
        )

    respostas: list[RespostaSerie] = []
    for codigo, nome in zip(codigos, lista, strict=True):
        respostas.append(servico.obter(codigo, inicio, fim, nome, serie_deflatora=serie_deflatora))

    periodicidades = {
        _periodicidade_efetiva(servico.catalogo.por_codigo(c), t)
        for c, t in zip(codigos, lista, strict=True)
    }
    if len(periodicidades) > 1:
        raise ErroTransformacao(
            f"As séries têm periodicidades diferentes ({', '.join(sorted(periodicidades))}). "
            "Leve as diárias a mensal com media_mensal, fim_de_mes ou acumulado_mensal "
            "(taxas) antes de comparar."
        )

    por_serie = [{p.data: p.valor for p in r.observacoes} for r in respostas]
    conjuntos = [set(d) for d in por_serie]
    datas = set.intersection(*conjuntos) if alinhamento == "intersecao" else set.union(*conjuntos)
    linhas = [
        LinhaComparacao(data=d, valores=[serie.get(d) for serie in por_serie])
        for d in sorted(datas)
    ]

    avisos: list[str] = []
    for r in respostas:
        avisos.extend(f"[série {r.codigo}] {a}" for a in r.avisos)
    if alinhamento == "intersecao" and not linhas and any(conjuntos):
        avisos.append(
            "Nenhuma data em comum entre as séries; tente alinhamento='uniao' ou ajuste o período."
        )
    if len({r.unidade for r in respostas}) > 1:
        avisos.append(
            "As séries estão em unidades diferentes; para comparar trajetórias, ponha todas "
            "na base 100 (rebasear para níveis, numero_indice para taxas)."
        )

    return RespostaComparacao(
        inicio=min(r.inicio for r in respostas),
        fim=max(r.fim for r in respostas),
        alinhamento=alinhamento,
        series=[
            SerieComparada(
                codigo=r.codigo,
                nome=r.nome,
                unidade=r.unidade,
                periodicidade=_periodicidade_efetiva(servico.catalogo.por_codigo(r.codigo), t),
                transformacao=t,
                revisao_metodologica=_revisao(servico, r.codigo),
                observacoes=len(r.observacoes),
            )
            for r, t in zip(respostas, lista, strict=True)
        ],
        linhas=linhas,
        proveniencia=[p for r in respostas for p in r.proveniencia],
        avisos=avisos,
        como_citar=[r.como_citar for r in respostas],
    )


# -------------------------------------------------------------------- resumir_serie


class ValorDatado(BaseModel):
    model_config = ConfigDict(frozen=True)

    data: date
    valor: Decimal


class ResumoSerie(BaseModel):
    model_config = ConfigDict(frozen=True)

    codigo: int
    nome: str
    unidade: str
    periodicidade: str
    transformacao: str | None
    inicio: date
    fim: date
    observacoes: int
    sem_valor: int
    primeiro: ValorDatado | None
    ultimo: ValorDatado | None
    minimo: ValorDatado | None = Field(description="Menor valor; em empate, o mais recente.")
    maximo: ValorDatado | None = Field(description="Maior valor; em empate, o mais recente.")
    media: Decimal | None
    mediana: Decimal | None
    variacao_no_periodo: Decimal | None = Field(
        description="Só para níveis: (último / primeiro - 1) x 100, em %."
    )
    acumulado_no_periodo: Decimal | None = Field(
        description="Só para taxas: [prod(1 + r / 100) - 1] x 100, em %."
    )
    ultimos_12_meses: Decimal | None = Field(
        description="Só para séries mensais: variação (níveis) ou acumulado (taxas) em 12 meses."
    )
    ultimo_e_o_maior_desde: date | None = Field(
        description="Data mais recente antes do último valor com valor maior ou igual a ele; "
        "null se o último é o maior do período consultado."
    )
    ultimo_e_o_menor_desde: date | None = Field(
        description="Data mais recente antes do último valor com valor menor ou igual a ele; "
        "null se o último é o menor do período consultado."
    )
    dias_desde_o_ultimo_dado: int | None
    leitura: str = Field(description="Frase pronta, montada em código a partir dos campos.")
    revisao_metodologica: str
    proveniencia: list[Proveniencia]
    avisos: list[str]
    como_citar: str


def _br(valor: Decimal) -> str:
    return format(valor, "f").replace(".", ",")


def _data_br(dia: date, periodicidade: str) -> str:
    if periodicidade == "anual":
        return f"{dia:%Y}"
    if periodicidade in {"mensal", "trimestral"}:
        return f"{dia:%m/%Y}"
    return f"{dia:%d/%m/%Y}"


def _ultimos_12(
    pontos: list[Ponto], natureza: TipoValor, periodicidade: str
) -> tuple[Decimal | None, str | None]:
    if periodicidade != "mensal" or not pontos or pontos[-1].valor is None:
        return None, None
    ultimo = pontos[-1]
    por_data = {p.data: p.valor for p in pontos}

    def menos(meses: int) -> date:
        total = ultimo.data.year * 12 + ultimo.data.month - 1 - meses
        return date(total // 12, total % 12 + 1, 1)

    with localcontext(_CONTEXTO):
        if natureza == TipoValor.NIVEL:
            base = por_data.get(menos(12))
            if base is None or base == 0:
                return None, "sem o valor de 12 meses antes no período consultado"
            assert ultimo.valor is not None  # noqa: S101
            return _q((ultimo.valor / base - _UM) * _CEM), None
        if natureza == TipoValor.TAXA:
            taxas = [por_data.get(menos(k)) for k in range(12)]
            if any(t is None for t in taxas):
                return None, "o período consultado não tem os 12 últimos meses completos"
            fator = _UM
            for t in taxas:
                assert t is not None  # noqa: S101
                fator *= _UM + t / _CEM
            return _q((fator - _UM) * _CEM), None
    return None, None


def resumir(
    servico: ServicoSeries,
    codigo: int,
    inicio: date | None = None,
    fim: date | None = None,
    transformacao: str | None = None,
) -> ResumoSerie:
    r = servico.obter(codigo, inicio, fim, transformacao)
    serie = servico.catalogo.por_codigo(codigo)
    periodicidade = _periodicidade_efetiva(serie, transformacao)
    natureza = _natureza(serie, transformacao)
    avisos = list(r.avisos)
    pontos = [p for p in r.observacoes if p.valor is not None]
    valores = [p.valor for p in pontos if p.valor is not None]

    primeiro = ultimo = minimo = maximo = None
    media = mediana = variacao = acumulado = None
    maior_desde = menor_desde = None
    if pontos:
        datados = [ValorDatado(data=p.data, valor=v) for p, v in zip(pontos, valores, strict=True)]
        primeiro, ultimo = datados[0], datados[-1]
        minimo = min(reversed(datados), key=lambda d: d.valor)
        maximo = max(reversed(datados), key=lambda d: d.valor)
        with localcontext(_CONTEXTO):
            media = _q(sum(valores, Decimal(0)) / len(valores))
            mediana = _q(Decimal(median(valores)))
            if natureza == TipoValor.NIVEL and primeiro.valor != 0:
                variacao = _q((ultimo.valor / primeiro.valor - _UM) * _CEM)
            if natureza == TipoValor.TAXA:
                fator = _UM
                for v in valores:
                    fator *= _UM + v / _CEM
                acumulado = _q((fator - _UM) * _CEM)
        anteriores = datados[:-1]
        maior_desde = next((d.data for d in reversed(anteriores) if d.valor >= ultimo.valor), None)
        menor_desde = next((d.data for d in reversed(anteriores) if d.valor <= ultimo.valor), None)

    doze, motivo = _ultimos_12(list(r.observacoes), natureza, periodicidade)
    if motivo:
        avisos.append(f"Últimos 12 meses não calculados: {motivo}.")

    leitura = "Sem valores no período consultado."
    dias = None
    if ultimo is not None:
        dias = (servico.hoje() - ultimo.data).days
        leitura = (
            f"Último valor: {_br(ultimo.valor)} ({r.unidade}) em "
            f"{_data_br(ultimo.data, periodicidade)}"
        )
        anterior = pontos[-2].valor if len(pontos) > 1 else None
        if anterior is not None and ultimo.valor > anterior:
            leitura += (
                f", o maior desde {_data_br(maior_desde, periodicidade)}"
                if maior_desde
                else ", o maior do período consultado"
            )
        elif anterior is not None and ultimo.valor < anterior:
            leitura += (
                f", o menor desde {_data_br(menor_desde, periodicidade)}"
                if menor_desde
                else ", o menor do período consultado"
            )
        assert minimo is not None and maximo is not None  # noqa: S101
        leitura += (
            f". No período de {_data_br(r.inicio, periodicidade)} a "
            f"{_data_br(r.fim, periodicidade)}: mínimo {_br(minimo.valor)} em "
            f"{_data_br(minimo.data, periodicidade)}, máximo {_br(maximo.valor)} em "
            f"{_data_br(maximo.data, periodicidade)}."
        )

    return ResumoSerie(
        codigo=codigo,
        nome=r.nome,
        unidade=r.unidade,
        periodicidade=periodicidade,
        transformacao=transformacao,
        inicio=r.inicio,
        fim=r.fim,
        observacoes=len(r.observacoes),
        sem_valor=len(r.observacoes) - len(pontos),
        primeiro=primeiro,
        ultimo=ultimo,
        minimo=minimo,
        maximo=maximo,
        media=media,
        mediana=mediana,
        variacao_no_periodo=variacao,
        acumulado_no_periodo=acumulado,
        ultimos_12_meses=doze,
        ultimo_e_o_maior_desde=maior_desde,
        ultimo_e_o_menor_desde=menor_desde,
        dias_desde_o_ultimo_dado=dias,
        leitura=leitura,
        revisao_metodologica=_revisao(servico, codigo),
        proveniencia=r.proveniencia,
        avisos=avisos,
        como_citar=r.como_citar,
    )


# ------------------------------------------------------------------- corrigir_valor

IndiceCorrecao = Literal["ipca", "ipca_15", "inpc", "igpm", "igpdi", "selic", "cdi", "poupanca"]

INDICES: dict[str, tuple[int, str]] = {
    "ipca": (433, "mensal"),
    "ipca_15": (7478, "mensal"),
    "inpc": (188, "mensal"),
    "igpm": (189, "mensal"),
    "igpdi": (190, "mensal"),
    "selic": (11, "diaria"),
    "cdi": (12, "diaria"),
    "poupanca": (195, "poupanca"),
}
MAX_DIAS_CORRECAO = 12000

REGRA_MENSAL = (
    "Índice de preços: entram as variações de todos os meses do mês inicial ao mês final, "
    "os dois inclusive (mesma regra da Calculadora do Cidadão do BCB). Para corrigir por um "
    "único mês, use o mesmo mês nas duas datas."
)
REGRA_POUPANCA = (
    "Poupança: encadeia a rentabilidade oficial de cada aniversário mensal (série 195) da "
    "data inicial até a final; dias depois do último aniversário não rendem. Depósitos nos "
    "dias 29 a 31 fazem aniversário no dia 1. Só depósitos a partir de 04/05/2012."
)
REGRA_DIARIA = (
    "Taxa diária: entram as taxas de cada dia útil d com data_inicial <= d < data_final, "
    "como numa aplicação feita na data inicial e resgatada na data final."
)
AVISO_REFERENCIA = (
    "Cálculo de referência a partir das variações publicadas no SGS. A Calculadora do "
    "Cidadão e sistemas judiciais podem usar números-índice ou regras próprias e diferir em "
    "centavos. Contratos e decisões judiciais podem exigir outro índice (ex.: IPCA-E, TR, "
    "Taxa Legal)."
)


class RespostaCorrecao(BaseModel):
    model_config = ConfigDict(frozen=True)

    indice: str
    codigo_serie: int
    nome_serie: str
    valor_inicial: Decimal
    valor_corrigido: Decimal = Field(description="Arredondado para centavos só no fim.")
    fator: Decimal = Field(description="Fator acumulado, 10 casas decimais.")
    variacao_percentual: Decimal = Field(description="(fator - 1) x 100, 4 casas decimais.")
    data_inicial: date
    data_final: date
    periodos_usados: int = Field(description="Meses (índices de preços) ou dias úteis (taxas).")
    primeiro_periodo: date | None
    ultimo_periodo: date | None
    regra: str
    formula: str
    revisao_metodologica: str
    proveniencia: list[Proveniencia]
    avisos: list[str]
    como_citar: str


def _mes(dia: date) -> date:
    return date(dia.year, dia.month, 1)


def corrigir(
    servico: ServicoSeries,
    valor: Decimal,
    indice: str,
    data_inicial: date,
    data_final: date | None = None,
) -> RespostaCorrecao:
    if indice not in INDICES:
        raise ErroTransformacao(f"Índice desconhecido: {indice!r}. Opções: {', '.join(INDICES)}.")
    codigo, tipo = INDICES[indice]
    hoje = servico.hoje()
    data_final = data_final or hoje
    if data_inicial < INICIO_DO_REAL:
        raise PeriodoInvalido(
            "Corrija só valores a partir de 07/1994 (Plano Real); antes disso há troca de "
            "moeda que esta ferramenta não converte."
        )
    if data_final < data_inicial:
        raise PeriodoInvalido("A data final é anterior à data inicial.")
    if data_final > hoje:
        raise PeriodoInvalido("A data final está no futuro.")

    primeiro: date | None
    ultimo_p: date | None
    fator_pronto: Decimal | None = None
    n_aniv = 0
    if tipo == "mensal":
        ini, fim = _mes(data_inicial), _mes(data_final)
        r = servico.obter(codigo, ini, fim)
        por_mes = {p.data: p.valor for p in r.observacoes}
        meses: list[date] = []
        m = ini
        while m <= fim:
            meses.append(m)
            m = date(m.year + m.month // 12, m.month % 12 + 1, 1)
        faltando = [m for m in meses if por_mes.get(m) is None]
        if faltando:
            publicados = [d for d, v in por_mes.items() if v is not None]
            ultimo_publicado = f"{max(publicados):%m/%Y}" if publicados else "nenhum no período"
            raise PeriodoInvalido(
                f"O SGS não tem a variação de {faltando[0]:%m/%Y} da série {codigo}. Último "
                f"mês publicado no período: {ultimo_publicado}. Escolha um mês final já "
                "divulgado."
            )
        taxas = [por_mes[m] for m in meses]
        regra = REGRA_MENSAL
        formula = "valor x prod(1 + r_m / 100), m = mês inicial .. mês final"
        primeiro, ultimo_p = meses[0], meses[-1]
    elif tipo == "poupanca":
        if data_inicial < INICIO_POUPANCA_NOVA:
            raise PeriodoInvalido(
                "A série 195 cobre só a poupança nova, com depósitos a partir de 04/05/2012."
            )
        fator_pronto, n_aniv, r = fator_poupanca(servico, data_inicial, data_final)
        taxas = []
        regra = REGRA_POUPANCA
        formula = "valor x prod(1 + r_a / 100), a = aniversários completos no período"
        primeiro = data_inicial if n_aniv else None
        ultimo_p = None
    else:
        if data_final == data_inicial:
            r = servico.obter(codigo, data_inicial, data_inicial)
            dias_obs: list[Ponto] = []
        else:
            r = servico.obter(
                codigo,
                data_inicial,
                data_final - timedelta(days=1),
                max_observacoes=MAX_DIAS_CORRECAO,
            )
            dias_obs = list(r.observacoes)
        sem_valor = [p.data for p in dias_obs if p.valor is None]
        if sem_valor:
            raise PeriodoInvalido(
                f"O SGS não tem a taxa de {sem_valor[0]:%d/%m/%Y} da série {codigo}; "
                "nenhum valor foi estimado."
            )
        taxas = [p.valor for p in dias_obs]
        regra = REGRA_DIARIA
        formula = "valor x prod(1 + r_d / 100), d = dias úteis em [data_inicial, data_final)"
        primeiro = dias_obs[0].data if dias_obs else None
        ultimo_p = dias_obs[-1].data if dias_obs else None

    avisos = [a for a in r.avisos if "sem valor (null)" not in a]
    if (
        tipo == "diaria"
        and data_final > data_inicial
        and (ultimo_p is None or (data_final - ultimo_p).days > 5)
    ):
        avisos.append(
            "O SGS não tem taxas para os últimos dias antes da data final (até "
            f"{ultimo_p:%d/%m/%Y} publicados); o resultado não cobre esses dias."
            if ultimo_p
            else "O SGS não tem taxas no período pedido."
        )
    avisos.append(AVISO_REFERENCIA)

    with localcontext(_CONTEXTO):
        fator = _UM if fator_pronto is None else fator_pronto
        for t in taxas:
            assert t is not None  # noqa: S101
            fator *= _UM + t / _CEM
        corrigido = _q(valor * fator, _CENTAVO)
        variacao = _q((fator - _UM) * _CEM)

    return RespostaCorrecao(
        indice=indice,
        codigo_serie=codigo,
        nome_serie=r.nome,
        valor_inicial=valor,
        valor_corrigido=corrigido,
        fator=_q(fator, _Q_FATOR),
        variacao_percentual=variacao,
        data_inicial=data_inicial,
        data_final=data_final,
        periodos_usados=n_aniv if tipo == "poupanca" else len(taxas),
        primeiro_periodo=primeiro,
        ultimo_periodo=ultimo_p,
        regra=regra,
        formula=formula,
        revisao_metodologica=_revisao(servico, codigo),
        proveniencia=r.proveniencia,
        avisos=avisos,
        como_citar=r.como_citar,
    )
