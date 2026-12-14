"""Passos de renda_fixa.feature: taxa_equivalente."""

from __future__ import annotations

from decimal import Decimal

from pytest_bdd import parsers, scenarios, then, when

from testes.aceitacao.conftest import Mundo

scenarios("funcionalidades/renda_fixa.feature")

SENTIDOS = {
    "de isento para tributado": "isento_para_tributado",
    "de tributado para isento": "tributado_para_isento",
}


def _numero(texto: str) -> Decimal:
    return Decimal(texto.replace(",", "."))


@when(
    parsers.re(
        r"converto (?P<taxa>[\d,]+)% do CDI (?P<sentido>de \w+ para \w+) em (?P<dias>\d+) dias"
    )
)
def converter(mundo: Mundo, taxa: str, sentido: str, dias: str) -> None:
    mundo.chamar(
        "taxa_equivalente",
        {
            "taxa": float(_numero(taxa)),
            "forma": "percentual_cdi",
            "prazo_dias": int(dias),
            "sentido": SENTIDOS[sentido],
        },
    )


@then(parsers.parse("a taxa equivalente é {taxa}% do CDI"))
def taxa_equivalente(mundo: Mundo, taxa: str) -> None:
    # Comparação exata, com as quatro casas que a ferramenta devolve.
    assert Decimal(mundo.resposta["taxa_equivalente"]) == _numero(taxa)
    assert mundo.resposta["taxa_equivalente"] == taxa.replace(",", ".")


@then(parsers.re(r"a alíquota de IR (aplicada )?é (?P<aliquota>[\d,]+)%"))
def aliquota(mundo: Mundo, aliquota: str) -> None:
    assert Decimal(mundo.resposta["aliquota_ir"]) == _numero(aliquota)


@then(parsers.parse("a fórmula informada é {formula}"))
def formula(mundo: Mundo, formula: str) -> None:
    assert mundo.resposta["formula"].endswith(formula)


@then(parsers.parse("a fonte legal é a {lei}"))
def fonte_legal(mundo: Mundo, lei: str) -> None:
    assert mundo.resposta["fonte_legal"].startswith(lei)
    assert "https://www.planalto.gov.br/" in mundo.resposta["fonte_legal"]
