"""Placas de base: base de pilar de perfil I, H ou U pela ABNT NBR 8800:2025, Subseção 6.7."""

from __future__ import annotations

import hashlib
import math

import pandas as pd
import streamlit as st

from components import robot_esforcos_ui as robot_ui
from components.edicao_de_tabela import com_edicoes
from components.figuras import mostrar_figura
from components.placa_de_base_help import AJUDA
from components.project_tools import botao_registrar_calculo
from components.robustez import secao_protegida
from components.ui import cabecalho_pagina, configurar_pagina
from components.verification_table import mostrar_verificacoes_por_status, texto_markdown
from core import base_de_pilar as bp
from core import load_combinations as comb
from core import placa_base_pilares as pbp
from core import placa_flexivel as pflex
from core import soldas as sd
from core.desenho_placa_base import figura_da_base
from core.desenho_placa_base_contas import figura_da_placa_flexivel, figuras_das_contas
from core.project_store import CAMPO_GRAVACAO, obter_projeto_ativo
from core.verificacao import csv_verificacoes

configurar_pagina("Placas de base", ":material/anchor:")
cabecalho_pagina(
    "Placas de base",
    "Base de pilar de perfil I, H ou U pela ABNT NBR 8800:2025 (6.7): chumbadores externos, "
    "internos, base rotulada (em x ou em y) ou internos e externos; o caso pela força normal e pelo momento, a "
    "espessura da placa, os chumbadores (reto com porca, guarda-chuva, químico ou parabolt, com a "
    "ancoragem no concreto pela ACI 318-19), a cortante, a Tabela 18, o desenho e o memorial.",
    categoria="Estrutura metálica",
    icone=":material/anchor:",
    cor="blue",
    ajuda_modulo="Placas de base",
)
# impressão direta pelo navegador: sem a barra lateral, os botões e os avisos de configuração
st.html(
    """<style>
@media print {
  [data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"],
  [data-testid="stHeader"], [data-testid="stToolbar"], [data-testid="stDecoration"],
  [data-testid="stStatusWidget"], [data-testid="stElementToolbar"],
  .stButton, .stDownloadButton, .stFormSubmitButton, [data-testid="stPageLink"],
  .st-key-aviso_armazenamento {
    display: none !important;
  }
  [data-testid="stMain"], [data-testid="stAppViewContainer"] { margin-left: 0 !important; }
  [data-testid="stMainBlockContainer"] { padding-top: 0 !important; max-width: 100% !important; }
}
</style>"""
)
PADRAO = bp.EntradaBase()
CASOS = {
    "C1": "compressão centrada",
    "C2": "compressão sem chumbador tracionado",
    "C3": "compressão com chumbadores tracionados",
    "T1": "tração centrada",
    "T2": "tração sem contato com o concreto",
    "T3": "tração com a placa apoiada em parte no concreto",
}


def _sessao(chave: str, valor: object) -> None:
    if chave not in st.session_state:
        st.session_state[chave] = valor


def _n(valor: float, casas: int = 1) -> str:
    return f"{valor:.{casas}f}".replace(".", ",")


#: As dispensas do responsável técnico: a chave curta de cada linha → o nome dela (os campos
#: vêm depois do resultado, e a entrada os lê na volta seguinte).
MAPA_DISPENSAS = "pb_dispensas_mapa"


def _chave_da_dispensa(nome: str) -> str:
    return hashlib.sha1(nome.encode("utf-8")).hexdigest()[:10]


def _dispensas_marcadas() -> tuple[tuple[str, str], ...]:
    """(nome da linha, justificativa) das dispensas marcadas e com texto."""
    saida = []
    for chave, nome in (st.session_state.get(MAPA_DISPENSAS) or {}).items():
        texto = str(st.session_state.get(f"pb_disp_txt_{chave}") or "").strip()
        if st.session_state.get(f"pb_disp_on_{chave}") and texto:
            saida.append((nome, texto))
    return tuple(saida)


MODOS = {"tabela": "Da Tabela 18", "formula": "Por fórmula (fora da Tabela 18)"}

#: Lugares logo abaixo dos campos em que 0 = automático: depois do cálculo, cada um mostra o
#: valor que o programa adotou (os campos vêm antes do resultado na página).
ADOTADOS: dict[str, object] = {}


def _mostrar_adotados(e: bp.EntradaBase, r: bp.ResultadoBase) -> None:
    g, tab = r.geometria, r.linha

    def legenda(chave: str, texto: str) -> None:
        lugar = ADOTADOS.get(chave)
        if lugar is not None:
            lugar.caption(f":material/auto_mode: Adotado automaticamente: {texto}")  # type: ignore[attr-defined]

    if "h_ef" in ADOTADOS and not e.h_ef_mm:
        legenda("h_ef", f"h_ef = {_n(bp.embutimento(e, tab), 0)} mm")
    if not e.e_n_mm:
        legenda("e_n", f"e_n = {_n(g.e_n, 0)} mm")
    automaticas = []
    if not (e.lx_mm and e.ly_mm):
        automaticas.append(f"placa {_n(g.lx, 0)} × {_n(g.ly, 0)} mm")
    if e.tipo in bp.TIPOS_COM_A and not e.a_mm:
        automaticas.append(f"a = {_n(g.a, 0)} mm (ℓx/2 − a₁)")
    if automaticas:
        legenda("placa", "; ".join(automaticas))
    if not e.perna_pilar_mm and r.perna_do_pilar:
        legenda("perna", f"d_w = {_n(r.perna_do_pilar, 0)} mm")
    if not (e.bloco_x_mm and e.bloco_y_mm and e.bloco_z_mm):
        bx, by, _ = bp.bloco_para_o_cone(e, g, tab)
        h_a, _ = bp.altura_do_bloco(e, g, tab)
        legenda(
            "bloco",
            f"bloco {_n(bx, 0)} × {_n(by, 0)} mm, altura {_n(h_a, 0)} mm (o mínimo da Tabela 18, "
            "nota e, nas medidas deixadas em 0)",
        )


def _rotulo_rosca(nome: str) -> str:
    if nome == bp.CHUMBADOR_LIVRE:
        return "Outro diâmetro (digitar)"
    rosca = bp.ROSCAS[nome]
    return f"Ø {nome} ({_n(rosca.d_b)} mm, passo {_n(rosca.passo, 2)} mm)"


_sessao("pb_perfil", PADRAO.perfil)
_sessao("pb_chumbador", PADRAO.chumbador)
_sessao("pb_chumbador_f", PADRAO.chumbador)
_sessao("pb_t", PADRAO.t_placa_mm)

CASOS_TELA = "pb_casos"  # as combinações da tabela (lista de dicionários do núcleo)
CASOS_REV = "pb_casos_rev"
COLUNAS_CASOS = {
    "nome": "Combinação",
    "n_sd_kN": "N_Sd (kN)",
    "m_sd_kNm": "M_Sd (kN·m)",
    "m_sd_y_kNm": "M_Sd,y (kN·m)",
    "v_sd_kN": "V_Sd (kN)",
    "vx_kN": "Vx (kN)",
    "vy_kN": "Vy (kN)",
    "mz_kNm": "Mz (kN·m)",
}
EXEMPLO_CASOS = [
    {"nome": "ELU1 — máxima compressão", "n_sd_kN": 600.0, "m_sd_kNm": 15.0, "m_sd_y_kNm": 0.0, "v_sd_kN": 25.0},
    {"nome": "ELU2 — vento (sucção)", "n_sd_kN": -80.0, "m_sd_kNm": 25.0, "m_sd_y_kNm": 0.0, "v_sd_kN": 40.0},
    {"nome": "ELU3 — máximo momento", "n_sd_kN": 200.0, "m_sd_kNm": 40.0, "m_sd_y_kNm": 0.0, "v_sd_kN": 35.0},
]  # fmt: skip
_sessao(CASOS_TELA, [dict(linha) for linha in EXEMPLO_CASOS])
_sessao(CASOS_REV, 0)


def _para_a_tela(linhas: list[dict]) -> list[dict]:
    return [{COLUNAS_CASOS[k]: linha.get(k) for k in COLUNAS_CASOS} for linha in linhas]


def _da_tela(linhas: list[dict]) -> list[dict]:
    saida = []
    for linha in linhas:
        valores = {k: linha.get(rotulo) for k, rotulo in COLUNAS_CASOS.items()}
        nome = str(valores["nome"] or "").strip()
        numeros = [valores[k] for k in COLUNAS_CASOS if k != "nome"]
        if not nome and all(v in (None, "") or v != v for v in numeros):
            continue  # linha acrescentada e deixada em branco
        for k in COLUNAS_CASOS:
            if k != "nome":
                v = valores[k]
                valores[k] = (
                    (None if k in ("vx_kN", "vy_kN") else 0.0)
                    if v in (None, "") or v != v
                    else float(v)
                )
        valores["nome"] = nome
        saida.append(valores)
    return saida


