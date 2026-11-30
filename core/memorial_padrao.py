"""O preenchimento padrão do memorial Anglo (data/memorial_anglo_padrao.json).

Os textos preenchem o que estiver vazio no Memorial de cálculo, e o botão "Preencher com o padrão"
troca todos os campos de uma vez. Sem o arquivo (ou com ele estragado), não há padrão: o memorial
sai com "[a preencher]" como antes.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

ARQUIVO = Path(__file__).resolve().parent.parent / "data" / "memorial_anglo_padrao.json"
GRUPOS = ("contexto_estrutural", "identificacao", "anglo")


@lru_cache(maxsize=1)
def _ler() -> dict[str, dict[str, Any]]:
    try:
        bruto = json.loads(ARQUIVO.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(bruto, dict):
        return {}
    return {g: dict(bruto[g]) for g in GRUPOS if isinstance(bruto.get(g), dict)}


def padrao(grupo: str) -> dict[str, Any]:
    """Os valores padrão de um grupo (cópia: quem usa pode alterar)."""
    return dict(_ler().get(grupo, {}))


def vazio(valor: Any) -> bool:
    return (
        valor is None
        or (isinstance(valor, str | list | tuple | dict) and not valor)
        or (isinstance(valor, str) and not valor.strip())
    )


def completar(grupo: str, atuais: dict[str, Any] | None) -> dict[str, Any]:
    """Os valores ``atuais`` com o padrão onde estão vazios (ou faltam)."""
    saida = dict(atuais or {})
    for chave, valor in padrao(grupo).items():
        if vazio(saida.get(chave)):
            saida[chave] = valor
    return saida
