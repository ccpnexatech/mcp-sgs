"""Histórico de decisões do Copom, agenda curada e painel de mercado.

- ``historico_copom`` deriva as decisões da série 432 (meta Selic por dia de
  vigência): cada mudança de valor é uma decisão. Reuniões que mantiveram a meta
  só aparecem quando estão na agenda curada.
- ``proximos_eventos`` lê catalogo/agenda.yaml (datas com fonte, revisadas à mão).
- ``painel_mercado`` junta o último valor dos indicadores do dia a dia, cada um com
  data e citação, numa só chamada.
"""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from functools import cache
from importlib import resources
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field

from mcp_sgs.nucleo.fonte import ErroFonte, PeriodoInvalido, Proveniencia
from mcp_sgs.nucleo.servico import ServicoSeries
from mcp_sgs.nucleo.transformacoes import REGISTRO, ErroTransformacao

SERIE_META_SELIC = 432
MAX_DIAS_HISTORICO = 12000
_DIAS_REUNIAO_VIGENCIA = 7  # a nova meta vale a partir do dia seguinte à decisão

TipoEvento = Literal["copom", "ipca", "ipca_15"]


# ------------------------------------------------------------------- agenda


class Evento(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    data: date
    tipo: TipoEvento
    descricao: str
    fonte_url: str


class RevisaoAgenda(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    status: Literal["pendente", "revisada"]
    por: str | None = None


class Agenda(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    versao: int
    eventos: tuple[Evento, ...] = Field(min_length=1)
    revisao: RevisaoAgenda

    def ate(self) -> date:
        return max(e.data for e in self.eventos)


def _texto_agenda() -> str:
    empacotado = resources.files("mcp_sgs").joinpath("catalogo", "agenda.yaml")
    if empacotado.is_file():
        return empacotado.read_text(encoding="utf-8")
    return (Path(__file__).resolve().parents[3] / "catalogo" / "agenda.yaml").read_text(
        encoding="utf-8"
    )


def ler_agenda(texto: str) -> Agenda:
    return Agenda.model_validate(yaml.safe_load(texto))


@cache
def agenda_padrao() -> Agenda:
    return ler_agenda(_texto_agenda())


class ProximosEventos(BaseModel):
    model_config = ConfigDict(frozen=True)

    hoje: date
    eventos: list[Evento]
    agenda_vai_ate: date
    avisos: list[str]


def proximos_eventos(
    hoje: date,
    tipo: TipoEvento | None = None,
    limite: int = 5,
    agenda: Agenda | None = None,
) -> ProximosEventos:
    agenda = agenda or agenda_padrao()
    eventos = sorted(
        (e for e in agenda.eventos if e.data >= hoje and (tipo is None or e.tipo == tipo)),
        key=lambda e: e.data,
    )[:limite]
    avisos: list[str] = []
    if not eventos:
        avisos.append(
            f"A agenda curada vai só até {agenda.ate():%d/%m/%Y}; confira o calendário no site "
            "do Banco Central."
        )
    if tipo in {"ipca", "ipca_15"} and not any(e.tipo == tipo for e in agenda.eventos):
        avisos.append(
            "As datas de divulgação do IPCA e do IPCA-15 ainda não estão na agenda curada; "
            "consulte o calendário do IBGE."
        )
    if agenda.revisao.status == "pendente":
        avisos.append(
            "Agenda curada à mão a partir do calendário divulgado pelo BCB, ainda sem revisão; "
            "reuniões extraordinárias não estão previstas."
        )
    return ProximosEventos(hoje=hoje, eventos=eventos, agenda_vai_ate=agenda.ate(), avisos=avisos)


# ---------------------------------------------------------------- histórico


class Decisao(BaseModel):
    model_config = ConfigDict(frozen=True)

    data_vigencia: date = Field(description="Primeiro dia com a nova meta na série 432.")
    data_reuniao: date | None = Field(
        description="Dia da decisão, quando a reunião está na agenda curada."
    )
    meta_anterior: Decimal | None
    meta_nova: Decimal
    variacao_pb: int | None = Field(description="Em pontos-base (0,25 p.p. = 25 pb).")
    tipo: Literal["alta", "corte", "manutencao", "inicio"]


class Ciclo(BaseModel):
    model_config = ConfigDict(frozen=True)

    tipo: Literal["alta", "corte", "estavel"]
    desde: date = Field(description="Vigência da primeira decisão do ciclo (ou da última mudança).")
    decisoes: int
    variacao_acumulada_pb: int


class HistoricoCopom(BaseModel):
    model_config = ConfigDict(frozen=True)

    inicio: date
    fim: date
    meta_atual: Decimal | None
    meta_atual_desde: date | None
    decisoes: list[Decisao]
    ciclo_atual: Ciclo | None
    proxima_reuniao: Evento | None
    proveniencia: list[Proveniencia]
    avisos: list[str]
    como_citar: str


def _pb(antes: Decimal, depois: Decimal) -> int:
    return int((depois - antes) * 100)


def historico_copom(
    servico: ServicoSeries,
    inicio: date | None = None,
    fim: date | None = None,
    agenda: Agenda | None = None,
) -> HistoricoCopom:
    agenda = agenda or agenda_padrao()
    hoje = servico.hoje()
    fim = min(fim or hoje, hoje)
    inicio = inicio or date(fim.year - 3, fim.month, 1)
    if inicio > fim:
        raise PeriodoInvalido("A data inicial é posterior à data final.")
    # Um pouco antes do início, para saber a meta que vigorava.
    r = servico.obter(
        SERIE_META_SELIC, inicio - timedelta(days=60), fim, max_observacoes=MAX_DIAS_HISTORICO
    )
    pontos = [(p.data, p.valor) for p in r.observacoes if p.valor is not None]
    reunioes = sorted(e.data for e in agenda.eventos if e.tipo == "copom")

    def reuniao_antes(vigencia: date) -> date | None:
        candidatas = [
            d for d in reunioes if vigencia - timedelta(days=_DIAS_REUNIAO_VIGENCIA) <= d < vigencia
        ]
        return candidatas[-1] if candidatas else None

    decisoes: list[Decisao] = []
    anterior: Decimal | None = None
    for dia, valor in pontos:
        if anterior is not None and valor != anterior and dia >= inicio:
            pb = _pb(anterior, valor)
            decisoes.append(
                Decisao(
                    data_vigencia=dia,
                    data_reuniao=reuniao_antes(dia),
                    meta_anterior=anterior,
                    meta_nova=valor,
                    variacao_pb=pb,
                    tipo="alta" if pb > 0 else "corte",
                )
            )
        anterior = valor

    # Manutenções: reuniões da agenda no período sem mudança logo depois.
    mudancas = {d.data_reuniao for d in decisoes if d.data_reuniao}
    por_dia = dict(pontos)
    for reuniao in reunioes:
        if not inicio <= reuniao <= fim or reuniao in mudancas:
            continue
        seguinte = next((d for d, _ in pontos if d > reuniao), None)
        if seguinte is None or seguinte > reuniao + timedelta(days=_DIAS_REUNIAO_VIGENCIA):
            continue  # a série ainda não chegou ao dia seguinte à reunião
        decisoes.append(
            Decisao(
                data_vigencia=seguinte,
                data_reuniao=reuniao,
                meta_anterior=por_dia[seguinte],
                meta_nova=por_dia[seguinte],
                variacao_pb=0,
                tipo="manutencao",
            )
        )
    decisoes.sort(key=lambda d: d.data_vigencia)

    ciclo = None
    mudancas_ord = [d for d in decisoes if d.tipo in {"alta", "corte"}]
    if mudancas_ord:
        ultima = mudancas_ord[-1]
        tipo_ciclo = ultima.tipo
        seq = []
        for d in reversed(mudancas_ord):
            if d.tipo != tipo_ciclo:
                break
            seq.append(d)
        ciclo = Ciclo(
            tipo="alta" if tipo_ciclo == "alta" else "corte",
            desde=seq[-1].data_vigencia,
            decisoes=len(seq),
            variacao_acumulada_pb=sum(d.variacao_pb or 0 for d in seq),
        )
        manutencoes_depois = [
            d for d in decisoes if d.tipo == "manutencao" and d.data_vigencia > ultima.data_vigencia
        ]
        if len(manutencoes_depois) >= 2:
            ciclo = Ciclo(
                tipo="estavel",
                desde=ultima.data_vigencia,
                decisoes=len(manutencoes_depois),
                variacao_acumulada_pb=0,
            )

    meta_atual = pontos[-1][1] if pontos else None
    desde = None
    if pontos:
        desde = pontos[-1][0]
        for dia, valor in reversed(pontos):
            if valor != meta_atual:
                break
            desde = dia

    avisos = list(r.avisos)
    avisos.append(
        "Decisões derivadas da série 432 (meta por dia de vigência): a nova meta vale a "
        "partir do dia seguinte à reunião. Manutenções só aparecem para reuniões da agenda "
        f"curada (hoje de {reunioes[0]:%m/%Y} a {reunioes[-1]:%m/%Y})."
        if reunioes
        else "Decisões derivadas da série 432; a agenda curada está vazia."
    )
    if desde is not None and desde <= inicio - timedelta(days=50):
        avisos.append(
            "A meta atual vigora desde antes do período consultado; amplie data_inicial para "
            "ver a decisão que a fixou."
        )
    proximas = proximos_eventos(hoje, "copom", 1, agenda)
    return HistoricoCopom(
        inicio=inicio,
        fim=fim,
        meta_atual=meta_atual,
        meta_atual_desde=desde,
        decisoes=decisoes,
        ciclo_atual=ciclo,
        proxima_reuniao=proximas.eventos[0] if proximas.eventos else None,
        proveniencia=r.proveniencia,
        avisos=avisos,
        como_citar=r.como_citar,
    )


# -------------------------------------------------------------------- painel


class ItemPainel(BaseModel):
    model_config = ConfigDict(frozen=True)

    indicador: str
    valor: Decimal | None
    unidade: str
    data: date | None
    codigo: int
    transformacao: str | None
    revisao_metodologica: str
    erro: str | None = Field(
        default=None,
        description="Motivo da falha quando o indicador não pôde ser consultado; "
        "nesse caso valor e data vêm nulos.",
    )


class PainelMercado(BaseModel):
    model_config = ConfigDict(frozen=True)

    consultado_em: date
    itens: list[ItemPainel]
    proxima_reuniao_copom: Evento | None
    proveniencia: list[Proveniencia]
    avisos: list[str]
    como_citar: list[str]


# (indicador, código, transformação, dias de janela para achar o último valor)
ITENS_PAINEL: tuple[tuple[str, int, str | None, int], ...] = (
    ("Meta Selic", 432, None, 15),
    ("Selic efetiva ao ano", 1178, None, 15),
    ("CDI ao ano (base 252)", 12, "anualizar", 15),
    ("IPCA do mês", 433, None, 120),
    ("IPCA em 12 meses", 13522, None, 120),
    ("Juro real ex-post em 12 meses (Selic x IPCA)", 4390, "juro_real_12_meses", 120),
    ("Dólar (venda)", 1, None, 15),
)


def painel_mercado(
    servico: ServicoSeries, data: date | None = None, agenda: Agenda | None = None
) -> PainelMercado:
    """Último valor de cada indicador publicado até ``data`` (padrão: hoje).

    Indicador que falhou entra com valor nulo e ``erro`` preenchido. Se nenhum foi
    coletado, levanta ``ErroFonte``: um painel vazio não pode parecer sucesso."""
    hoje = min(data or servico.hoje(), servico.hoje())
    itens: list[ItemPainel] = []
    proveniencia: list[Proveniencia] = []
    citacoes: list[str] = []
    avisos: list[str] = []
    for indicador, codigo, transformacao, janela in ITENS_PAINEL:
        try:
            r = servico.obter(codigo, hoje - timedelta(days=janela), hoje, transformacao)
        except (ErroFonte, PeriodoInvalido, ErroTransformacao) as erro:
            # O item continua no painel, com valor nulo e o erro preenchido: quem lê a
            # resposta por máquina não pode tomar a ausência como "nada a mostrar".
            meta = servico.descrever(codigo)
            unidade = REGISTRO[transformacao].unidade if transformacao else None
            itens.append(
                ItemPainel(
                    indicador=indicador,
                    valor=None,
                    unidade=unidade or (meta.unidade if meta else "não informada"),
                    data=None,
                    codigo=codigo,
                    transformacao=transformacao,
                    revisao_metodologica=meta.revisao_metodologica if meta else "fora_do_catalogo",
                    erro=str(erro),
                )
            )
            avisos.append(f"[{indicador}] não consultado: {erro}")
            continue
        ultimo = next((p for p in reversed(r.observacoes) if p.valor is not None), None)
        meta = servico.descrever(codigo)
        itens.append(
            ItemPainel(
                indicador=indicador,
                valor=ultimo.valor if ultimo else None,
                unidade=r.unidade,
                data=ultimo.data if ultimo else None,
                codigo=codigo,
                transformacao=transformacao,
                revisao_metodologica=meta.revisao_metodologica if meta else "fora_do_catalogo",
            )
        )
        if ultimo is None:
            avisos.append(f"[{indicador}] sem valor publicado nos últimos {janela} dias.")
        avisos.extend(f"[série {codigo}] {a}" for a in r.avisos if "sem valor (null)" not in a)
        proveniencia.extend(r.proveniencia)
        citacoes.append(r.como_citar)
    if all(i.erro is not None for i in itens):
        motivos = "; ".join(f"{i.indicador}: {i.erro}" for i in itens)
        raise ErroFonte(
            "Painel indisponível: nenhum indicador foi coletado (a fonte pode estar fora do "
            f"ar). Tente de novo mais tarde. Motivos: {motivos}"
        )
    proximas = proximos_eventos(hoje, "copom", 1, agenda)
    avisos.append(
        "Cada indicador tem a própria data: índices mensais saem semanas depois do mês de "
        "referência. Juro real ex-ante (contra a expectativa do Focus) não entra no painel."
    )
    return PainelMercado(
        consultado_em=hoje,
        itens=itens,
        proxima_reuniao_copom=proximas.eventos[0] if proximas.eventos else None,
        proveniencia=proveniencia,
        avisos=list(dict.fromkeys(avisos)),
        como_citar=citacoes,
    )