def _ao_editar_casos(chave: str) -> None:
    st.session_state[CASOS_TELA] = _da_tela(
        com_edicoes(_para_a_tela(st.session_state[CASOS_TELA]), st.session_state.get(chave) or {})
    )
    st.session_state[CASOS_REV] = st.session_state.get(CASOS_REV, 0) + 1


def _trocar_casos(linhas: list[dict]) -> None:
    st.session_state[CASOS_TELA] = linhas
    st.session_state[CASOS_REV] = st.session_state.get(CASOS_REV, 0) + 1


#: O pé (nome das Reações nas bases) e o pilar de onde vieram as combinações da tabela.
BASE_DO_MODELO = "pb_base_do_modelo"


def _trazer_do_modelo(perfil: str, linhas: list[dict], nome: str = "") -> None:
    _trocar_casos(linhas)
    st.session_state[BASE_DO_MODELO] = nome
    st.session_state["pb_todos_pes"] = False  # um pé trazido: o teste volta a ser um a um
    if perfil in bp.perfis_do_pilar():  # o pilar do modelo, se for um I ou U do catálogo
        st.session_state["pb_perfil"] = perfil


def _voltar_ao_exemplo() -> None:
    _trocar_casos([dict(linha) for linha in EXEMPLO_CASOS])
    st.session_state[BASE_DO_MODELO] = ""


def _bases_do_modelo(estado: str = comb.ELU_NORMAL) -> list[pbp.BaseDoModelo]:
    """Os pés do projeto ativo (o nome das Reações nas bases), o pilar e as combinações ELU de
    cada um; guardados enquanto o projeto não for gravado de novo."""
    projeto = obter_projeto_ativo()
    if not projeto:
        return []
    chave = (projeto.get("id"), projeto.get(CAMPO_GRAVACAO), projeto.get("updated_at"), estado)
    guardado = st.session_state.get("pb_bases_guardadas")
    if guardado is not None and guardado[0] == chave:
        return guardado[1]
    bases = pbp.bases_do_projeto(projeto, estado)
    st.session_state["pb_bases_guardadas"] = (chave, bases)
    return bases


with st.container(border=True), secao_protegida("Placa padronizada"):
    st.subheader("Placa padronizada", help=AJUDA["sec_padronizada"])
    todos_os_pes = st.toggle(
        "Usar a mesma placa em todos os pés da estrutura (placa padronizada)",
        key="pb_todos_pes",
        persist_state="session",
        help=AJUDA["todos_pes"],
    )
    bases_testadas: list[pbp.BaseDoModelo] = []
    if todos_os_pes:
        estado_pes = st.selectbox(
            "Combinações do modelo",
            comb.COMBINACOES_ULTIMAS,
            key="pb_estado_pes",
            persist_state="session",
            help=AJUDA["estado_pes"],
        )
        bases = _bases_do_modelo(estado_pes)
        if not bases:
            st.warning(
                "O projeto ativo não tem modelo com os pilares (Robot ou SolidWorks): sem os pés, "
                "desligue a opção e informe o perfil e as combinações abaixo.",
                icon=":material/warning:",
            )
            st.stop()
        catalogo = set(bp.perfis_do_pilar())
        com_casos = [b for b in bases if b.casos and b.perfil in catalogo]
        fora = [
            f"{b.nome} ({b.motivo or 'perfil ' + (b.perfil or 'não informado') + ' fora do catálogo'})"
            for b in bases
            if b not in com_casos
        ]
        if fora:
            st.info("Ficaram de fora: " + "; ".join(fora) + ".", icon=":material/info:")
        if not com_casos:
            st.warning("Nenhum pé tem as combinações na base do pilar.", icon=":material/warning:")
            st.stop()
        perfis_dos_pes = sorted({b.perfil for b in com_casos})
        if len(perfis_dos_pes) > 1:
            if st.session_state.get("pb_perfil_pes") not in perfis_dos_pes:
                st.session_state["pb_perfil_pes"] = perfis_dos_pes[0]
            perfil_dos_pes = st.radio(
                "Perfil dos pilares (a placa padronizada é de um perfil)",
                perfis_dos_pes,
                format_func=lambda p: (
                    f"{p} ({', '.join(b.pe for b in com_casos if b.perfil == p)})"
                ),
                horizontal=True,
                key="pb_perfil_pes",
                help=AJUDA["perfil_pes"],
            )
        else:
            perfil_dos_pes = perfis_dos_pes[0]
        st.session_state["pb_perfil"] = perfil_dos_pes  # a seção 1 mostra o perfil dos pilares
        bases_testadas = [b for b in com_casos if b.perfil == perfil_dos_pes]
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Pé": b.pe,
                        "Pilar": b.pilar or "—",
                        "Perfil": b.perfil,
                        "Combinações": len(b.casos),
                        "N máx (kN)": max(c["n_sd_kN"] for c in b.casos),
                        "N mín (kN)": min(c["n_sd_kN"] for c in b.casos),
                    }
                    for b in bases_testadas
                ]
            ),
            hide_index=True,
            width="stretch",
            column_config={
                "N máx (kN)": st.column_config.NumberColumn(format="%.1f"),
                "N mín (kN)": st.column_config.NumberColumn(format="%.1f"),
            },
        )
        st.caption(
            f":material/check: {len(bases_testadas)} pé(s) com pilar {perfil_dos_pes}: o perfil "
            "e as combinações já vêm preenchidos. Escolha abaixo os chumbadores, a placa e o "
            "concreto; a busca da base mais leve acha a placa que passa em todos os pés."
        )
    else:
        st.caption(
            "Desligada: um pé de cada vez — o perfil e as combinações são informados abaixo ou "
            "trazidos de um pé do modelo."
        )

if not todos_os_pes:
    robot_ui.placa("pb_robot", _trazer_do_modelo)

