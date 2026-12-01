"""Validação independente da placa de base: cada caso calculado à mão contra o motor.

Os casos e as tolerâncias estão em :mod:`casos_validacao_placa_base`; o relatório de homologação
(``docs/validacao_placa_base.md``) sai deles pelo ``scripts/relatorio_validacao_placa_base.py``.
"""

from __future__ import annotations

import pytest
from casos_validacao_placa_base import CASOS


@pytest.mark.parametrize("fazer_caso", CASOS, ids=lambda f: f.__name__)
def test_caso_de_validacao(fazer_caso):
    caso = fazer_caso()
    assert caso.comparacoes, caso.numero
    falhas = [
        f"{c.grandeza}: esperado {c.esperado!r}, obtido {c.obtido!r} (tolerância {c.tolerancia:.3g})"
        for c in caso.comparacoes
        if not c.passa
    ]
    assert not falhas, f"caso {caso.numero} — {caso.titulo}: " + "; ".join(falhas)
