"""Situação da revisão metodológica de cada série, em três níveis verificáveis.

- ``pendente``: ninguém conferiu, ou a verificação automática falhou ou expirou.
- ``verificada_automaticamente``: checagens em código contra a API real do SGS
  (catalogo/verificacao.json, gerado por scripts/verificar_catalogo.py) passaram nos
  últimos ``VALIDADE_VERIFICACAO`` dias. Não substitui a leitura de um economista.
- ``revisada``: um revisor metodológico conferiu a ficha e assinou (``revisao.por`` e
  ``revisao.em`` no catálogo). Só um humano muda esse campo, num PR.

Nada aqui acessa a rede: a verificação automática roda fora, em
:func:`verificar_serie`, chamada pelo script da CI agendada.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from functools import cache
from importlib import resources
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from mcp_sgs.nucleo.catalogo import Catalogo, Metodologia, Periodicidade, Serie
from mcp_sgs.nucleo.fonte import Fonte, Observacao

VALIDADE_VERIFICACAO = timedelta(days=120)
NivelRevisao = Literal["pendente", "verificada_automaticamente", "revisada"]

#: O que só um humano confere (a verificação automática não cobre).
CONFERENCIA_HUMANA = (
    "nome e unidade conferidos nos metadados oficiais do SGS",
    "notas metodológicas e transformações permitidas fazem sentido econômico",
)

#: Quantos dias sem valor novo ainda contam como série atualizada.
_ATUALIZACAO_MAXIMA = {"diaria": 15, "mensal": 200, "trimestral": 300, "anual": 800}


def url_metadados(codigo: int) -> str:
    return (
        "https://www3.bcb.gov.br/sgspub/consultarmetadados/consultarMetadadosSeries.do"
        f"?method=consultarMetadadosSeriesInternet&hdOidSerieMetadados={codigo}"
    )


# ------------------------------------------------------------------ modelos


class Checagem(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    nome: str = Field(description="Identificador da checagem automática.")
    ok: bool
    detalhe: str


class VerificacaoSerie(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    verificado_em: datetime
    primeira_data: date | None = None
    ultima_data: date | None = None
    urls: tuple[str, ...] = ()
    checagens: tuple[Checagem, ...]

    @property
    def passou(self) -> bool:
        return bool(self.checagens) and all(c.ok for c in self.checagens)


class Verificacao(BaseModel):
    """Conteúdo de catalogo/verificacao.json."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    versao: int = 1
    gerado_em: datetime | None = None
    series: dict[int, VerificacaoSerie] = Field(default_factory=dict)


class SituacaoRevisao(BaseModel):
    """Situação da revisão de uma série, com o que foi e o que falta conferir."""

    model_config = ConfigDict(frozen=True)

    nivel: NivelRevisao = Field(
        description="pendente | verificada_automaticamente | revisada (por humano)."
    )
    revisado_por: str | None = None
    revisado_em: date | None = None
    verificado_em: datetime | None = Field(
        default=None, description="Última verificação automática contra a API do SGS."
    )
    checagens: list[Checagem] = Field(default_factory=list)
    falta_conferir: list[str] = Field(
        default_factory=list, description="Itens ainda sem conferência; vazio se revisada."
    )
    ficha: str = Field(description="Caminho da ficha de revisão no repositório.")


# ------------------------------------------------------------------ leitura


def _texto_verificacao() -> str:
    empacotado = resources.files("mcp_sgs").joinpath("catalogo", "verificacao.json")
    if empacotado.is_file():
        return empacotado.read_text(encoding="utf-8")
    repositorio = Path(__file__).resolve().parents[3] / "catalogo" / "verificacao.json"
    if repositorio.is_file():
        return repositorio.read_text(encoding="utf-8")
    return "{}"


def ler_verificacao(texto: str) -> Verificacao:
    return Verificacao.model_validate(json.loads(texto))


@cache
def verificacao_padrao() -> Verificacao:
    return ler_verificacao(_texto_verificacao())


# ------------------------------------------------------------------ avaliação


def caminho_ficha(codigo: int) -> str:
    return f"docs/revisao/fichas/{codigo}.md"