with st.container(border=True), secao_protegida("1. Pilar e chumbadores"):
    st.subheader("1. Pilar e chumbadores", help=AJUDA["sec_pilar"])
    colunas = st.columns([2, 3])
    perfil = colunas[0].selectbox(
        "Perfil do pilar",
        bp.perfis_do_pilar(),
        key="pb_perfil",
        persist_state="session",
        disabled=todos_os_pes,
        help=AJUDA["perfil"],
    )
    if todos_os_pes:
        colunas[0].caption(":material/link: O perfil dos pilares do modelo (Placa padronizada).")
    tipos = bp.tipos_do_perfil(perfil)
    if st.session_state.get("pb_tipo") not in tipos:
        st.session_state["pb_tipo"] = tipos[0]
    tipo = colunas[1].radio(
        "Disposição dos chumbadores",
        list(tipos),
        format_func=bp.TIPOS.get,
        key="pb_tipo",
        persist_state="session",
        help=AJUDA["tipo"],
    )
    colunas[1].caption(
        "Pilar U: o método da 6.7 estendido (o U como meia I de mesa 2·b_f, placa centrada no "
        "centro geométrico); só a tipo 1 e a rotulada em x, com os chumbadores fora das mesas."
        if bp.forma_do_perfil(perfil) == bp.FORMA_U
        else "Método da NBR 8800:2025, Figura 21."
        if tipo in bp.TIPOS_DA_NORMA
        else "Fora da Figura 21: método geral (o da 6.7 com os chumbadores em mais de uma linha)."
    )
    quantidades = bp.QUANTIDADES[tipo]
    if st.session_state.get("pb_n") not in quantidades:
        st.session_state["pb_n"] = quantidades[0]
    modo = st.radio(
        "Medidas do chumbador",
        list(MODOS),
        format_func=MODOS.get,
        horizontal=True,
        key="pb_modo_ch",
        persist_state="session",
        help=AJUDA["modo_chumbador"],
    )
    por_formula = modo == "formula"
    colunas = st.columns(3)
    n_chumbadores = colunas[0].selectbox(
        "Número de chumbadores",
        quantidades,
        key="pb_n",
        persist_state="session",
        help=AJUDA["n_chumbadores"],
    )
    if por_formula:
        chumbador = colunas[1].selectbox(
            "Diâmetro do chumbador",
            [*bp.ROSCAS, bp.CHUMBADOR_LIVRE],
            format_func=_rotulo_rosca,
            key="pb_chumbador_f",
            persist_state="session",
            help=AJUDA["chumbador_formula"],
        )
    else:
        chumbador = colunas[1].selectbox(
            "Diâmetro do chumbador",
            list(bp.TABELA_18),
            format_func=lambda p: f"Ø {p} ({bp.TABELA_18[p].d_b:.0f} mm)",
            key="pb_chumbador",
            persist_state="session",
            help=AJUDA["chumbador"],
        )
    da_tabela = colunas[2].toggle(
        "a₁ e a₂ mínimos",
        value=True,
        key="pb_tab18",
        persist_state="session",
        help=AJUDA["tabela_18"],
    )
    d_b_livre = passo_livre = d_f = 0.0
    if por_formula:
        colunas = st.columns(3)
        if chumbador == bp.CHUMBADOR_LIVRE:
            d_b_livre = colunas[0].number_input(
                "Diâmetro d_b (mm)",
                6.0,
                150.0,
                24.0,
                1.0,
                format="%.1f",
                key="pb_db_livre",
                persist_state="session",
                help=AJUDA["d_b_livre"],
            )
            passo_livre = colunas[1].number_input(
                "Passo da rosca (mm) — 0 = métrica grossa",
                0.0,
                12.0,
                0.0,
                0.25,
                format="%.2f",
                key="pb_passo",
                persist_state="session",
                help=AJUDA["passo"],
            )
            d_b_atual = float(d_b_livre)
        else:
            d_b_atual = bp.ROSCAS[chumbador].d_b
        _sessao("pb_df", 0.0)  # sem valor padrão no widget: o botão Adotar zera este campo
        d_f = colunas[2].number_input(
            f"Furo na placa d_f (mm) — 0 = {bp.furo_padrao(d_b_atual):g}",
            0.0,
            400.0,
            step=1.0,
            format="%.0f",
            key="pb_df",
            persist_state="session",
            help=AJUDA["d_f"],
        )
    # as medidas dos rótulos abaixo (a ancoragem e a placa vêm das seções seguintes)
    ancoragem_atual = st.session_state.get("pb_ancoragem", bp.ANCORAGEM_PORCA)
    previa = bp.EntradaBase(
        por_formula=por_formula,
        chumbador=chumbador,
        d_b_mm=float(d_b_livre),
        passo_mm=float(passo_livre),
        d_f_mm=float(d_f),
        ancoragem=ancoragem_atual if ancoragem_atual in bp.ANCORAGENS else bp.ANCORAGEM_PORCA,
        t_placa_mm=float(st.session_state.get("pb_t", PADRAO.t_placa_mm)),
    )
    tabela = bp.disposicoes(previa)
    origem = "por fórmula" if por_formula else "da Tabela 18"
    a1 = a2 = a1_x = 0.0
    if not da_tabela:
        colunas = st.columns(3 if tipo == bp.TIPO_2 else 2)
        a1 = colunas[0].number_input(
            f"a₁ (mm) — mínimo {tabela.a1:.0f}",
            10.0,
            500.0,
            float(tabela.a1),
            5.0,
            format="%.0f",
            key="pb_a1",
            persist_state="session",
            help=AJUDA["a1"],
        )
        a2 = colunas[1].number_input(
            f"a₂ (mm) — mínimo {tabela.a2:.0f}",
            10.0,
            1000.0,
            float(tabela.a2),
            5.0,
            format="%.0f",
            key="pb_a2",
            persist_state="session",
            help=AJUDA["a2"],
        )
        if tipo == bp.TIPO_2:  # nota f da Tabela 18
            a1_x = colunas[2].number_input(
                f"a₁ na direção ℓx (mm) — de {bp.A1_X_MINIMO_TIPO_2:.0f} a {tabela.a1:.0f}",
                bp.A1_X_MINIMO_TIPO_2,
                500.0,
                float(tabela.a1),
                5.0,
                format="%.0f",
                key="pb_a1_x",
                persist_state="session",
                help=AJUDA["a1_x"],
            )

with st.container(border=True), secao_protegida("2. Tipo de chumbador"):
    st.subheader("2. Tipo de chumbador", help=AJUDA["sec_chumbador"])
    colunas = st.columns([3, 2])
    ancoragem = colunas[0].selectbox(
        "Tipo do chumbador",
        list(bp.ANCORAGENS),
        format_func=bp.ANCORAGENS.get,
        key="pb_ancoragem",
        persist_state="session",
        help=AJUDA["ancoragem"],
    )
    aco_chumbador = colunas[1].selectbox(
        "Aço do chumbador",
        list(bp.ACOS_CHUMBADOR),
        key="pb_aco_ch",
        persist_state="session",
        help=AJUDA["aco_chumbador"],
    )
    e_h = chapa_na_ponta = h_ef = n_rd_fabricante = 0.0
    if (
        ancoragem == bp.ANCORAGEM_PORCA
        and not por_formula
        and tipo in bp.TIPOS_DA_NORMA
        and bp.forma_do_perfil(perfil) == bp.FORMA_I
        and bp.ACOS_CHUMBADOR[aco_chumbador].equivalente_a36
    ):
        verificar_concreto = st.toggle(
            "Verificar a ancoragem no concreto (ACI 318-19)",
            key="pb_aci",
            persist_state="session",
            help=AJUDA["verificar_aci"],
        )
    else:
        verificar_concreto = True
        st.caption(
            ":material/info: Fora da Tabela 18 (por fórmula), a ancoragem no concreto é sempre "
            "verificada pela ACI 318-19, Capítulo 17."
            if por_formula
            else ":material/info: A Tabela 18 não cobre este tipo: a ancoragem no concreto é sempre "
            "verificada pela ACI 318-19, Capítulo 17."
        )
    colunas = st.columns(3)
    if ancoragem == bp.ANCORAGEM_GANCHO:
        e_h = colunas[0].number_input(
            f"Gancho e_h (mm) — 0 = 4,5·d_b = {4.5 * tabela.d_b:.0f}",
            0.0,
            1000.0,
            0.0,
            5.0,
            format="%.0f",
            key="pb_eh",
            persist_state="session",
            help=AJUDA["e_h"],
        )
    if ancoragem == bp.ANCORAGEM_PORCA and verificar_concreto:
        chapa_na_ponta = colunas[0].number_input(
            "Chapa na ponta, lado (mm) — 0 = só a porca",
            0.0,
            500.0,
            0.0,
            5.0,
            format="%.0f",
            key="pb_chapa_ponta",
            persist_state="session",
            help=AJUDA["chapa_ponta"],
        )
    if verificar_concreto:
        padrao_h_ef = 12 * tabela.d_b if ancoragem in bp.POS_INSTALADOS else tabela.h1
        h_ef = colunas[1].number_input(
            "Embutimento h_ef (mm) — 0 = pelo cone"
            if por_formula
            else f"Embutimento h_ef (mm) — 0 = {padrao_h_ef:.0f}",
            0.0,
            3000.0,
            0.0,
            5.0,
            format="%.0f",
            key="pb_hef",
            persist_state="session",
            help=AJUDA["h_ef"],
        )
        ADOTADOS["h_ef"] = colunas[1].empty()
    produto = {}
    if ancoragem in bp.POS_INSTALADOS:
        with st.expander("Qualificação da ancoragem", expanded=True):
            chave_prod = f"{ancoragem}_{aco_chumbador}_{chumbador}_{d_b_livre}_{passo_livre}_{h_ef}"
            produto["sistema_ancoragem"] = st.text_input(
                "Sistema, barra, certificado e condições de instalação",
                key="pb_cert_" + chave_prod,
                help="Identifique o produto, a barra, as condições de instalação e a faixa de temperatura da ficha.",
            )
            produto["categoria_aci"] = st.selectbox(
                "Categoria de instalação",
                [0, 1, 2, 3],
                format_func=lambda n: str(n) if n else "Não informada",
                key="pb_cat_" + chave_prod,
                help="Categoria da avaliação do produto segundo ACI 355.2 ou 355.4.",
            )
            col = st.columns(3)
            for campo, c, rotulo in zip(
                ("s_min_produto_mm", "c_min_produto_mm", "h_min_produto_mm"),
                col,
                ("Espaçamento mínimo", "Borda mínima", "Altura mínima"),
                strict=True,
            ):
                produto[campo] = c.number_input(
                    rotulo + " do produto (mm)",
                    min_value=0.0,
                    key=campo + chave_prod,
                    help="Valor mínimo da avaliação técnica para esta instalação.",
                )
            if ancoragem == bp.ANCORAGEM_QUIMICO:
                col = st.columns(3)
                produto["tau_cr_MPa"] = col[0].number_input(
                    "τ_cr (MPa)",
                    min_value=0.0,
                    key="pb_taucr_" + chave_prod,
                    help="Tensão característica de aderência no concreto fissurado para as condições da obra.",
                )
                produto["tau_uncr_MPa"] = col[1].number_input(
                    "τ_uncr (MPa)",
                    min_value=0.0,
                    key="pb_tauu_" + chave_prod,
                    help="Tensão característica no concreto não fissurado para a área de influência.",
                )
                produto["n_sustentada_kN"] = col[2].number_input(
                    "Tração sustentada máxima por barra (kN)",
                    min_value=0.0,
                    value=None,
                    key="pb_sust_" + chave_prod,
                    help="Demanda individual de cálculo das ações de longa duração. Informe zero quando ausente.",
                )
        n_rd_fabricante = colunas[2].number_input(
            "N_Rd do fabricante, por chumbador (kN)",
            0.0,
            5000.0,
            0.0,
            1.0,
            format="%.1f",
            key="pb_nrd_fab_" + chave_prod,
            persist_state="session",
            help=AJUDA["n_rd_fabricante"],
        )
    # ACI 318-19, 2.3: a ductilidade é do aço (o catálogo), não do tipo de instalação
    ductil = st.selectbox(
        "Ductilidade da barra",
        [False, True],
        index=1 if bp.ductilidade_do_catalogo(aco_chumbador) else 0,
        format_func=lambda v: "Dúctil comprovada" if v else "Frágil ou não comprovada",
        help=AJUDA["ductil"],
    )
    st.caption(
        f":material/info: {aco_chumbador}: "
        + (bp.ACOS_CHUMBADOR[aco_chumbador].fonte_da_ductilidade or "sem dados de ductilidade")
        + "."
    )
    suplementar = st.checkbox(
        "Armadura suplementar qualificada para a ruptura do concreto",
        help="Aplica a condição de armadura suplementar da tabela 17.5.3(b) da ACI.",
    )
    colunas_c = st.columns(2)
    nao_fissurado = colunas_c[0].checkbox(
        "Concreto sem fissuras em serviço (pela análise do bloco)",
        key="pb_nao_fissurado",
        help=AJUDA["nao_fissurado"],
    )
    armadura_de_borda = colunas_c[1].checkbox(
        "Barra de borda de Ø 12,5 mm ou maior entre os chumbadores e a borda",
        key="pb_armadura_borda",
        help=AJUDA["armadura_de_borda"],
    )
    esp_ponta = 0.0
    if chapa_na_ponta:
        esp_ponta = st.number_input(
            "Espessura da chapa de ponta (mm)",
            min_value=0.0,
            help="Espessura adicional que entra no comprimento da barra.",
        )
    armadura = False
    if verificar_concreto:
        armadura = st.toggle(
            "O bloco tem armadura de ancoragem que costura o cone",
            key="pb_armadura",
            persist_state="session",
            help=AJUDA["armadura"],
        )

