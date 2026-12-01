"""Painel industrial: a central técnica do projeto ativo.

Ferramentas organizadas por disciplina (os mesmos grupos do menu "Cálculos técnicos", em
:mod:`core.navegacao` — cada cartão só lista páginas que existem), retomada da última análise, o
estado de integridade técnica de cada verificação e o caminho do projeto. A carteira de projetos
(que morava aqui até a rev. 01 do redesign) agora fica na Gestão de projetos.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import streamlit as st

from components.base_tecnica_help import AJUDA as AJUDA_BASE
from components.base_tecnica_ui import mapa_do_projeto
from components.integridade_ui import consolidacao, mais_critica, tabela_de_verificacoes
from components.project_tools import sincronizar_projeto_ativo
from components.robustez import secao_protegida
from components.workspace_ui import (
    cabecalho_workspace,
    dados_da_carteira,
    data_curta,
    estado_vazio,
    faixa_projeto_ativo,
    selo_integridade,
)
from core import navegacao as nv
from core import preferencias_menu as pm
from core.integridade_tecnica import integridade_do_projeto

st.set_page_config(
    page_title="Painel industrial",
    page_icon=":material/engineering:",
    layout="wide",
)

projeto = sincronizar_projeto_ativo()
cabecalho_workspace(
    "Painel industrial",
    "Central de análise e dimensionamento técnico do projeto ativo.",
    chave="painel",
    notificacoes=dados_da_carteira()["notificacoes"],
    ajuda_modulo="Painel industrial",
)
faixa_projeto_ativo(projeto, chave="painel")
integridade = None
with secao_protegida("leitura da integridade"):
    integridade = integridade_do_projeto(projeto) if projeto else None


def _cartao(grupo: nv.GrupoMenu) -> None:
    with st.container(border=True, height="stretch"):
        st.markdown(f"##### {grupo.icone} {grupo.nome}", help=grupo.descricao)
        st.caption(grupo.resumo or grupo.descricao)
        with st.popover(
            f"Ferramentas ({len(grupo.itens)})",
            icon=":material/apps:",
            width="stretch",
            key=f"painel_ferramentas_{grupo.nome}",
        ):
            for secao, itens in grupo.secoes():
                if secao:
                    st.caption(secao.upper())
                for item in itens:
                    st.page_link(
                        item.pagina,
                        label=item.titulo,
                        icon=item.icone,
                        help=item.tarefa,
                        width="stretch",
                    )


# ------------------------------------------------------------ Disciplinas
with secao_protegida("disciplinas"):
    st.subheader("Disciplinas de engenharia")
    grupos = [
        *nv.disciplinas(),
        *nv.grupos_da_area(nv.AREA_DOCUMENTOS),
        *nv.grupos_da_area(nv.AREA_BIBLIOTECA),
    ]
    for inicio in range(0, len(grupos), 3):
        colunas = st.columns(3)
        for coluna, grupo in zip(colunas, grupos[inicio : inicio + 3], strict=False):
            with coluna:
                _cartao(grupo)


def _registro_mais_recente(linhas: list[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
    return sorted(linhas, key=lambda linha: linha["criado_em"], reverse=True)


# ------------------------------------------------------------ Continuar análise
with secao_protegida("continuar análise"):
    st.subheader("Continuar análise técnica")
    recentes = [
        item
        for item in (nv.item_da_pagina(caminho) for caminho in pm.recentes())
        if item is not None and nv.grupo_da_pagina(item.pagina) in nv.disciplinas()
    ]
    registros = _registro_mais_recente(integridade["registros"]) if integridade else []
    if not registros and not recentes:
        estado_vazio(
            "Nada para retomar ainda",
            "Os cálculos registrados no projeto ativo e as últimas ferramentas abertas aparecem "
            "aqui. Escolha uma disciplina acima para começar.",
        )
    for linha in registros[:3]:
        with st.container(border=True, horizontal=True, vertical_alignment="center"):
            with st.container(gap=None):
                st.markdown(f"**{linha['titulo']}**")
                st.caption(
                    f"{linha['verificacao']} · registrado em {data_curta(linha['criado_em'])}"
                    + (f" · {linha['peca']}" if linha["peca"] else "")
                )
            selo_integridade(linha["estado"], atencao=linha["atencao"])
            if linha["pagina"]:
                st.page_link(
                    linha["pagina"],
                    label="Continuar",
                    icon=":material/play_arrow:",
                    help="Abre o módulo deste cálculo. Os valores digitados nesta sessão "
                    "continuam nos campos; as entradas gravadas estão no registro (Gestão de "
                    "projetos → Cálculos).",
                )
            st.page_link(
                "app_pages/gestao_projetos.py",
                label="Ver registro",
                icon=":material/receipt_long:",
                query_params={"vista": "Projeto", "aba": "calculos"},
            )
    if recentes:
        st.caption(
            "Últimas ferramentas abertas: " + " · ".join(item.titulo for item in recentes[:4]) + "."
        )
        with st.container(horizontal=True):
            for item in recentes[:4]:
                st.page_link(item.pagina, label=item.titulo, icon=item.icone)

# ------------------------------------------------------------ Integridade técnica
with secao_protegida("integridade técnica"):
    st.subheader("Integridade técnica do projeto")
    if not projeto or integridade is None:
        st.caption("Abra um projeto para ver o estado das verificações registradas nele.")
    else:
        consolidacao(integridade)
        critica = mais_critica(integridade)
        if critica and critica["estado"] not in ("Atendido", "Não aplicável") and critica["pagina"]:
            with st.container(horizontal=True, vertical_alignment="center"):
                st.markdown(
                    f":material/priority_high: Verificação mais crítica: **{critica['verificacao']}**"
                    f" — {critica['governante']}"
                )
                st.page_link(
                    critica["pagina"],
                    label="Abrir o cálculo",
                    icon=":material/arrow_forward:",
                )
        with st.container(border=True):
            tabela_de_verificacoes(integridade, chave="painel_integridade")

# ------------------------------------------------------------ Caminho do projeto
with secao_protegida("caminho do projeto"):
    mapa_do_projeto(AJUDA_BASE["sec_mapa"])

st.caption(
    ":material/engineering: Ferramenta de cálculo e conferência. O projeto e a responsabilidade "
    "técnica continuam do engenheiro habilitado; o painel lê os registros e não recalcula nada."
)
