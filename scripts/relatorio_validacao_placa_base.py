"""Gera o relatório de homologação da placa de base (``docs/validacao_placa_base.md``).

Roda os casos de ``tests/validacao_placa_base/casos_validacao_placa_base.py`` — o esperado
calculado à mão contra o obtido pelo motor — e escreve, para cada caso, o método, as entradas e a
tabela com o esperado, o obtido, os desvios, a tolerância e a situação.

    .venv/Scripts/python.exe scripts/relatorio_validacao_placa_base.py
"""

from __future__ import annotations

import math
import sys
from datetime import date
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "tests" / "validacao_placa_base"))

from casos_validacao_placa_base import CASOS, Comparacao  # noqa: E402

SAIDA = RAIZ / "docs" / "validacao_placa_base.md"


def _numero(valor: float) -> str:
    if not math.isfinite(valor):
        return str(valor)
    if valor == 0:
        return "0"
    if abs(valor) >= 1e5 or abs(valor) < 1e-3:
        return f"{valor:.6e}".replace(".", ",")
    return f"{valor:.6g}".replace(".", ",")


def _linha(c: Comparacao) -> str:
    relativo = c.desvio_relativo
    rel = "—" if relativo is None else f"{100 * relativo:+.4f} %".replace(".", ",")
    situacao = "atende" if c.passa else "**não atende**"
    return (
        f"| {c.grandeza} | {_numero(c.esperado)} | {_numero(c.obtido)} | {c.unidade} | "
        f"{_numero(c.desvio)} | {rel} | {_numero(c.tolerancia)} | {situacao} |"
    )


def main() -> int:
    casos = [fazer() for fazer in CASOS]
    total = sum(len(caso.comparacoes) for caso in casos)
    falhas = sum(1 for caso in casos for c in caso.comparacoes if not c.passa)
    partes = [
        "# Validação independente da placa de base",
        "",
        f"Gerado em {date.today():%d/%m/%Y} por `scripts/relatorio_validacao_placa_base.py`, a "
        "partir dos casos de `tests/validacao_placa_base/casos_validacao_placa_base.py`. Cada "
        "esperado é calculado à mão, com as fórmulas da norma escritas de novo, sem usar as "
        "funções do motor; o obtido é o que `core/base_de_pilar.py` devolve.",
        "",
        f"**Resultado: {total - falhas} de {total} grandezas atendem em {len(casos)} casos.**",
        "",
        "Tolerâncias (critério interno, não da norma): conta fechada com as mesmas entradas "
        "0,001 %; equilíbrio 0,01 % com folga absoluta perto de zero; integração numérica própria "
        "0,1 %; coeficiente da ACI 318M (SI) contra o original em in-lb 2,5 % (os da ACI 318M são "
        "os in-lb arredondados para baixo, até 2,1 %, a favor da segurança).",
        "",
    ]
    for caso in casos:
        partes += [
            f"## Caso {caso.numero} — {caso.titulo}",
            "",
            f"- **Método:** {caso.metodo}",
            f"- **Entradas:** {caso.entradas}",
            "",
            "| Grandeza | Esperado | Obtido | Unidade | Desvio | Desvio % | Tolerância | Situação |",
            "|---|---|---|---|---|---|---|---|",
            *(_linha(c) for c in caso.comparacoes),
            "",
        ]
    SAIDA.write_text("\n".join(partes), encoding="utf-8")
    print(f"{SAIDA.relative_to(RAIZ)}: {total - falhas}/{total} grandezas atendem")
    return 1 if falhas else 0


if __name__ == "__main__":
    raise SystemExit(main())