with st.container(border=True), secao_protegida("3. Placa"):
    st.subheader("3. Placa", help=AJUDA["sec_placa"])
    colunas = st.columns(3)
    t_placa = colunas[0].number_input(
        "Espessura t_p (mm)",
        4.0,
        200.0,
        step=0.5,
        format="%.1f",
        key="pb_t",
        persist_state="session",
        help=AJUDA["t_placa"],
    )
    aco_placa = colunas[1].selectbox(
        "Aço da placa",
        bp.ACOS_DA_PLACA,
        key="pb_aco",
        persist_state="session",
        help=AJUDA["aco_placa"],
    )
    e_n = colunas[2].number_input(
        f"Argamassa e_n (mm) — 0 = {tabela.e_n:.0f} {origem}",
        0.0,
        200.0,
        0.0,
        5.0,
        format="%.0f",
        key="pb_en",
        persist_state="session",
        help=AJUDA["e_n"],
    )
    ADOTADOS["e_n"] = colunas[2].empty()
    colunas = st.columns(3)
    lx_placa = colunas[0].number_input(
        "Comprimento ℓx (mm) — 0 = o mínimo",
        0.0,
        5000.0,
        0.0,
        10.0,
        format="%.0f",
        key="pb_lx",
        persist_state="session",
        help=AJUDA["lx_placa"],
    )
    ly_placa = colunas[1].number_input(
        "Largura ℓy (mm) — 0 = o mínimo",
        0.0,
        5000.0,
        0.0,
        10.0,
        format="%.0f",
        key="pb_ly",
        persist_state="session",
        help=AJUDA["ly_placa"],
    )
    a_placa = 0.0
    if tipo in bp.TIPOS_COM_A:
        a_placa = colunas[2].number_input(
            "Distância a (mm) — 0 = automática",
            0.0,
            2500.0,
            0.0,
            5.0,
            format="%.0f",
            key="pb_a",
            persist_state="session",
            help=AJUDA["a_placa"],
        )
    ADOTADOS["placa"] = st.empty()

with st.container(border=True), secao_protegida("4. Concreto e bloco"):
    st.subheader("4. Concreto e bloco", help=AJUDA["sec_concreto"])
    colunas = st.columns(3)
    fck = colunas[0].number_input(
        "f_ck do bloco (MPa)",
        10.0,
        90.0,
        PADRAO.fck_MPa,
        1.0,
        format="%.0f",
        key="pb_fck",
        persist_state="session",
        help=AJUDA["fck"],
    )
    combinacao = colunas[1].selectbox(
        "Combinação",
        list(sd.COMBINACOES),
        format_func=sd.COMBINACOES.get,
        key="pb_comb",
        persist_state="session",
        help=AJUDA["combinacao"],
    )
    modo_bloco = st.radio(
        "Finalidade",
        ["pre_dimensionamento", "verificacao"],
        format_func={
            "pre_dimensionamento": "Pré-dimensionamento",
            "verificacao": "Verificação da obra",
        }.get,
        horizontal=True,
        key="pb_finalidade",
        help="A verificação da obra requer as três dimensões reais do concreto.",
    )
    bloco_informado = colunas[2].toggle(
        "Informar o bloco", key="pb_bloco", persist_state="session", help=AJUDA["bloco_informado"]
    )
    bloco_x = bloco_y = bloco_z = 0.0
    razao = 1.0
    ADOTADOS["bloco"] = st.empty()
    colunas = st.columns(3)
    dx = dy = 0.0
    if bloco_informado:
        bloco_x = colunas[0].number_input(
            "Bloco na direção de ℓx (mm)",
            0.0,
            10000.0,
            0.0,
            50.0,
            format="%.0f",
            key="pb_bx",
            persist_state="session",
            help=AJUDA["bloco_x"],
        )
        bloco_y = colunas[1].number_input(
            "Bloco na direção de ℓy (mm)",
            0.0,
            10000.0,
            0.0,
            50.0,
            format="%.0f",
            key="pb_by",
            persist_state="session",
            help=AJUDA["bloco_y"],
        )
        bloco_z = colunas[2].number_input(
            "Altura do bloco h_a (mm) — 0 = a mínima",
            0.0,
            10000.0,
            0.0,
            50.0,
            format="%.0f",
            key="pb_bz",
            persist_state="session",
            help=AJUDA["bloco_z"],
        )
        col = st.columns(2)
        dx = col[0].number_input(
            "Centro da placa no bloco em x (mm)",
            value=0.0,
            key="pb_dx",
            help="Distância com sinal a partir do centro do bloco.",
        )
        dy = col[1].number_input(
            "Centro da placa no bloco em y (mm)",
            value=0.0,
            key="pb_dy",
            help="Distância com sinal a partir do centro do bloco.",
        )
    else:
        razao = colunas[0].number_input(
            "A₂/A₁",
            1.0,
            4.0,
            1.0,
            0.1,
            format="%.2f",
            key="pb_razao",
            persist_state="session",
            help=AJUDA["razao"],
        )

    graute = st.number_input(
        "Resistência de cálculo do graute (MPa)",
        min_value=0.0,
        key="pb_graute_rd",
        help="Informe a resistência de cálculo à compressão da argamassa da obra.",
    )

