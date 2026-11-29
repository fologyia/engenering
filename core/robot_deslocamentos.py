"""Deslocamentos em serviço (ELS) do modelo do Autodesk Robot.

Deslocamento horizontal dos nós dos pilares (tabela de deslocamentos dos nós, eixos globais) contra
H/divisor e flecha das vigas (tabela de deflexões das barras, relativa à corda) contra L/divisor,
com os limites do critério Anglo (Tabelas 3 e 4). As combinações de serviço montadas pela soma dos
casos simples já vêm com os deslocamentos somados (``core/robot.py``). A tabela de deflexões sem
pontos de divisão traz só o máximo de cada barra, que não se soma: aí a flecha vem da envoltória do
Robot (ELS+ e ELS−), que já é o máximo entre as combinações da família. Sem Streamlit.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from core import criterio_anglo as ca

OK = "OK"
NAO_OK = "NÃO OK"


@dataclass(frozen=True)
class LinhaDeDeslocamento:
    elemento: str  # "Nó 12" ou "Barra 7"
    referencia_m: float  # H acima da base ou L da barra
    deslocamento_mm: float
    combinacao: str
    limite_mm: float

    @property
    def razao(self) -> float:
        return self.deslocamento_mm / self.limite_mm if self.limite_mm > 0 else math.inf

    @property
    def status(self) -> str:
        return OK if self.razao <= 1.0 + 1e-9 else NAO_OK


def familias_de_servico(modelo: Mapping[str, Any]) -> dict[str, str]:
    """As famílias de combinações com deslocamentos (ELS, ELU…): código → nome."""
    casos = modelo.get("casos", {})
    com_valores = set(modelo.get("deslocamentos") or {}) | set(modelo.get("deflexoes") or {})
    familias = {c.split("/")[0] for c in com_valores if "/" in c}
    familias |= set(modelo.get("deflexoes_envoltorias") or {})
    return {f: casos[f]["nome"] for f in sorted(familias, key=int) if f in casos}


def _combinacoes(modelo: Mapping[str, Any], familia: str, valores: Mapping[str, Any]) -> list[str]:
    return [c for c in valores if c.split("/")[0] == familia and "/" in c]


def _nome(modelo: Mapping[str, Any], codigo: str) -> str:
    return modelo["casos"].get(codigo, {}).get("nome") or codigo


def horizontais(
    modelo: Mapping[str, Any], familia: str, limite: ca.LimiteDeDeslocamento
) -> list[LinhaDeDeslocamento]:
    """Maior deslocamento horizontal de cada nó acima dos apoios, entre as combinações da família."""
    valores = modelo.get("deslocamentos") or {}
    nos = {str(k): v for k, v in modelo["nos"].items()}
    apoiados = [str(n) for n in modelo.get("nos_apoiados", ())]
    if not apoiados:
        return []
    z_base = min(nos[n][2] for n in apoiados if n in nos)
    linhas = []
    for no, ponto in nos.items():
        altura = ponto[2] - z_base
        if no in apoiados or altura <= 1e-6:
            continue
        candidatos = [
            (math.hypot(valores[c][no][0], valores[c][no][1]), c)
            for c in _combinacoes(modelo, familia, valores)
            if no in valores[c]
        ]
        if not candidatos:
            continue
        maior, codigo = max(candidatos)
        linhas.append(
            LinhaDeDeslocamento(
                f"Nó {no}", altura, maior, _nome(modelo, codigo), limite.limite_mm(altura * 1000)
            )
        )
    return sorted(linhas, key=lambda r: -r.razao)


def flechas(
    modelo: Mapping[str, Any],
    familia: str,
    limite: ca.LimiteDeDeslocamento,
    barras: Sequence[str],
) -> list[LinhaDeDeslocamento]:
    """Maior flecha (relativa à corda, nos dois eixos locais) de cada barra indicada: entre as
    combinações da família e, quando veio, a envoltória do Robot (maior |UY| e |UZ| de + e −)."""
    valores = modelo.get("deflexoes") or {}
    envoltorias = modelo.get("deflexoes_envoltorias") or {}
    envoltoria_rotulo = f"{_nome(modelo, familia)}± (envoltória do Robot)"
    nos = modelo["nos"]
    linhas = []
    for barra in barras:
        ficha = modelo["barras"].get(barra)
        if ficha is None:
            continue
        comprimento = math.dist(nos[str(ficha["nos"][0])], nos[str(ficha["nos"][1])])
        candidatos = [
            (math.hypot(v[1], v[2]), _nome(modelo, c))
            for c in _combinacoes(modelo, familia, valores)
            for v in valores[c].get(barra, {}).values()
        ]
        envoltoria = envoltorias.get(familia, {}).get(barra)
        if envoltoria is not None:
            candidatos.append((math.hypot(envoltoria[1], envoltoria[2]), envoltoria_rotulo))
        if not candidatos:
            continue
        maior, combinacao = max(candidatos)
        linhas.append(
            LinhaDeDeslocamento(
                f"Barra {barra}",
                comprimento,
                maior,
                combinacao,
                limite.limite_mm(comprimento * 1000),
            )
        )
    return sorted(linhas, key=lambda r: -r.razao)


CABECALHOS = [
    "Elemento",
    "Referência (m)",
    "Deslocamento (mm)",
    "Combinação",
    "Limite (mm)",
    "Razão",
    "Situação",
]


def linhas_da_tabela(linhas: Sequence[LinhaDeDeslocamento]) -> list[list[str]]:
    def n(v: float, casas: int = 2) -> str:
        return f"{v:.{casas}f}".replace(".", ",")

    return [
        [
            r.elemento,
            n(r.referencia_m),
            n(r.deslocamento_mm, 1),
            r.combinacao,
            n(r.limite_mm, 1),
            n(r.razao),
            r.status,
        ]
        for r in linhas
    ]
