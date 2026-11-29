"""Enviar do Robot: tabelas ou nota de cálculo do Autodesk Robot, casos, perfis e relatório."""

from __future__ import annotations

import streamlit as st

from components import robot_ui
from components.robustez import secao_protegida
from components.ui import cabecalho_pagina, configurar_pagina
from core.project_store import obter_projeto_ativo

configurar_pagina("Enviar do Robot", ":material/publish:")
cabecalho_pagina(
    "Enviar do Robot",
    "Envie as tabelas (TXT, XLSX, CSV ou coladas) ou a nota de cálculo HTML/RTF do Autodesk "
    "Robot, confira a prévia e confirme os casos e os perfis das barras.",
    categoria="Modelo estrutural",
    icone=":material/publish:",
    cor="violet",
    acoes=(
        ("app_pages/origem_do_modelo.py", "Origem do modelo", ":material/swap_horiz:"),
        ("app_pages/esforcos_modelo.py", "Verificar as barras", ":material/fact_check:"),
    ),
)

projeto = obter_projeto_ativo()
if projeto is None:
    st.info(
        "Nenhum projeto ativo. Abra ou crie um em **Projetos**: a remessa do Robot fica "
        "guardada no projeto.",
        icon=":material/folder_off:",
    )
    st.stop()

with secao_protegida("Tabelas e resultados do Robot"):
    robot_ui.mostrar_envio(projeto)