with st.container(border=True), secao_protegida("5. Esforços de cálculo"):
    st.subheader("5. Esforços de cálculo (ELU)", help=AJUDA["sec_esforcos"])
    if todos_os_pes:
        varias = True
        st.caption(
            f":material/link: As combinações dos {len(bases_testadas)} pés com pilar {perfil} "
            "vêm do modelo (Placa padronizada, no topo da página), cada uma com o nome do pé na "
            "frente."
        )
    else:
        varias = (
            st.radio(
                "Esforços",
                ["uma", "varias"],
                format_func={
                    "uma": "Uma combinação",
                    "varias": "Várias combinações (envoltória)",
                }.get,
                horizontal=True,
                key="pb_varias",
                persist_state="session",
                help=AJUDA["varias"],
            )
            == "varias"
        )
    casos: tuple = ()
    if todos_os_pes:
        casos = tuple(
            bp.caso_de_dicionario(linha) for b in bases_testadas for linha in b.casos_com_o_pe()
        )
    elif varias:
        nome_da_base = st.session_state.get(BASE_DO_MODELO) or ""
        if nome_da_base:
            st.caption(f":material/link: Combinações de **{nome_da_base}**.")
        chave_casos = f"pb_tabela_casos_{st.session_state.get(CASOS_REV, 0)}"
        st.data_editor(
            pd.DataFrame(
                _para_a_tela(st.session_state[CASOS_TELA]), columns=list(COLUNAS_CASOS.values())
            ),
            key=chave_casos,
            on_change=_ao_editar_casos,
            args=(chave_casos,),
            num_rows="dynamic",
            hide_index=True,
            width="stretch",
            column_config={
                "Combinação": st.column_config.TextColumn(width="medium", required=True),
                "N_Sd (kN)": st.column_config.NumberColumn(
                    format="%.1f", help="Positiva na compressão, negativa na tração."
                ),
                "M_Sd (kN·m)": st.column_config.NumberColumn(format="%.1f"),
                "M_Sd,y (kN·m)": st.column_config.NumberColumn(format="%.1f"),
                **{
                    COLUNAS_CASOS[chave]: st.column_config.NumberColumn(format="%.2f")
                    for chave in ("vx_kN", "vy_kN", "mz_kNm")
                },
                "V_Sd (kN)": st.column_config.NumberColumn(format="%.1f", min_value=0.0),
            },
        )
        st.caption(
            "Vx e Vy têm sinal. Ao informar uma componente, a outra vazia vale zero e a resultante é calculada. Sem componentes usa-se V_Sd na orientação desfavorável."
        )
        casos = tuple(bp.caso_de_dicionario(linha) for linha in st.session_state[CASOS_TELA])
        if not casos:
            st.warning(
                "A tabela está vazia: acrescente ao menos uma combinação.",
                icon=":material/warning:",
            )
            st.stop()
        bases = [b for b in _bases_do_modelo() if b.casos]
        botoes = st.columns([3, 2])
        if bases:
            nomes_bases = {b.pe: b for b in bases}
            escolhido = botoes[0].selectbox(
                "Pé da estrutura (o nome de Reações nas bases)",
                list(nomes_bases),
                format_func=lambda pe: (
                    f"{nomes_bases[pe].nome} — {nomes_bases[pe].perfil or 'sem perfil'}"
                ),
                key="pb_pilar_modelo",
                help=AJUDA["pilar_modelo"],
            )
            botoes[1].button(
                "Trazer as combinações deste pé",
                icon=":material/download:",
                key="pb_trazer_casos",
                help=AJUDA["btn_trazer"],
                on_click=_trazer_do_modelo,
                args=(
                    nomes_bases[escolhido].perfil,
                    [dict(c) for c in nomes_bases[escolhido].casos],
                    nomes_bases[escolhido].nome,
                ),
            )  # fmt: skip
        botoes[-1].button(
            "Voltar ao exemplo",
            icon=":material/restart_alt:",
            key="pb_exemplo_casos",
            help=AJUDA["btn_exemplo_casos"],
            on_click=_voltar_ao_exemplo,
        )
    n_sd, m_sd, v_sd, m_sd_y = PADRAO.n_sd_kN, PADRAO.m_sd_kNm, PADRAO.v_sd_kN, 0.0
    vx = vy = None
    mz = 0.0
    if not varias:
        colunas = st.columns(3)
        n_sd = colunas[0].number_input(
            "N_Sd (kN) — + compressão",
            -20000.0,
            50000.0,
            PADRAO.n_sd_kN,
            10.0,
            format="%.1f",
            key="pb_n_sd",
            persist_state="session",
            help=AJUDA["n_sd"],
        )
        m_sd = colunas[1].number_input(
            "M_Sd (kN·m)",
            -20000.0,
            20000.0,
            PADRAO.m_sd_kNm,
            5.0,
            format="%.1f",
            key="pb_m_sd",
            persist_state="session",
            help=AJUDA["m_sd"],
        )
        v_sd = colunas[2].number_input(
            "V_Sd (kN)",
            0.0,
            20000.0,
            PADRAO.v_sd_kN,
            5.0,
            format="%.1f",
            key="pb_v_sd",
            persist_state="session",
            help=AJUDA["v_sd"],
        )
        m_sd_y = st.number_input(
            "M_Sd,y no eixo de menor inércia (kN·m)",
            -20000.0,
            20000.0,
            0.0,
            1.0,
            format="%.1f",
            key="pb_m_sd_y",
            persist_state="session",
            help=AJUDA["m_sd_y"],
        )
        with st.expander("Componentes de cortante e torção"):
            col = st.columns(3)
            vx = col[0].number_input(
                "Vx (kN)",
                value=None,
                key="pb_vx",
                help="Componente ao longo de ℓx. Prevalece sobre V_Sd.",
            )
            vy = col[1].number_input(
                "Vy (kN)",
                value=None,
                key="pb_vy",
                help="Componente ao longo de ℓy. Prevalece sobre V_Sd.",
            )
            mz = col[2].number_input(
                "Mz (kN·m)",
                value=0.0,
                key="pb_mz",
                help="Torção com sinal em torno da normal à placa.",
            )
    distribuicao = st.radio(
        "Distribuição da pressão sob a placa",
        list(bp.DISTRIBUICOES),
        format_func=bp.DISTRIBUICOES.get,
        horizontal=True,
        key="pb_distribuicao",
        persist_state="session",
        help=AJUDA["distribuicao"],
    )

with st.container(border=True), secao_protegida("6. Cortante"):
    st.subheader("6. Cortante", help=AJUDA["sec_cortante"])
    cortante = st.radio(
        "A cortante passa por",
        list(bp.CORTANTES),
        format_func=bp.CORTANTES.get,
        horizontal=True,
        key="pb_cortante",
        persist_state="session",
        help=AJUDA["cortante"],
    )
    mu = PADRAO.mu
    b_v, b_h, t_pv = PADRAO.b_v_mm, PADRAO.b_h_mm, PADRAO.t_pv_mm
    t_arruela = 0.0
    penetracao_lug = False
    colunas = st.columns(3)
    if cortante in (bp.CORTANTE_ATRITO, bp.CORTANTE_AUTO):
        mu = colunas[0].number_input(
            "μ (atrito)",
            0.1,
            1.0,
            bp.MU_PADRAO,
            0.05,
            format="%.2f",
            key="pb_mu",
            persist_state="session",
            help=AJUDA["mu"],
        )
    elif cortante == bp.CORTANTE_PLACA:
        b_v = colunas[0].number_input(
            "b_v — altura (mm)",
            20.0,
            1000.0,
            PADRAO.b_v_mm,
            10.0,
            format="%.0f",
            key="pb_bv",
            persist_state="session",
            help=AJUDA["b_v"],
        )
        b_h = colunas[1].number_input(
            "b_h — largura (mm)",
            20.0,
            2000.0,
            PADRAO.b_h_mm,
            10.0,
            format="%.0f",
            key="pb_bh",
            persist_state="session",
            help=AJUDA["b_h"],
        )
        t_pv = colunas[2].number_input(
            "t_pv — espessura (mm)",
            4.0,
            100.0,
            PADRAO.t_pv_mm,
            0.5,
            format="%.1f",
            key="pb_tpv",
            persist_state="session",
            help=AJUDA["t_pv"],
        )
        penetracao_lug = st.toggle(
            "Placa de cisalhamento soldada com penetração total",
            key="pb_lug_cjp",
            persist_state="session",
            help=AJUDA["lug_cjp"],
        )
    elif cortante == bp.CORTANTE_DIRETOS:
        st.warning(
            "Sem arruela soldada, a placa desliza no furo folgado até (d_f − d_b)/2 antes de "
            "encostar nos chumbadores, e eles engatam um a um: o programa conta só 2. A NBR 8800 "
            "(6.7.2.3) e o AISC Design Guide 1 pedem arruelas soldadas ou placa de cisalhamento.",
            icon=":material/warning:",
        )
    else:
        t_arruela = colunas[0].number_input(
            f"Espessura da arruela (mm) — 0 = {_n(tabela.t_arruela)} {origem}",
            0.0,
            50.0,
            0.0,
            0.5,
            format="%.1f",
            key="pb_ta",
            persist_state="session",
            help=AJUDA["t_arruela"],
        )

