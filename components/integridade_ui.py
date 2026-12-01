"""Painel de integridade técnica: estado de cada verificação e a consolidação do projeto.

Mostra o que :mod:`core.integridade_tecnica` classificou, sem recalcular nada. A verificação mais
crítica tem o atalho para o módulo que a calculou; a aprovação formal de engenharia aparece
separada da verificação automática.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import streamlit as st

from components.workspace_ui import selo_integridade
from core import integridade_tecnica as it


def _utilizacao(valor: float | None) -> str:
    if valor is None:
        return "—"
    texto = f"{valor:.0%}"
    if valor > it.LIMITE_UTILIZACAO:
        return f":red[**{texto}**]"
    if valor >= it.LIMIAR_ATENCAO:
        return f":orange[**{texto}**]"
    return texto


def consolidacao(integridade: Mapping[str, Any]) -> None:
    """Estado consolidado (verificação automática) e aprovação formal, lado a lado."""
    consolidado = integridade["consolidacao"]
    aprovacao = integridade["aprovacao_formal"]
    with st.container(horizontal=True):
        with st.container(border=True):
            st.caption("Verificação automática")
            selo_integridade(consolidado["estado"])
            st.markdown(consolidado["texto"])
        with st.container(border=True):
            st.caption("Aprovação formal de engenharia")
            if aprovacao["aprovado"]:
                st.badge("Aprovado", color="green", icon=":material/verified:")
            else:
                st.badge("Sem aprovação formal", color="gray", icon=":material/pending:")
            st.markdown(aprovacao["texto"])


def tabela_de_verificacoes(integridade: Mapping[str, Any], *, chave: str) -> None:
    """Uma linha por verificação (módulo), da mais crítica para a menos."""
    verificacoes = integridade["verificacoes"]
    if not verificacoes and not integridade["sem_verificacao"]:
        st.caption(
            "Nenhum cálculo registrado. Registre o resultado nos módulos (botão de registro no fim "
            "de cada página) para ele aparecer aqui."
        )
        return
    cabecalho = st.columns([3, 1.2, 2.2, 3, 1.2])
    for coluna, rotulo in zip(
        cabecalho,
        ("Verificação", "Utilização", "Estado", "Governante / motivo", ""),
        strict=True,
    ):
        coluna.caption(rotulo)
    for indice, linha in enumerate(verificacoes):
        c1, c2, c3, c4, c5 = st.columns([3, 1.2, 2.2, 3, 1.2], vertical_alignment="center")
        c1.markdown(f"**{linha['verificacao']}**  \n:small[{linha['registros']} registro(s)]")
        c2.markdown(_utilizacao(linha["utilizacao"]))
        with c3:
            selo_integridade(linha["estado"], atencao=linha["atencao"])
        c4.markdown(f"{linha['governante']}  \n:small[{linha['motivo']}]")
        if linha["pagina"]:
            with c5:
                st.page_link(
                    linha["pagina"],
                    label="Abrir",
                    icon=":material/arrow_forward:",
                    help="Abre o módulo que fez este cálculo.",
                )
        if indice < len(verificacoes) - 1:
            st.html('<hr style="margin:0.15rem 0;border:0;border-top:1px solid #E2E8F0">')
    sem = integridade["sem_verificacao"]
    if sem:
        st.warning(
            f"{len(sem)} item(ns) do escopo físico sem nenhum cálculo ligado (não verificados): "
            + ", ".join(item["rotulo"] for item in sem[:6])
            + ("…" if len(sem) > 6 else "")
            + ".",
            icon=":material/radio_button_unchecked:",
        )
    st.caption(
        "Utilização = demanda/capacidade registrada pelo módulo; acima de 100 % não atende, e a "
        "partir de 85 % aparece em âmbar só como aviso. Os critérios, fatores e equações são os de "
        "cada módulo — este painel não recalcula nada."
    )


def mais_critica(integridade: Mapping[str, Any]) -> dict[str, Any] | None:
    """A verificação que governa o projeto (a primeira da lista ordenada), se houver."""
    verificacoes = integridade["verificacoes"]
    return verificacoes[0] if verificacoes else None
