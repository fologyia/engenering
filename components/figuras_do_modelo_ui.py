"""As figuras do modelo do Robot na página — as mesmas que vão para o memorial.

Cada figura sai de :mod:`core.figuras_do_modelo` (e os capítulos de :mod:`core.memorial_estrutura`):
o que a pessoa vê na tela é o que o Word e o PDF levam. Guardadas em cache pela assinatura da
remessa, para não redesenhar a cada clique.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

import streamlit as st

from components.figuras import mostrar_figura
from core import figuras_do_modelo as fm
from core import robot_cargas as rc

_VENTO = re.compile(r"vento\s*([XY])\s*([+\-−])", re.I)


def _chave(modelo: Mapping[str, Any]) -> str:
    return f"{modelo.get('assinatura')}|{len(modelo.get('cargas') or [])}"


@st.cache_data(show_spinner=False, max_entries=64)
def _figura(chave: str, tipo: str, argumento: str, _modelo: Mapping[str, Any]) -> bytes | None:
    del chave  # só identifica a remessa no cache
    est = fm.da_estrutura_do_robot(_modelo)
    if est is None:
        return None
    if tipo == "3d":
        return fm.modelo_3d(est)
    if tipo == "secoes":
        return fm.secoes(est)
    if tipo == "fila":
        return fm.elevacao(est, 1, float(argumento))
    if tipo == "eixo":
        return fm.elevacao(est, 0, float(argumento))
    if tipo == "planta":
        return fm.planta(est, float(argumento))
    if tipo == "caso":
        nome = str((_modelo.get("casos") or {}).get(argumento, {}).get("nome") or "")
        vento = _VENTO.search(nome)
        direcao = (vento[1].upper() + ("+" if vento[2] == "+" else "−")) if vento else ""
        return fm.cargas_do_caso(est, rc.cargas_nas_barras(_modelo, argumento), vento=direcao)
    if tipo == "deformada":
        return fm.deformada(
            est,
            (_modelo.get("deslocamentos") or {}).get(argumento) or {},
            _modelo.get("nos") or {},
        )
    return None


@st.cache_data(show_spinner=False, max_entries=8)
def _bases(chave: str, _modelo: Mapping[str, Any]) -> list[tuple[bytes, str]]:
    from core import memorial_estrutura as me

    del chave
    est = fm.da_estrutura_do_robot(_modelo)
    if est is None:
        return []
    return [
        (b["png"], str(b.get("legenda") or ""))
        for s in me.fundacoes(_modelo, est)
        for b in s["blocos"]
        if b.get("tipo") == "imagem" and b.get("png")
    ]


def _mostrar(png: bytes | None, legenda: str = "") -> None:
    if png:
        mostrar_figura(png, legenda or None)
    else:
        st.caption("Sem dados para esta figura.")


def mostrar_figuras_do_modelo(modelo: Mapping[str, Any]) -> None:
    """Abas com o modelo em 3D, as seções, as elevações, as plantas, as cargas de cada caso, a
    deformada das combinações de serviço e as bases."""
    est = fm.da_estrutura_do_robot(modelo)
    if est is None:
        return
    chave = _chave(modelo)
    with st.expander("Figuras do modelo — as mesmas do memorial", icon=":material/view_in_ar:"):
        abas = st.tabs(
            ["Modelo 3D", "Seções", "Elevações", "Plantas", "Cargas", "Deformada (ELS)", "Bases"]
        )
        with abas[0]:
            _mostrar(_figura(chave, "3d", "", modelo), "Modelo de cálculo.")
        with abas[1]:
            _mostrar(_figura(chave, "secoes", "", modelo), "Identificação das seções das barras.")
        with abas[2]:
            planos = [("fila", v, f"Fila Y = {fm.n(v)} m") for v in fm.planos_de_elevacao(est, 1)]
            planos += [("eixo", v, f"Eixo X = {fm.n(v)} m") for v in fm.planos_de_elevacao(est, 0)]
            if not planos:
                st.caption("O modelo não tem filas nem eixos com barras no mesmo plano.")
            colunas = st.columns(2)
            for k, (tipo, valor, rotulo) in enumerate(planos):
                with colunas[k % 2]:
                    _mostrar(_figura(chave, tipo, repr(valor), modelo), f"Elevação – {rotulo}.")
        with abas[3]:
            (_, _), (_, _), (z0, _) = fm.limites(est)
            colunas = st.columns(3)
            for k, cota in enumerate(fm.niveis(est)):
                with colunas[k % 3]:
                    _mostrar(
                        _figura(chave, "planta", repr(cota), modelo),
                        f"Planta – El. {fm.n(cota - z0)} m.",
                    )
        with abas[4]:
            casos = {
                codigo: c
                for codigo, c in (modelo.get("casos") or {}).items()
                if c.get("tipo") == "Casos" and rc.cargas_nas_barras(modelo, codigo)
            }
            if not casos:
                st.caption(
                    "A remessa não trouxe a tabela de cargas: envie o relatório completo do Robot "
                    "(RTF) para ver cada carregamento desenhado."
                )
            else:
                escolhido = st.selectbox(
                    "Caso",
                    list(casos),
                    format_func=lambda c: (
                        f"{casos[c].get('legenda') or c} – {casos[c].get('nome')}"
                    ),
                    key=f"fig_modelo_caso_{chave}",
                )
                _mostrar(
                    _figura(chave, "caso", escolhido, modelo),
                    "Carga nas barras em kN/m, eixos globais.",
                )
        with abas[5]:
            servico = [
                codigo
                for codigo in (modelo.get("deslocamentos") or {})
                if "/" in codigo
                and "ELS"
                in str((modelo.get("casos") or {}).get(codigo, {}).get("nome", "")).upper()
            ]
            if not servico:
                st.caption("A remessa não trouxe deslocamentos das combinações de serviço.")
            else:
                escolhida = st.selectbox(
                    "Combinação de serviço",
                    servico,
                    format_func=lambda c: str(modelo["casos"].get(c, {}).get("nome") or c),
                    key=f"fig_modelo_els_{chave}",
                )
                _mostrar(_figura(chave, "deformada", escolhida, modelo), "Deformada exagerada.")
        with abas[6]:
            figuras = _bases(chave, modelo)
            if not figuras:
                st.caption("Sem reações dos casos simples na remessa.")
            for png, legenda in figuras:
                _mostrar(png, legenda)


def mostrar_aproveitamento(modelo: Mapping[str, Any], aproveitamento: Mapping[str, float]) -> None:
    """O mapa de cores do aproveitamento de cada barra — a mesma figura do memorial."""
    est = fm.da_estrutura_do_robot(modelo)
    if est is None or not aproveitamento:
        return
    with st.expander(
        "Aproveitamento no modelo — a mesma figura do memorial", icon=":material/map:"
    ):
        _mostrar(
            fm.aproveitamento_3d(est, aproveitamento),
            "Aproveitamento de cada barra (escala de cores; acima de 100 %, o número).",
        )