with st.container(border=True), secao_protegida("7. Soldas"):
    st.subheader("7. Soldas", help=AJUDA["sec_soldas"])
    colunas = st.columns(3)
    perna_pilar = colunas[0].number_input(
        "Perna do filete do pilar (mm) — 0 = automática",
        0.0,
        30.0,
        0.0,
        1.0,
        format="%.0f",
        key="pb_perna_pilar",
        persist_state="session",
        help=AJUDA["perna_pilar"],
    )
    ADOTADOS["perna"] = colunas[0].empty()
    eletrodo = colunas[1].selectbox(
        "Eletrodo",
        list(sd.ELETRODOS),
        index=list(sd.ELETRODOS).index("E70"),
        key="pb_eletrodo",
        persist_state="session",
        help=AJUDA["eletrodo"],
    )
    aco_pilar = colunas[2].selectbox(
        "Aço do pilar",
        list(bp.ACOS_DA_PLACA),
        index=list(bp.ACOS_DA_PLACA).index(bp.ACO_DO_PILAR_PADRAO),
        key="pb_aco_pilar",
        persist_state="session",
        help=AJUDA["aco_pilar"],
    )
    colunas = st.columns(3)
    mesas_por_dentro = colunas[0].toggle(
        "Soldar as mesas também por dentro",
        value=True,
        key="pb_solda_dentro",
        persist_state="session",
        help=AJUDA["solda_dentro"],
    )
    solda_alma = colunas[1].toggle(
        "Soldar a alma (dos dois lados)",
        value=True,
        key="pb_solda_alma",
        persist_state="session",
        help=AJUDA["solda_alma"],
    )
    contato = colunas[2].toggle(
        "Compressão por contato (pilar faceado)",
        key="pb_contato",
        persist_state="session",
        help=AJUDA["contato"],
    )
    perna_lug = perna_arruela = 0.0
    if cortante == bp.CORTANTE_PLACA and not penetracao_lug:
        perna_lug = st.number_input(
            "Perna dos filetes da placa de cisalhamento (mm) — 0 = automática",
            0.0,
            30.0,
            0.0,
            1.0,
            format="%.0f",
            key="pb_perna_lug",
            persist_state="session",
            help=AJUDA["perna_lug"],
        )
    elif cortante == bp.CORTANTE_ARRUELAS:
        perna_arruela = st.number_input(
            "Perna do filete das arruelas (mm) — 0 = automática",
            0.0,
            30.0,
            0.0,
            1.0,
            format="%.0f",
            key="pb_perna_arruela",
            persist_state="session",
            help=AJUDA["perna_arruela"],
        )

limite_folga = None
if cortante in (bp.CORTANTE_DIRETOS, bp.CORTANTE_AUTO):
    limite_folga = st.number_input(
        "Deslizamento admissível em serviço (mm)",
        min_value=0.0,
        value=None,
        help="Limite do projeto para comparação com a folga de montagem.",
    )
entrada = bp.EntradaBase(
    **produto,
    modo_bloco=modo_bloco,
    desloc_x_mm=dx,
    desloc_y_mm=dy,
    vx_kN=vx,
    vy_kN=vy,
    mz_kNm=mz,
    graute_rd_MPa=graute,
    folga_servico_mm=limite_folga,
    aco_ductil=ductil,
    armadura_suplementar=suplementar,
    concreto_nao_fissurado=bool(nao_fissurado),
    armadura_de_borda=bool(armadura_de_borda),
    dispensas=_dispensas_marcadas(),
    chapa_ponta_esp_mm=esp_ponta,
    perfil=perfil,
    tipo=tipo,
    n_chumbadores=int(n_chumbadores),
    chumbador=chumbador,
    a1_mm=float(a1),
    a2_mm=float(a2),
    a1_x_mm=float(a1_x),
    t_placa_mm=float(t_placa),
    aco_placa=aco_placa,
    fck_MPa=float(fck),
    razao_a2_a1=float(razao),
    bloco_x_mm=float(bloco_x),
    bloco_y_mm=float(bloco_y),
    n_sd_kN=float(n_sd),
    m_sd_kNm=float(m_sd),
    v_sd_kN=float(v_sd),
    combinacao=combinacao,
    cortante=cortante,
    mu=float(mu),
    b_v_mm=float(b_v),
    b_h_mm=float(b_h),
    t_pv_mm=float(t_pv),
    e_n_mm=float(e_n),
    t_arruela_mm=float(t_arruela),
    aco_chumbador=aco_chumbador,
    ancoragem=ancoragem,
    e_h_mm=float(e_h),
    m_sd_y_kNm=float(m_sd_y),
    verificar_concreto=bool(verificar_concreto),
    armadura_de_ancoragem=bool(armadura),
    chapa_na_ponta_mm=float(chapa_na_ponta),
    h_ef_mm=float(h_ef),
    n_rd_fabricante_kN=float(n_rd_fabricante),
    por_formula=por_formula,
    d_b_mm=float(d_b_livre),
    passo_mm=float(passo_livre),
    d_f_mm=float(d_f),
    casos=casos,
    aco_pilar=aco_pilar,
    eletrodo=eletrodo,
    perna_pilar_mm=float(perna_pilar),
    solda_mesas_por_dentro=bool(mesas_por_dentro),
    solda_alma=bool(solda_alma),
    compressao_por_contato=bool(contato),
    perna_cisalhamento_mm=float(perna_lug),
    cisalhamento_penetracao_total=bool(penetracao_lug),
    perna_arruela_mm=float(perna_arruela),
    bloco_z_mm=float(bloco_z),
    lx_mm=float(lx_placa),
    ly_mm=float(ly_placa),
    a_mm=float(a_placa),
    distribuicao=distribuicao,
)
try:
    resultado = bp.calcular(entrada)
except bp.BaseInvalida as erro:
    st.error(str(erro), icon=":material/error:")
    st.stop()

_mostrar_adotados(entrada, resultado)

st.header("Resultados")
colunas = st.columns(4)
colunas[0].metric("Status", resultado.situacao, help=AJUDA["res_status"])
colunas[1].metric("Caso", resultado.caso, help=AJUDA["res_caso"])
colunas[1].caption(
    CASOS[resultado.caso].capitalize()
    + ("; flexão oblíqua" if resultado.entrada.m_sd_y_kNm else "")
    + (f" — em «{resultado.combinacao_governante}»" if resultado.envoltoria else "")
)
aproveitamento = resultado.aproveitamento_maximo
colunas[2].metric(
    "Aproveitamento",
    f"{100 * aproveitamento:.0f} %" if math.isfinite(aproveitamento) else "sem resistência",
    help=AJUDA["res_aproveitamento"],
)
colunas[3].metric(
    "t_p,min (mm)",
    _n(resultado.t_p_min, 2) if resultado.equilibrio_valido else "Indeterminada",
    help=AJUDA["res_tp"],
)
colunas[3].caption(f"Adotada: {_n(entrada.t_placa_mm)} mm")
governante = resultado.governante
if governante is not None:
    st.markdown(f"**Governa:** {texto_markdown(governante.nome)}", help=AJUDA["res_governa"])
if resultado.avisos:
    st.warning("\n\n".join(resultado.avisos), icon=":material/warning:")
pendencias = [
    v.nome for v in resultado.verificacoes if v.status == "ALERTA" and not bp.dispensada(v)
]
if pendencias:
    st.info("Pendências de verificação: " + ", ".join(pendencias) + ".")
dispensadas = [v.nome for v in resultado.verificacoes if bp.dispensada(v)]
if dispensadas:
    st.info(
        "Dispensadas pelo responsável técnico (a justificativa vai no memorial): "
        + "; ".join(texto_markdown(nome) for nome in dispensadas)
        + ".",
        icon=":material/assignment_turned_in:",
    )
reprovadas = [v.nome for v in resultado.verificacoes if v.status == "NÃO OK"]
if reprovadas:
    st.error(
        "Não passou: " + "; ".join(texto_markdown(nome) for nome in reprovadas) + ".",
        icon=":material/error:",
    )

if todos_os_pes and resultado.envoltoria:
    with st.container(border=True), secao_protegida("Pé a pé"):
        st.subheader("Pé a pé", help=AJUDA["res_pe_a_pe"])
        nomes_dos_pes = {b.pe: b for b in bases_testadas}
        resumo = pbp.resumo_por_pe(resultado)
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Pé": r.pe,
                        "Pilar": nomes_dos_pes[r.pe].pilar if r.pe in nomes_dos_pes else "—",
                        "Situação": r.situacao,
                        "Aproveitamento": r.aproveitamento,
                        "Combinação que manda": r.combinacao,
                        "Governa": r.governa,
                        "t_p,min (mm)": r.t_p_min_mm,
                    }
                    for r in resumo
                ]
            ),
            hide_index=True,
            width="stretch",
            column_config={
                "Aproveitamento": st.column_config.NumberColumn(format="percent"),
                "t_p,min (mm)": st.column_config.NumberColumn(format="%.1f"),
            },
        )
        reprovados = [r.pe for r in resumo if r.status == "NÃO OK"]
        if reprovados:
            st.error(
                "A mesma placa não passa em: " + ", ".join(reprovados) + ". A busca da base mais "
                "leve, abaixo, procura a placa que passa em todos os pés.",
                icon=":material/error:",
            )
        else:
            st.success(
                f"A mesma placa vale para os {len(resumo)} pés com pilar {perfil}.",
                icon=":material/check_circle:",
            )
