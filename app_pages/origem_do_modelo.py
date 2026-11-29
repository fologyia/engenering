"""Origem do modelo: o projeto usa o modelo do SolidWorks ou o do Autodesk Robot."""

from __future__ import annotations

import streamlit as st

from components.base_tecnica_ui import gravar_campos_do_projeto
from components.ui import cabecalho_pagina, configurar_pagina
from core import esforcos_modelo as em
from core import robot
from core.project_store import CAMPO_GRAVACAO, obter_projeto_ativo

configurar_pagina("Origem do modelo", ":material/conversion_path:")
cabecalho_pagina(
    "Origem do modelo",
    "De onde vêm os esforços e as reações do projeto: do SolidWorks Simulation ou do Autodesk "
    "Robot. As verificações, as reações nas bases e o botão Trazer do modelo usam a origem ativa.",
    categoria="Modelo estrutural",
    icone=":material/conversion_path:",
    cor="violet",
)

projeto = obter_projeto_ativo()
if projeto is None:
    st.info(
        "Nenhum projeto ativo. Abra ou crie um em **Projetos**: a origem do modelo fica "
        "guardada no projeto.",
        icon=":material/folder_off:",
    )
    st.stop()

ativo = robot.ROBOT if robot.ativo(projeto) else robot.SOLIDWORKS
modelo_robot = robot.modelo_do_projeto(projeto)
dados_sw = em.de_dicionario(projeto.get("esforcos_do_modelo") or {})

st.markdown(f"**Origem ativa:** {ativo}")
colunas = st.columns(2)
with colunas[0], st.container(border=True):
    st.markdown("##### SolidWorks Simulation")
    if dados_sw.casos:
        st.caption(
            f"{len(dados_sw.casos)} caso(s) de carga e {len(dados_sw.membros)} barra(s) gravados."
        )
    else:
        st.caption("Nenhum resultado do SolidWorks enviado.")
    st.page_link(
        "app_pages/esforcos_modelo.py",
        label="Enviar do SolidWorks",
        icon=":material/upload_file:",
    )
    st.caption(
        "Ferramentas só do SolidWorks: nomes das barras, pilares do modelo, sensores, modelo em 3D "
        "e lista de material."
    )
    if ativo != robot.SOLIDWORKS and st.button(
        "Usar o SolidWorks neste projeto", icon=":material/conversion_path:", key="origem_usar_sw"
    ):
        if gravar_campos_do_projeto(
            {robot.CAMPO_ORIGEM: robot.SOLIDWORKS},
            "Modelo ativo: SolidWorks",
            gravacao_esperada=projeto.get(CAMPO_GRAVACAO),
        ):
            st.rerun()
with colunas[1], st.container(border=True):
    st.markdown("##### Autodesk Robot")
    if modelo_robot:
        st.caption(
            f"{modelo_robot['nome']} · revisão {modelo_robot['revisao']} · "
            f"{len(modelo_robot['barras'])} barra(s), {len(modelo_robot['casos'])} casos e "
            "combinações."
        )
    else:
        st.caption("Nenhuma remessa do Robot enviada.")
    st.page_link(
        "app_pages/enviar_do_robot.py",
        label="Enviar do Robot",
        icon=":material/publish:",
    )
    if (
        ativo != robot.ROBOT
        and modelo_robot
        and st.button(
            "Usar o Robot neste projeto", icon=":material/conversion_path:", key="origem_usar_robot"
        )
    ):
        if gravar_campos_do_projeto(
            {robot.CAMPO_ORIGEM: robot.ROBOT},
            "Modelo ativo: Autodesk Robot",
            gravacao_esperada=projeto.get(CAMPO_GRAVACAO),
        ):
            st.rerun()