def avaliar(serie: Serie, verificacao: Verificacao, hoje: date) -> SituacaoRevisao:
    registro = verificacao.series.get(serie.codigo)
    verificado_em = registro.verificado_em if registro else None

    def situacao(nivel: NivelRevisao, falta: list[str]) -> SituacaoRevisao:
        return SituacaoRevisao(
            nivel=nivel,
            revisado_por=serie.revisao.por if nivel == "revisada" else None,
            revisado_em=serie.revisao.em if nivel == "revisada" else None,
            verificado_em=verificado_em,
            checagens=list(registro.checagens) if registro else [],
            falta_conferir=falta,
            ficha=caminho_ficha(serie.codigo),
        )

    if serie.revisao.status == "revisada":
        return situacao("revisada", [])

    falta = list(CONFERENCIA_HUMANA) + [f"ficha: {x}" for x in serie.metodologia.lacunas()]
    valida = (
        registro is not None
        and registro.passou
        and hoje - registro.verificado_em.date() <= VALIDADE_VERIFICACAO
    )
    if valida:
        return situacao("verificada_automaticamente", falta)

    if registro is None:
        falta.insert(0, "verificação automática contra a API do SGS (ainda não rodou)")
    elif not registro.passou:
        falhas = ", ".join(c.nome for c in registro.checagens if not c.ok) or "sem checagens"
        falta.insert(0, f"verificação automática falhou ({falhas})")
    else:
        falta.insert(0, f"verificação automática expirou (feita em {verificado_em:%d/%m/%Y})")
    return situacao("pendente", falta)


def avisos_metodologicos(
    serie: Serie,
    inicio: date,
    fim: date,
    hoje: date,
    verificacao: Verificacao | None = None,
) -> list[str]:
    """Avisos que toda resposta com valores desta série deve repassar ao usuário."""
    situacao = avaliar(serie, verificacao or verificacao_padrao(), hoje)
    avisos: list[str] = []
    if situacao.nivel == "pendente":
        avisos.append(
            f"Revisão metodológica pendente para a série {serie.codigo}: nenhum revisor "
            f"conferiu os metadados. Falta: {situacao.falta_conferir[0]}. Confira unidade e "
            f"notas em {url_metadados(serie.codigo)} antes de publicar."
        )
    elif situacao.nivel == "verificada_automaticamente":
        assert situacao.verificado_em is not None  # noqa: S101
        avisos.append(
            f"Série {serie.codigo} verificada automaticamente em "
            f"{situacao.verificado_em:%d/%m/%Y} contra a API do SGS (responde, periodicidade "
            "e atualização conferidas); ainda sem revisão humana de unidade e notas."
        )
    for quebra in serie.metodologia.quebras:
        if inicio < quebra.data <= fim:
            avisos.append(
                f"Quebra de série em {quebra.data:%m/%Y} ({serie.codigo}): {quebra.descricao} "
                f"Comparações que atravessam essa data podem não ser homogêneas. "
                f"Fonte: {quebra.fonte}"
            )
    if serie.metodologia.revisavel:
        detalhe = f" {serie.metodologia.sobre_revisoes}" if serie.metodologia.sobre_revisoes else ""
        avisos.append(
            f"A série {serie.codigo} pode ser revisada pela fonte depois de publicada.{detalhe} "
            "O SGS guarda só a versão atual, sem safras anteriores: cite a data da consulta."
        )
    return avisos


# ------------------------------------------------------------ verificação (rede)


def _checar_periodicidade(serie: Serie, datas: list[date]) -> Checagem:
    p = serie.periodicidade
    if p in (Periodicidade.MENSAL, Periodicidade.TRIMESTRAL):
        fora = [d for d in datas if d.day != 1]
        ok = not fora
        if ok and p == Periodicidade.TRIMESTRAL:
            meses = {d.month for d in datas}
            ok = len(meses) <= 4
        detalhe = f"{len(datas)} datas; declarada {p.value}"
    elif p == Periodicidade.ANUAL:
        ok = all((d.month, d.day) == (1, 1) for d in datas)
        detalhe = f"{len(datas)} datas em 1º de janeiro; declarada anual"
    else:
        recentes = [d for d in datas if d >= max(datas) - timedelta(days=730)]
        ok = len(recentes) >= 100
        detalhe = f"{len(recentes)} datas nos 2 anos finais; declarada diária"
    return Checagem(nome="periodicidade", ok=ok, detalhe=detalhe)


def _primeira_data(fonte: Fonte, codigo: int, antes_de: date, limite: date) -> date | None:
    """Volta em janelas de 10 anos até achar uma janela vazia."""
    primeira: date | None = None
    fim = antes_de - timedelta(days=1)
    while fim >= limite:
        inicio = max(limite, date(fim.year - 9, 1, 1))
        obs = fonte.obter(codigo, inicio, fim).observacoes
        if not obs:
            break
        primeira = min(o.data for o in obs)
        if primeira > inicio:
            break
        fim = inicio - timedelta(days=1)
    return primeira