if resultado.envoltoria:
    with st.container(border=True), secao_protegida("Combinações"):
        st.subheader("Combinações", help=AJUDA["res_combinacoes"])
        st.dataframe(
            pd.DataFrame(bp.linhas_das_combinacoes(resultado)),
            hide_index=True,
            width="stretch",
            column_config={
                "Aproveitamento": st.column_config.NumberColumn(format="percent"),
            },
        )
        st.caption(
            ":material/info: Em cada verificação abaixo vale a combinação mais desfavorável: o nome "
            "dela vem entre colchetes no começo da fórmula."
        )
# a combinação desenhada vale também para a conferência e a placa flexível, logo abaixo (definida
# antes da seção, para elas não dependerem de o desenho ter saído)
resultado_desenho = resultado
with secao_protegida("Desenho da base"):
    st.subheader("A base", help=AJUDA["res_figura"])
    if resultado.envoltoria:
        nomes_casos = [item.caso.nome for item in resultado.casos]
        if st.session_state.get("pb_caso_desenho") not in nomes_casos:
            st.session_state["pb_caso_desenho"] = resultado.combinacao_governante
        # por que cada combinação importa: a que governa cada verificação, máxima tração, …
        motivos = {
            item.caso.nome: criterios for item, criterios in bp.combinacoes_criticas(resultado)
        }

        def _rotulo_da_combinacao(nome: str) -> str:
            criterios = motivos.get(nome) or []
            if not criterios:
                return nome
            resto = f" e mais {len(criterios) - 2}" if len(criterios) > 2 else ""
            return f"{nome} — {'; '.join(criterios[:2])}{resto}"

        nome_desenho = st.selectbox(
            "Combinação desenhada",
            nomes_casos,
            key="pb_caso_desenho",
            format_func=_rotulo_da_combinacao,
            help=AJUDA["caso_desenho"],
        )
        resultado_desenho = next(
            i.resultado for i in resultado.casos if i.caso.nome == nome_desenho
        )
    desenho = figura_da_base(resultado_desenho)
    mostrar_figura(desenho)
with st.container(border=True), secao_protegida("Conferir as contas"):
    st.subheader("Conferir as contas", help=AJUDA["sec_conferir"])
    if not resultado_desenho.equilibrio_valido:
        st.warning(
            "Sem equilíbrio nesta combinação: a pressão e as forças nos chumbadores não existem.",
            icon=":material/warning:",
        )
    else:
        st.markdown("**Equilíbrio da base**", help=AJUDA["res_equilibrio"])
        st.table(
            pd.DataFrame(
                bp.quadro_do_equilibrio(resultado_desenho), columns=["Grandeza", "Valor"]
            ).set_index("Grandeza")
        )
        st.markdown("**Esforços em cada chumbador**", help=AJUDA["res_chumbadores"])
        linhas_ch = bp.linhas_dos_chumbadores(resultado_desenho)
        if any(c["Tração (kN)"] or c["Cortante (kN)"] for c in linhas_ch):
            st.dataframe(
                pd.DataFrame(linhas_ch),
                hide_index=True,
                width="stretch",
                column_config={
                    "Tração / φN_sa": st.column_config.NumberColumn(format="percent"),
                    "Cortante / φV_sa": st.column_config.NumberColumn(format="percent"),
                },
            )
        else:
            st.caption(
                "Nesta combinação os chumbadores não levam tração nem cortante (a compressão vai "
                "ao concreto e a cortante, ao atrito ou à placa de cisalhamento)."
            )
    if st.toggle(
        "Mostrar as figuras de conferência das contas",
        key="pb_figuras_conferencia",
        persist_state="session",
        help=AJUDA["mostrar_figuras"],
    ):
        figuras_conferencia = figuras_das_contas(resultado)
        if not figuras_conferencia:
            st.caption("Nenhuma figura de conferência para esta base.")
        for lista in figuras_conferencia.values():
            for figura in lista:
                mostrar_figura(figura)
with st.container(border=True), secao_protegida("Placa flexível (comparação)"):
    st.subheader("Placa flexível (comparação)", help=AJUDA["sec_flexivel"])
    if st.toggle(
        "Calcular a placa flexível por elementos finitos",
        key="pb_placa_flexivel",
        persist_state="session",
        help=AJUDA["calcular_flexivel"],
    ):
        if not resultado_desenho.equilibrio_valido:
            st.caption("Sem equilíbrio nesta combinação: não há o que comparar.")
        else:
            flex = pflex.placa_flexivel(resultado_desenho)
            colunas_f = st.columns(3)
            colunas_f[0].metric(
                "Pressão máxima (MPa)",
                _n(flex.pressao_maxima, 2),
                help=AJUDA["res_flexivel_pressao"],
            )
            fy_d_placa = bp.ACOS[entrada.aco_placa][0] / sd.coeficientes(entrada.combinacao).a1
            colunas_f[1].metric(
                "Tensão máxima na placa (MPa)",
                _n(flex.tensao_maxima_na_placa, 0),
                help=AJUDA["res_flexivel_tensao"],
            )
            colunas_f[1].caption(f"f_y/γ_a1 = {_n(fy_d_placa, 0)} MPa (elástica, sem plastificar)")
            colunas_f[2].metric(
                "Maior tração num chumbador (kN)",
                _n(max(flex.forcas_nos_chumbadores) / 1e3, 1),
                help=AJUDA["res_flexivel_chumbador"],
            )
            colunas_f[2].caption(
                f"placa rígida da norma: {_n(max(resultado_desenho.forcas_nos_chumbadores) / 1e3, 1)} kN"
            )
            st.dataframe(
                pd.DataFrame(pflex.comparacao_com_a_rigida(resultado_desenho, flex)),
                hide_index=True,
                width="stretch",
            )
            mostrar_figura(figura_da_placa_flexivel(resultado_desenho, flex))
            st.caption(
                f":material/info: Molas: concreto {_n(flex.rigidez_do_concreto, 1)} N/mm³ "
                f"(E_cs/(1,275·√(ℓx·ℓy))), chumbador {_n(flex.rigidez_do_chumbador / 1e3, 0)} kN/mm "
                f"(E·A_se/L_b, L_b = {_n(flex.comprimento_de_alongamento, 0)} mm), EN 1993-1-8; "
                f"{flex.elementos} elementos, {flex.iteracoes} iterações do contato"
                + ("" if flex.convergiu else " — o contato não estabilizou, veja com cuidado")
                + "."
            )
st.subheader("Detalhamento adotado", help=AJUDA["res_adotado"])
st.table(pd.DataFrame(resultado.detalhamento, columns=["Item", "Valor"]).set_index("Item"))
st.caption(f":material/info: {bp.NOTA_POR_FORMULA if por_formula else bp.NOTA_TABELA_18}")

medidas = resultado.por_formula
if medidas is not None:
    with st.container(border=True), secao_protegida("Chumbador por fórmula"):
        st.subheader("Chumbador por fórmula", help=AJUDA["res_por_formula"])
        st.table(
            pd.DataFrame(
                list(medidas.contas), columns=["Medida", "Valor", "Conta e fonte"]
            ).set_index("Medida")
        )
        if resultado.diametros:
            st.markdown("**Diâmetro que cada critério pede**", help=AJUDA["res_diametros"])
            linhas_d = [
                (nome, f"{_n(d)} mm" if d is not None else "nenhum até 160 mm", fonte)
                for nome, d, fonte in resultado.diametros
            ]
            st.table(
                pd.DataFrame(linhas_d, columns=["Critério", "d_b necessário", "Fonte"]).set_index(
                    "Critério"
                )
            )
        menor = bp.menor_diametro_que_atende(entrada)
        familia = bp.NOMES_DAS_FAMILIAS[medidas.rosca.familia]
        if menor is None:
            st.warning(
                f"Nenhum diâmetro comercial da série {familia} passa nos chumbadores: o que "
                "foi avaliado em cada candidato está nas verificações de ancoragem e cortante.",
                icon=":material/warning:",
            )
        else:
            nome_menor = bp.nome_do_chumbador(menor.entrada)
            st.markdown(
                f"**Menor diâmetro comercial que atende** (série {familia}): **Ø {nome_menor}**"
                f" — d_b = {_n(menor.linha.d_b)} mm, placa {menor.geometria.lx:.0f} × "
                f"{menor.geometria.ly:.0f} mm.",
                help=AJUDA["res_menor_diametro"],
            )
            if nome_menor != bp.nome_do_chumbador(entrada):
                st.button(
                    f"Adotar Ø {nome_menor}",
                    icon=":material/swap_horiz:",
                    key="pb_adotar_d",
                    help=AJUDA["btn_adotar_diametro"],
                    on_click=st.session_state.update,
                    kwargs={"pb_chumbador_f": menor.entrada.chumbador, "pb_df": 0.0},
                )
        d_atual = medidas.rosca.d_b
        perto = min(bp.TABELA_18.values(), key=lambda linha: abs(linha.d_b - d_atual))
        st.markdown(
            f"**Conferência com a Tabela 18** (a linha mais perto, Ø {perto.polegada})",
            help=AJUDA["res_comparacao"],
        )
        calculada = resultado.linha
        comparacao = [
            ("d_b (mm)", calculada.d_b, perto.d_b),
            ("a₁ (mm)", calculada.a1, perto.a1),
            ("a₂ (mm)", calculada.a2, perto.a2),
            ("a₃ (mm)", calculada.a3, perto.a3),
            ("Furo d_f (mm)", calculada.d_f, perto.d_f),
            ("Arruela, lado (mm)", calculada.lado_da_arruela, perto.lado_da_arruela),
            ("Arruela, espessura (mm)", calculada.t_arruela, perto.t_arruela),
            ("Argamassa e_n (mm)", calculada.e_n, perto.e_n),
            ("Embutimento h_ef ou h₁ (mm)", bp.embutimento(entrada, calculada), perto.h1),
            ("f_ck mínimo (MPa)", calculada.fck_min, perto.fck_min),
        ]
        st.table(
            pd.DataFrame(
                [(nome, _n(a), _n(b)) for nome, a, b in comparacao],
                columns=["Medida", "Por fórmula", f"Tabela 18, Ø {perto.polegada}"],
            ).set_index("Medida")
        )

st.subheader("Verificações", help=AJUDA["res_verificacoes"])
mostrar_verificacoes_por_status(list(resultado.grupos))
# as regras de detalhamento e as condições de método que reprovam (ou já dispensadas): o
# responsável técnico pode dispensá-las com justificativa — resistência e equilíbrio, nunca
candidatas = [v for v in resultado.verificacoes if bp.dispensavel(v) or bp.dispensada(v)]
if candidatas:
    with st.container(border=True), secao_protegida("Dispensas do responsável técnico"):
        st.subheader("Dispensas do responsável técnico", help=AJUDA["sec_dispensas"])
        mapa = st.session_state.setdefault(MAPA_DISPENSAS, {})
        for v in candidatas:
            chave_d = _chave_da_dispensa(v.nome)
            mapa[chave_d] = v.nome
            marcada = st.toggle(
                f"Dispensar: {v.nome}",
                key=f"pb_disp_on_{chave_d}",
                help=AJUDA["dispensa_marcar"],
            )
            if marcada:
                st.text_area(
                    "Justificativa do responsável técnico (vai no memorial)",
                    key=f"pb_disp_txt_{chave_d}",
                    placeholder="Por que esta regra pode ser dispensada nesta obra",
                    help=AJUDA["dispensa_texto"],
                )
                if not str(st.session_state.get(f"pb_disp_txt_{chave_d}") or "").strip():
                    st.caption(":material/info: A dispensa só vale com a justificativa escrita.")
st.download_button(
    "Verificações (CSV)",
    data=csv_verificacoes(list(resultado.verificacoes)),
    file_name="placa_de_base_verificacoes.csv",
    mime="text/csv",
    icon=":material/download:",
    key="pb_csv",
    help=AJUDA["btn_csv"],
)

with st.container(border=True), secao_protegida("Base mais leve que atende"):
    st.subheader("Base mais leve que atende", help=AJUDA["res_mais_leve"])
    buscar = not varias or st.button(
        "Calcular a busca na envoltória",
        key="pb_buscar",
        help="Recalcula todos os candidatos nas combinações informadas.",
    )
    if buscar:
        leve_busca, historico_busca = bp.buscar_base_mais_leve(entrada)
        st.session_state["pb_ultima_busca"] = (entrada, leve_busca, historico_busca)
    ultima = st.session_state.get("pb_ultima_busca")
    buscada = ultima is not None and ultima[0] == entrada
    leve = ultima[1] if buscada else None
    if not buscada:
        st.caption("A busca considera todas as combinações e verificações da ligação.")
    elif leve is None:
        st.info(
            "Nenhum candidato foi aprovado. Confira abaixo as reprovações, entradas inválidas "
            "e hipóteses inconclusivas de cada tentativa."
        )
    else:
        g = leve.geometria
        nome_leve = bp.nome_do_chumbador(leve.entrada)
        st.write(
            f"**Ø {nome_leve}** com placa **{g.lx:.0f} × {g.ly:.0f} × "
            f"{_n(leve.entrada.t_placa_mm)} mm** — {_n(leve.massa_da_placa_kg)} kg "
            f"(a atual: {_n(resultado.massa_da_placa_kg)} kg), aproveitamento "
            f"{100 * leve.aproveitamento_maximo:.0f} %."
        )
        if (leve.entrada.chumbador, leve.entrada.t_placa_mm) != (chumbador, entrada.t_placa_mm):
            chave_d = "pb_chumbador_f" if por_formula else "pb_chumbador"
            novo: dict[str, object] = {
                chave_d: leve.entrada.chumbador,
                "pb_t": leve.entrada.t_placa_mm,
            }
            if por_formula and leve.entrada.chumbador != chumbador:
                novo["pb_df"] = 0.0  # o furo informado era do outro diâmetro
            st.button(
                f"Adotar Ø {nome_leve} e t_p = {_n(leve.entrada.t_placa_mm)} mm",
                icon=":material/swap_horiz:",
                key="pb_adotar",
                help=AJUDA["btn_adotar"],
                on_click=st.session_state.update,
                kwargs=novo,
            )

    if buscada and len(ultima) > 2:
        historico = ultima[2]
        st.caption(
            "Candidatos efetivamente calculados. Para cada diâmetro, a busca termina na primeira "
            "espessura aprovada; as espessuras posteriores não foram avaliadas."
        )
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Chumbador": item.chumbador,
                        "Espessura (mm)": item.espessura_mm,
                        "Resultado": item.status,
                        "Aproveitamento (%)": None
                        if item.aproveitamento is None
                        else 100 * item.aproveitamento,
                        "Pendências": "; ".join(item.motivos),
                    }
                    for item in historico
                ]
            ),
            hide_index=True,
        )

with st.container(border=True), secao_protegida("Memorial desta base"):
    st.subheader("Memorial desta base", help=AJUDA["sec_memorial"])
    projeto_ativo = obter_projeto_ativo()
    completas = False
    if resultado.envoltoria:
        completas = st.checkbox(
            "Incluir tabela completa de todas as combinações no memorial",
            key="pb_anexo_combinacoes",
            persist_state="session",
            help="Sem marcar, o memorial traz só a envoltória: as combinações críticas (máxima "
            "compressão e tração, maiores momentos e cortante, maior aproveitamento e a que "
            "governa cada verificação). Marcado, a lista inteira vai no Anexo A.",
        )
    if todos_os_pes:
        nomes_testados = [b.nome for b in bases_testadas]
        contexto_base = {"pés_com_esta_placa": "; ".join(nomes_testados)}
        sufixo_titulo = f" — {len(nomes_testados)} pés ({', '.join(b.pe for b in bases_testadas)})"
    else:
        nome_da_base = (st.session_state.get(BASE_DO_MODELO) or "") if varias else ""
        contexto_base = {"pé": nome_da_base} if nome_da_base else {}
        sufixo_titulo = f" — {nome_da_base}" if nome_da_base else ""
    registro_base = bp.registro_base(
        resultado, combinacoes_completas=completas, contexto=contexto_base
    )
    if not todos_os_pes:  # a origem de "Trazer do modelo" (Robot), quando foi ela
        registro_base = robot_ui.registro(
            "pb_robot", registro_base, st.session_state[CASOS_TELA] if varias else None
        )
    registro_base["titulo"] = str(registro_base.get("titulo", "")) + sufixo_titulo
    botoes = st.columns(2)
    botoes[0].download_button(
        "Baixar o memorial (Word)",
        data=lambda: bp.memorial_da_base(
            resultado,
            projeto=projeto_ativo,
            combinacoes_completas=completas,
            registro_preparado=registro_base,
        ),
        file_name="memorial_placa_de_base.docx",
        mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        icon=":material/description:",
        width="stretch",
        on_click="ignore",
        key="pb_memorial_word",
        help=AJUDA["btn_memorial_word"],
    )
    botoes[1].download_button(
        "Baixar o memorial (PDF)",
        data=lambda: bp.memorial_da_base(
            resultado,
            projeto=projeto_ativo,
            formato="pdf",
            combinacoes_completas=completas,
            registro_preparado=registro_base,
        ),
        file_name="memorial_placa_de_base.pdf",
        mime="application/pdf",
        icon=":material/picture_as_pdf:",
        width="stretch",
        on_click="ignore",
        key="pb_memorial_pdf",
        help=AJUDA["btn_memorial_pdf"],
    )
with st.container(border=True), secao_protegida("Registrar no projeto"):
    st.subheader("Registrar no projeto", help=AJUDA["reg_registrar"])
    botao_registrar_calculo(
        registro_base,
        key="registrar_placa_de_base",
        rotulo="Registrar a base no projeto ativo",
    )