def verificar_serie(
    serie: Serie,
    fonte: Fonte,
    agora: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> VerificacaoSerie:
    """Checagens automáticas de uma série contra a fonte real (usa a rede)."""
    momento = agora()
    hoje = momento.date()
    anos = 10  # uma janela da API: distingue série parada de código que não responde
    inicio = date(hoje.year - anos, hoje.month, 1)
    resultado = fonte.obter(serie.codigo, inicio, hoje)
    obs: list[Observacao] = list(resultado.observacoes)
    datas = [o.data for o in obs]
    checagens = [
        Checagem(
            nome="responde",
            ok=bool(datas),
            detalhe=f"{len(datas)} valores nos últimos {anos} anos",
        )
    ]
    if not datas:
        return VerificacaoSerie(
            verificado_em=momento, urls=resultado.proveniencia.urls, checagens=tuple(checagens)
        )
    checagens.append(_checar_periodicidade(serie, datas))
    ultima = max(datas)
    atraso = (hoje - ultima).days
    checagens.append(
        Checagem(
            nome="atualizada",
            ok=atraso <= _ATUALIZACAO_MAXIMA[serie.periodicidade.value],
            detalhe=f"último valor em {ultima:%d/%m/%Y} ({atraso} dias)",
        )
    )
    vazios = sum(1 for o in obs if o.valor is None)
    checagens.append(
        Checagem(
            nome="valores_numericos",
            ok=vazios == 0,
            detalhe=f"{vazios} datas sem valor no período recente",
        )
    )
    primeira = _primeira_data(fonte, serie.codigo, min(datas), date(1900, 1, 1))
    primeira = primeira or min(datas)
    fora = [q for q in serie.metodologia.quebras if not primeira <= q.data <= ultima]
    checagens.append(
        Checagem(
            nome="quebras_dentro_da_serie",
            ok=not fora,
            detalhe=(
                "todas as quebras registradas caem dentro da série"
                if not fora
                else "quebras fora da série: " + ", ".join(f"{q.data:%m/%Y}" for q in fora)
            ),
        )
    )
    return VerificacaoSerie(
        verificado_em=momento,
        primeira_data=primeira,
        ultima_data=ultima,
        urls=resultado.proveniencia.urls,
        checagens=tuple(checagens),
    )


# ------------------------------------------------------------------ fichas


def _sim_nao(valor: bool | None) -> str:
    return "a levantar" if valor is None else ("sim" if valor else "não")


def _caixa(ok: bool) -> str:
    return "[x]" if ok else "[ ]"


def ficha_markdown(serie: Serie, verificacao: Verificacao, hoje: date) -> str:
    """Ficha de revisão de uma série, para o revisor conferir e assinar num PR."""
    s = avaliar(serie, verificacao, hoje)
    m: Metodologia = serie.metodologia
    registro = verificacao.series.get(serie.codigo)
    linhas = [
        f"# Ficha de revisão: série {serie.codigo}",
        "",
        "<!-- Gerado por scripts/gerar_fichas.py a partir de catalogo/sgs.yaml e",
        "     catalogo/verificacao.json. Não edite à mão: mude o catálogo e rode o script. -->",
        "",
        f"**{serie.nome}**",
        "",
        f"- Nível de revisão: **{s.nivel}**",
        f"- Metadados oficiais: {url_metadados(serie.codigo)}",
        "",
        "## Catálogo",
        "",
        "| Campo | Valor |",
        "| --- | --- |",
        f"| Unidade | {serie.unidade} |",
        f"| Periodicidade | {serie.periodicidade.value} |",
        f"| Tipo de valor | {serie.tipo_valor.value} |",
        f"| Fonte primária | {serie.fonte_primaria} |",
        f"| Tema | {serie.tema} |",
        f"| Transformações permitidas | {', '.join(serie.transformacoes_permitidas()) or '-'} |",
        f"| Equivalentes oficiais | "
        f"{', '.join(f'{k}: {v}' for k, v in serie.equivalentes.items()) or '-'} |",
        "",
        f"Notas: {serie.notas.strip() or '-'}",
        "",
        "## Ficha metodológica",
        "",
        f"- Valores podem ser revisados depois de publicados: {_sim_nao(m.revisavel)}",
    ]
    if m.sobre_revisoes:
        linhas.append(f"- Sobre as revisões: {m.sobre_revisoes}")
    linhas.append(f"- Divulgação: {m.divulgacao or 'a levantar'}")
    linhas.append("- Documentação oficial:" + ("" if m.documentacao else " a levantar"))
    linhas += [f"  - {u}" for u in m.documentacao]
    if not m.quebras:
        linhas.append(
            "- Quebras de série: nenhuma encontrada no levantamento"
            if m.quebras_levantadas
            else "- Quebras de série: a levantar"
        )
    else:
        situacao = "" if m.quebras_levantadas else " (levantamento ainda incompleto)"
        linhas.append(f"- Quebras de série{situacao}:")
        linhas += [f"  - {q.data:%m/%Y}: {q.descricao} ({q.fonte})" for q in m.quebras]
    if m.antecessora or m.sucessora:
        linhas.append(
            f"- Série antecessora: {m.antecessora or '-'} · sucessora: {m.sucessora or '-'}"
        )
    if m.usos_legais:
        linhas.append("- Usos legais ou contratuais:")
        linhas += [f"  - {u.descricao} ({u.fonte})" for u in m.usos_legais]
    if m.outras_fontes:
        linhas.append("- Mesmo dado em outras fontes: " + "; ".join(m.outras_fontes))
    linhas += ["", "## Verificação automática", ""]
    if registro is None:
        linhas.append("Ainda não rodou (Actions → Verificação do catálogo).")
    else:
        linhas.append(f"Feita em {registro.verificado_em:%d/%m/%Y %H:%M} UTC.")
        if registro.primeira_data and registro.ultima_data:
            linhas.append(
                f"Valores de {registro.primeira_data:%d/%m/%Y} a {registro.ultima_data:%d/%m/%Y}."
            )
        linhas.append("")
        linhas += [f"- {_caixa(c.ok)} {c.nome}: {c.detalhe}" for c in registro.checagens]
    linhas += [
        "",
        "## Conferência humana",
        "",
        "Marque cada item ao conferir nos metadados oficiais e na documentação. Para "
        "assinar, mude `revisao` desta série em catalogo/sgs.yaml para "
        "`{status: revisada, por: <seu nome>, em: <AAAA-MM-DD>}` num PR e rode "
        "`uv run python scripts/gerar_fichas.py`.",
        "",
    ]
    revisada = s.nivel == "revisada"
    linhas += [f"- {_caixa(revisada)} {item}" for item in CONFERENCIA_HUMANA]
    linhas += [
        f"- {_caixa(revisada)} ficha metodológica conferida (revisões, divulgação, documentação)",
        f"- {_caixa(revisada)} quebras de série conferidas",
        "",
    ]
    if revisada:
        linhas.append(f"Revisada por **{s.revisado_por}** em {s.revisado_em:%d/%m/%Y}.")
    else:
        linhas.append("Falta:")
        linhas.append("")
        linhas += [f"- {item}" for item in s.falta_conferir]
    return "\n".join(linhas) + "\n"


def painel_markdown(catalogo: Catalogo, verificacao: Verificacao, hoje: date) -> str:
    """Tabela com a situação de todas as séries (docs/revisao/painel.md)."""
    contagem: dict[str, int] = {"pendente": 0, "verificada_automaticamente": 0, "revisada": 0}
    linhas_tabela = []
    for serie in catalogo.series:
        s = avaliar(serie, verificacao, hoje)
        contagem[s.nivel] += 1
        ficha = (
            "completa"
            if not serie.metodologia.lacunas()
            else (f"{len(serie.metodologia.lacunas())} item(ns) a levantar")
        )
        verificado = f"{s.verificado_em:%d/%m/%Y}" if s.verificado_em else "-"
        linhas_tabela.append(
            f"| [{serie.codigo}](fichas/{serie.codigo}.md) | {serie.nome} | {s.nivel} | "
            f"{ficha} | {verificado} | {s.revisado_por or '-'} |"
        )
    referencia = f"{hoje:%d/%m/%Y}"
    return "\n".join(
        [
            "# Painel da revisão metodológica",
            "",
            "<!-- Gerado por scripts/gerar_fichas.py. Não edite à mão. -->",
            "",
            f"Situação calculada em {referencia} (data da última verificação automática).",
            f"Revisadas: **{contagem['revisada']}** · verificadas automaticamente: "
            f"**{contagem['verificada_automaticamente']}** · pendentes: "
            f"**{contagem['pendente']}** · total: {len(catalogo.series)}.",
            "",
            "Como revisar: [README.md](README.md).",
            "",
            "| Série | Nome | Nível | Ficha | Verificada em | Revisada por |",
            "| --- | --- | --- | --- | --- | --- |",
            *linhas_tabela,
            "",
        ]
    )


def data_de_referencia(verificacao: Verificacao) -> date:
    """Data usada nas fichas: a da última verificação, para o resultado ser estável."""
    return verificacao.gerado_em.date() if verificacao.gerado_em else date(2026, 12, 13)
