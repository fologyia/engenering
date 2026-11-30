"""Ligações estruturais: chapa simples, dupla cantoneira, perfil formado a frio e as soldadas."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from components import robot_esforcos_ui as robot_ui
from components.figuras import mostrar_figura
from components.ligacoes_help import AJUDA
from components.project_tools import botao_registrar_calculo
from components.robustez import secao_protegida
from components.ui import cabecalho_pagina, configurar_pagina
from components.verification_table import mostrar_verificacoes_resumidas, texto_markdown
from core import bolted_connection as bc
from core import cantoneiras as ct
from core import ligacao_barra_parafusada as lbp
from core import ligacao_chapa_de_cabeca as lcc
from core import ligacao_contorno as lc
from core import ligacoes as lg
from core import ligacoes_soldadas as ls
from core import section_catalog as sc
from core import soldas as sd
from core.project_store import obter_projeto_ativo
from core.verificacao import csv_verificacoes

configurar_pagina("Ligações estruturais", ":material/link:")
cabecalho_pagina(
    "Ligações estruturais",
    "Dimensionamento e verificação das ligações parafusadas e soldadas usuais de mezaninos e "
    "escadas, conforme a NBR 8800 e a NBR 14762.",
    categoria="Dimensionamento complementar",
    icone=":material/link:",
    cor="blue",
    ajuda_modulo="Ligações estruturais",
)

with st.expander("Escopo, premissas e casos não verificados", icon=":material/info:"):
    st.markdown(
        "- **Ligações parafusadas:** chapa simples e dupla cantoneira ligando viga em viga ou em "
        "pilar (NBR 8800) e a ligação de perfil formado a frio (NBR 14762). A chapa simples "
        "também verifica a solda dela no apoio.\n"
        "- **Ligações soldadas:** grupo de filetes no plano, barra (cantoneira ou tala) soldada na "
        "chapa de nó, chapa soldada no apoio, com filete, penetração total ou parcial, e perfil "
        "(W, HP, I, U ou cantoneira) soldado numa chapa em todo o contorno, com N, V, M e torção "
        "(NBR 8800:2025; a 2008 para conferir projetos antigos).\n"
        "- **Premissas:** forças de cálculo (combinação ELU) informadas; ligações flexíveis "
        "(rotuladas); o apoio é verificado só junto à ligação — o perfil do apoio como um todo é "
        "do cálculo dele. As premissas de cada caso vão no memorial.\n"
        "- **Não verificados aqui (ficam com o projetista):** ligação rígida (com momento na "
        "viga), a flexão da chapa de extremidade (no perfil soldado no contorno, só a solda e o "
        "metal-base junto a ela), enrijecedores, efeito de alavanca em ligação soldada, "
        "fadiga e a flambagem da barra (só a da chapa de nó entra)."
    )

PARAFUSADAS = "parafusadas"
SOLDADAS = "soldadas"
PARTES = {PARAFUSADAS: "Ligações parafusadas", SOLDADAS: "Ligações soldadas"}
TIPOS_PARAFUSADOS = {
    lg.CHAPA_SIMPLES: "Chapa simples (viga–viga e viga–pilar)",
    lg.CANTONEIRA_DUPLA: "Dupla cantoneira (viga–viga e viga–pilar)",
    lg.CHAPA_DE_CABECA: "Chapa de cabeça (viga W ou U)",
    lg.PERFIL_FRIO: "Perfil formado a frio (NBR 14762)",
    lg.BARRA_PARAFUSADA: "Barra parafusada na chapa de nó (contraventamento)",
}
TIPOS_SOLDADOS = {
    lg.SOLDA: "Grupo de filetes no plano",
    lg.BARRA_SOLDADA: "Barra soldada na chapa de nó",
    lg.CHAPA_NO_APOIO: "Chapa soldada no apoio",
    lg.PERFIL_NO_CONTORNO: "Perfil soldado em todo o contorno",
}
FAMILIAS_DE_VIGA = ("W (mesa larga)", "I duplamente simétrico", "U (canal laminado)")
PERFIS_DE_VIGA = [n for n, p in sc.listar_perfis().items() if p.familia in FAMILIAS_DE_VIGA]
PERFIS_FRIOS = [
    *(n for n, p in sc.listar_perfis().items() if p.familia.startswith("C enrijecido")),
    lg.PERFIL_A_MAO,
]
PADRAO_CHAPA = lg.EntradaChapaSimples()
PADRAO_CANT = lg.EntradaCantoneiraDupla()
PADRAO_BARRA_PARAFUSADA = lbp.EntradaBarraParafusada()
PADRAO_CABECA = lcc.EntradaChapaDeCabeca()
PADRAO_FRIO = lg.EntradaPerfilFrio()
PADRAO_SOLDA = lg.EntradaSolda()
PADRAO_BARRA = ls.EntradaBarraSoldada()
PADRAO_T = ls.EntradaChapaNoApoio()
PADRAO_K = lc.EntradaPerfilNoContorno()
#: O perfil de partida de cada forma, quando ainda não há um guardado.
PERFIL_INICIAL = {
    lc.FORMA_I: PADRAO_K.perfil,
    lc.FORMA_U: lc.perfis_da_forma(lc.FORMA_U)[4],  # U 6" x 12,20
    lc.FORMA_L: lc.perfis_da_forma(lc.FORMA_L)[18],  # L 2" × 1/4"
}
PERFIS_DE_APOIO = ls.perfis_de_apoio()
CANTONEIRAS = list(ct.CATALOGO_CANTONEIRAS)
LADOS = {2: "Dos dois lados", 1: "De um lado só"}


def _indice(opcoes: list[str], valor: str) -> int:
    return opcoes.index(valor) if valor in opcoes else 0


def _valor(chave: str, padrao: object) -> object:
    """O valor de um campo que não aparece no caso escolhido: o guardado (persist_state) ou o padrão.

    Os campos que não se aplicam somem da tela; o cálculo não os usa, mas a entrada leva o último
    valor digitado, que volta quando o campo reaparece.
    """
    return st.session_state.get(chave, padrao)


def _norma_e_combinacao(colunas: list, prefixo: str) -> tuple[str, str]:
    """Norma e combinação (os γ) das ligações soldadas."""
    normas = list(sd.NORMAS)
    norma = colunas[0].selectbox(
        "Norma", normas, format_func=sd.NORMAS_ROTULOS.get, key=f"{prefixo}_norma",
        persist_state="session", help=AJUDA["norma_solda"],
    )  # fmt: skip
    combinacoes = list(sd.COMBINACOES)
    combinacao = colunas[1].selectbox(
        "Combinação de ações", combinacoes, format_func=sd.COMBINACOES.get,
        key=f"{prefixo}_comb", persist_state="session", help=AJUDA["combinacao"],
    )  # fmt: skip
    return norma, combinacao


def _apoio_da_solda(prefixo: str, padrao: ls.EntradaChapaNoApoio | ls.EntradaBarraSoldada) -> dict[str, object]:  # fmt: skip
    """O apoio da chapa soldada: uma chapa qualquer ou a mesa de um perfil I/H do catálogo.

    Só aparecem os campos do apoio escolhido: espessura para a chapa; perfil, posição na mesa e
    proximidade da ponta para o perfil.
    """
    colunas = iter(st.columns(4))
    apoios = list(ls.APOIOS)
    apoio = next(colunas).selectbox(
        "O apoio", apoios, format_func=ls.APOIOS.get, key=f"{prefixo}_apoio",
        persist_state="session", help=AJUDA["apoio_solda"],
    )  # fmt: skip
    perfil = apoio == ls.APOIO_PERFIL
    acos = list(lg.ACOS)
    aco_apoio = next(colunas).selectbox(
        "Aço do apoio", acos, index=_indice(acos, padrao.aco_apoio), key=f"{prefixo}_aco_apoio",
        persist_state="session", help=AJUDA["aco_apoio_solda"],
    )  # fmt: skip
    if perfil:
        perfil_apoio = next(colunas).selectbox(
            "Perfil do apoio", PERFIS_DE_APOIO, key=f"{prefixo}_perfil_apoio",
            persist_state="session", help=AJUDA["perfil_apoio"],
        )  # fmt: skip
        t_apoio = _valor(f"{prefixo}_t_apoio", padrao.t_apoio_mm)
        colunas = iter(st.columns(4))
        orientacoes = list(ls.ORIENTACOES)
        orientacao = next(colunas).selectbox(
            "Posição da chapa na mesa", orientacoes, format_func=ls.ORIENTACOES.get,
            key=f"{prefixo}_orient", persist_state="session", help=AJUDA["orientacao"],
        )  # fmt: skip
        perto = next(colunas).toggle(
            "Perto da ponta do perfil", key=f"{prefixo}_perto", persist_state="session",
            help=AJUDA["perto_extremidade"],
        )  # fmt: skip
    else:
        t_apoio = next(colunas).number_input(
            "Espessura do apoio (mm)", 1.0, 200.0, padrao.t_apoio_mm, 0.5,
            key=f"{prefixo}_t_apoio", persist_state="session", help=AJUDA["t_apoio_solda"],
        )  # fmt: skip
        perfil_apoio = ""
        orientacao = _valor(f"{prefixo}_orient", padrao.orientacao)
        perto = _valor(f"{prefixo}_perto", False)
    return {
        "apoio": apoio,
        "t_apoio_mm": float(t_apoio),
        "aco_apoio": aco_apoio,
        "perfil_apoio": perfil_apoio,
        "orientacao": orientacao,
        "perto_da_extremidade": bool(perto),
    }


parte = st.segmented_control(
    "Parte",
    list(PARTES),
    format_func=PARTES.get,
    default=PARAFUSADAS,
    key="lig_parte",
    persist_state="session",
    help=AJUDA["parte"],
)
# Um seletor de tipo por parte, cada um com a sua chave: voltar a uma parte reencontra o tipo
# que estava escolhido nela.
if parte == SOLDADAS:
    tipo = st.segmented_control(
        "Tipo de ligação soldada",
        list(TIPOS_SOLDADOS),
        format_func=TIPOS_SOLDADOS.get,
        default=lg.SOLDA,
        key="lig_tipo_solda",
        persist_state="session",
        help=AJUDA["tipo_soldada"],
    )
    tipo = tipo or lg.SOLDA
else:
    tipo = st.segmented_control(
        "Tipo de ligação parafusada",
        list(TIPOS_PARAFUSADOS),
        format_func=TIPOS_PARAFUSADOS.get,
        default=lg.CHAPA_SIMPLES,
        key="lig_tipo_parafuso",
        persist_state="session",
        help=AJUDA["tipo_parafusada"],
    )
    tipo = tipo or lg.CHAPA_SIMPLES
entrada: object

if tipo == lg.CHAPA_SIMPLES:
    with st.container(border=True), secao_protegida("1. A viga e o apoio"):
        st.subheader("1. A viga e o apoio", help=AJUDA["sec_viga"])
        c = st.columns(4)
        perfil = c[0].selectbox(
            "Perfil da viga apoiada",
            PERFIS_DE_VIGA,
            index=_indice(PERFIS_DE_VIGA, PADRAO_CHAPA.perfil),
            key="lig_perfil",
            persist_state="session",
            help=AJUDA["perfil"],
        )
        acos = list(bc.ACOS)
        aco_viga = c[1].selectbox(
            "Aço da viga",
            acos,
            index=_indice(acos, PADRAO_CHAPA.aco_viga),
            key="lig_aco_viga",
            persist_state="session",
            help=AJUDA["aco_viga"],
        )
        apoio = c[2].selectbox(
            "Apoio",
            list(lg.APOIOS),
            format_func=lg.APOIOS.get,
            key="lig_apoio",
            persist_state="session",
            help=AJUDA["apoio"],
        )
        t_apoio = c[3].number_input(
            "Espessura do apoio (mm)",
            0.5,
            100.0,
            PADRAO_CHAPA.t_apoio_mm,
            0.5,
            key="lig_t_apoio",
            persist_state="session",
            help=AJUDA["t_apoio"],
        )
        c = st.columns([1, 1, 1, 1])
        recorte = c[0].toggle(
            "Mesa superior recortada",
            value=PADRAO_CHAPA.recorte,
            key="lig_recorte",
            persist_state="session",
            help=AJUDA["recorte"],
        )
        if recorte:
            rec_h = c[1].number_input(
                "Altura do recorte (mm)",
                1.0,
                500.0,
                PADRAO_CHAPA.recorte_altura_mm,
                5.0,
                key="lig_rec_h",
                persist_state="session",
                help=AJUDA["recorte_altura"],
            )
            rec_c = c[2].number_input(
                "Comprimento do recorte (mm)",
                1.0,
                2000.0,
                PADRAO_CHAPA.recorte_comprimento_mm,
                5.0,
                key="lig_rec_c",
                persist_state="session",
                help=AJUDA["recorte_comprimento"],
            )
        else:
            rec_h = _valor("lig_rec_h", PADRAO_CHAPA.recorte_altura_mm)
            rec_c = _valor("lig_rec_c", PADRAO_CHAPA.recorte_comprimento_mm)
        normas = list(lg.NORMAS)
        norma = c[3].selectbox(
            "Norma",
            normas,
            format_func=lg.NORMAS_ROTULOS.get,
            key="lig_norma",
            persist_state="session",
            help=AJUDA["norma"],
        )
    with st.container(border=True), secao_protegida("2. Parafusos"):
        st.subheader("2. Parafusos", help=AJUDA["sec_parafusos"])
        c = st.columns(4)
        parafusos = list(bc.PARAFUSOS)
        parafuso = c[0].selectbox(
            "Parafuso",
            parafusos,
            index=_indice(parafusos, PADRAO_CHAPA.parafuso),
            key="lig_parafuso",
            persist_state="session",
            help=AJUDA["parafuso"],
        )
        graus = list(bc.GRAUS)
        grau = c[1].selectbox(
            "Grau",
            graus,
            key="lig_grau",
            persist_state="session",
            help=AJUDA["grau"],
        )
        n_par = c[2].number_input(
            "Nº de parafusos",
            1,
            12,
            PADRAO_CHAPA.n_parafusos,
            1,
            key="lig_n",
            persist_state="session",
            help=AJUDA["n_parafusos"],
        )
        rosca = c[3].toggle(
            "Rosca no plano de corte",
            value=True,
            key="lig_rosca",
            persist_state="session",
            help=AJUDA["rosca"],
        )
        broca = st.toggle(
            "Furos feitos com broca (área líquida sem os 2 mm)",
            value=False,
            key="lig_broca",
            persist_state="session",
            help=AJUDA["furo_broca"],
        )
        c = st.columns(5)
        valores = {}
        for coluna, (chave, rotulo, padrao, ajuda) in zip(
            c,
            (
                ("passo", "Passo (mm)", PADRAO_CHAPA.passo_mm, AJUDA["passo"]),
                (
                    "borda_v",
                    "Borda vertical da chapa (mm)",
                    PADRAO_CHAPA.borda_vertical_mm,
                    AJUDA["borda_vertical"],
                ),
                (
                    "a",
                    "Solda até os furos, a (mm)",
                    PADRAO_CHAPA.distancia_solda_furo_mm,
                    AJUDA["a"],
                ),
                (
                    "borda_h",
                    "Borda horizontal da chapa (mm)",
                    PADRAO_CHAPA.borda_horizontal_chapa_mm,
                    AJUDA["borda_horizontal"],
                ),
                (
                    "borda_alma",
                    "Furo à ponta da viga (mm)",
                    PADRAO_CHAPA.borda_alma_mm,
                    AJUDA["borda_alma"],
                ),
            ),
            strict=True,
        ):
            valores[chave] = coluna.number_input(
                rotulo,
                1.0,
                1000.0,
                padrao,
                5.0,
                key=f"lig_{chave}",
                persist_state="session",
                help=ajuda,
            )
        topo = st.columns(5)[0].number_input(
            "Parafuso ao topo da alma (mm)",
            1.0,
            1000.0,
            PADRAO_CHAPA.topo_alma_mm,
            5.0,
            key="lig_topo",
            persist_state="session",
            help=AJUDA["topo_alma"],
        )
    with st.container(border=True), secao_protegida("3. Chapa, solda e esforços"):
        st.subheader("3. Chapa e solda", help=AJUDA["sec_chapa"])
        c = st.columns(4)
        t_chapa = c[0].number_input(
            "Espessura da chapa (mm)",
            1.0,
            50.0,
            PADRAO_CHAPA.t_chapa_mm,
            0.5,
            key="lig_t_chapa",
            persist_state="session",
            help=AJUDA["t_chapa"],
        )
        aco_chapa = c[1].selectbox(
            "Aço da chapa",
            acos,
            index=_indice(acos, PADRAO_CHAPA.aco_chapa),
            key="lig_aco_chapa",
            persist_state="session",
            help=AJUDA["aco_chapa"],
        )
        perna = c[2].number_input(
            "Perna da solda (mm)",
            1.0,
            25.0,
            PADRAO_CHAPA.perna_solda_mm,
            1.0,
            key="lig_perna",
            persist_state="session",
            help=AJUDA["perna"],
        )
        eletrodos = list(lg.ELETRODOS)
        eletrodo = c[3].selectbox(
            "Eletrodo",
            eletrodos,
            index=_indice(eletrodos, "E70"),
            key="lig_eletrodo",
            persist_state="session",
            help=AJUDA["eletrodo"],
        )
        st.subheader("4. Esforços de cálculo", help=AJUDA["sec_esforcos"])
        robot_ui.ligacao("lig_robot_chapa", {"lig_v": "v", "lig_n_sd": "n"})
        registradas = lg.reacoes_do_projeto(obter_projeto_ativo())
        if registradas:
            rotulos = [r.rotulo for r in registradas]
            c = st.columns([3, 1])
            escolhida = c[0].selectbox(
                "Trazer de um cálculo ou do modelo",
                rotulos,
                key="lig_origem",
                help=AJUDA["origem"],
            )
            reacao = registradas[rotulos.index(escolhida)]
            c[1].button(
                "Usar esta reação",
                icon=":material/input:",
                key="lig_usar_reacao",
                help=AJUDA["usar_reacao"],
                on_click=st.session_state.update,
                kwargs={"lig_v": round(reacao.v_kN, 2), "lig_n_sd": round(reacao.n_kN, 2)},
            )
        c = st.columns(3)
        v_sd = c[0].number_input(
            "V_Sd (kN)",
            0.0,
            5000.0,
            PADRAO_CHAPA.v_sd_kN,
            1.0,
            key="lig_v",
            persist_state="session",
            help=AJUDA["v_sd"],
        )
        n_sd = c[1].number_input(
            "N_Sd (kN)",
            -5000.0,
            5000.0,
            0.0,
            1.0,
            key="lig_n_sd",
            persist_state="session",
            help=AJUDA["n_sd"],
        )
        anglo = c[2].toggle(
            "Critério Anglo American",
            key="lig_anglo",
            persist_state="session",
            help=AJUDA["anglo"],
        )
    entrada = lg.EntradaChapaSimples(
        perfil=perfil,
        aco_viga=aco_viga,
        apoio=apoio,
        t_apoio_mm=float(t_apoio),
        recorte=bool(recorte),
        recorte_altura_mm=float(rec_h),
        recorte_comprimento_mm=float(rec_c),
        parafuso=parafuso,
        grau=grau,
        rosca_no_plano=bool(rosca),
        furo_com_broca=bool(broca),
        n_parafusos=int(n_par),
        passo_mm=float(valores["passo"]),
        borda_vertical_mm=float(valores["borda_v"]),
        distancia_solda_furo_mm=float(valores["a"]),
        borda_horizontal_chapa_mm=float(valores["borda_h"]),
        borda_alma_mm=float(valores["borda_alma"]),
        topo_alma_mm=float(topo),
        t_chapa_mm=float(t_chapa),
        aco_chapa=aco_chapa,
        perna_solda_mm=float(perna),
        eletrodo=eletrodo,
        v_sd_kN=float(v_sd),
        n_sd_kN=float(n_sd),
        norma=norma,
        anglo=bool(anglo),
    )
elif tipo == lg.CANTONEIRA_DUPLA:
    acos = list(bc.ACOS)
    with st.container(border=True), secao_protegida("1. A viga e o apoio"):
        st.subheader("1. A viga e o apoio", help=AJUDA["sec_viga"])
        c = st.columns(4)
        perfil = c[0].selectbox(
            "Perfil da viga apoiada", PERFIS_DE_VIGA,
            index=_indice(PERFIS_DE_VIGA, PADRAO_CANT.perfil), key="lig_c_perfil",
            persist_state="session", help=AJUDA["perfil"],
        )  # fmt: skip
        aco_viga = c[1].selectbox(
            "Aço da viga", acos, index=_indice(acos, PADRAO_CANT.aco_viga), key="lig_c_aco_viga",
            persist_state="session", help=AJUDA["aco_viga"],
        )  # fmt: skip
        apoio = c[2].selectbox(
            "Apoio", list(lg.APOIOS), format_func=lg.APOIOS.get, key="lig_c_apoio",
            persist_state="session", help=AJUDA["apoio"],
        )  # fmt: skip
        t_apoio = c[3].number_input(
            "Espessura do apoio (mm)", 0.5, 100.0, PADRAO_CANT.t_apoio_mm, 0.5,
            key="lig_c_t_apoio", persist_state="session", help=AJUDA["t_apoio"],
        )  # fmt: skip
        c = st.columns(5)
        aco_apoio = c[0].selectbox(
            "Aço do apoio", acos, index=_indice(acos, PADRAO_CANT.aco_apoio), key="lig_c_aco_apoio",
            persist_state="session", help=AJUDA["aco_apoio"],
        )  # fmt: skip
        recorte = c[1].toggle(
            "Mesa superior recortada", value=PADRAO_CANT.recorte, key="lig_c_recorte",
            persist_state="session", help=AJUDA["recorte"],
        )  # fmt: skip
        if recorte:
            rec_h = c[2].number_input(
                "Altura do recorte (mm)", 1.0, 500.0, PADRAO_CANT.recorte_altura_mm, 5.0,
                key="lig_c_rec_h", persist_state="session", help=AJUDA["recorte_altura"],
            )  # fmt: skip
            rec_c = c[3].number_input(
                "Comprimento do recorte (mm)", 1.0, 2000.0, PADRAO_CANT.recorte_comprimento_mm,
                5.0, key="lig_c_rec_c", persist_state="session",
                help=AJUDA["recorte_comprimento"],
            )  # fmt: skip
        else:
            rec_h = _valor("lig_c_rec_h", PADRAO_CANT.recorte_altura_mm)
            rec_c = _valor("lig_c_rec_c", PADRAO_CANT.recorte_comprimento_mm)
        normas = list(lg.NORMAS)
        norma = c[4].selectbox(
            "Norma", normas, format_func=lg.NORMAS_ROTULOS.get, key="lig_c_norma",
            persist_state="session", help=AJUDA["norma"],
        )  # fmt: skip
    with st.container(border=True), secao_protegida("2. Cantoneiras e parafusos"):
        st.subheader("2. Cantoneiras e parafusos", help=AJUDA["sec_cantoneiras"])
        c = st.columns(4)
        cantoneiras = list(ct.CATALOGO_CANTONEIRAS)
        cantoneira = c[0].selectbox(
            "Cantoneira", cantoneiras, index=_indice(cantoneiras, PADRAO_CANT.cantoneira),
            key="lig_c_cantoneira", persist_state="session", help=AJUDA["cantoneira"],
        )  # fmt: skip
        aco_cant = c[1].selectbox(
            "Aço das cantoneiras", acos, index=_indice(acos, PADRAO_CANT.aco_cantoneira),
            key="lig_c_aco_cant", persist_state="session", help=AJUDA["aco_cantoneira"],
        )  # fmt: skip
        comprimento = c[2].number_input(
            "Comprimento das cantoneiras (mm)", 20.0, 2000.0, PADRAO_CANT.comprimento_mm, 5.0,
            key="lig_c_comp", persist_state="session", help=AJUDA["comprimento_cantoneira"],
        )  # fmt: skip
        parafusos = list(bc.PARAFUSOS)
        parafuso = c[3].selectbox(
            "Parafuso", parafusos, index=_indice(parafusos, PADRAO_CANT.parafuso),
            key="lig_c_parafuso", persist_state="session", help=AJUDA["parafuso"],
        )  # fmt: skip
        c = st.columns(4)
        grau = c[0].selectbox(
            "Grau", list(bc.GRAUS), key="lig_c_grau", persist_state="session", help=AJUDA["grau"]
        )
        n_par = c[1].number_input(
            "Parafusos por linha", 1, 12, PADRAO_CANT.n_parafusos, 1, key="lig_c_n",
            persist_state="session", help=AJUDA["n_parafusos"],
        )  # fmt: skip
        passo = c[2].number_input(
            "Passo (mm)", 1.0, 1000.0, PADRAO_CANT.passo_mm, 5.0, key="lig_c_passo",
            persist_state="session", help=AJUDA["passo"],
        )  # fmt: skip
        rosca = c[3].toggle(
            "Rosca no plano de corte", value=True, key="lig_c_rosca", persist_state="session",
            help=AJUDA["rosca"],
        )  # fmt: skip
        broca_c = st.toggle(
            "Furos feitos com broca (área líquida sem os 2 mm)", value=False, key="lig_c_broca",
            persist_state="session", help=AJUDA["furo_broca"],
        )  # fmt: skip
        c = st.columns(5)
        borda_v = c[0].number_input(
            "Borda vertical (mm)", 1.0, 1000.0, PADRAO_CANT.borda_vertical_mm, 5.0,
            key="lig_c_borda_v", persist_state="session", help=AJUDA["borda_vertical"],
        )  # fmt: skip
        g_alma = c[1].number_input(
            "Gabarito na alma (mm)", 1.0, 500.0, PADRAO_CANT.gabarito_alma_mm, 5.0,
            key="lig_c_g_alma", persist_state="session", help=AJUDA["gabarito_alma"],
        )  # fmt: skip
        g_apoio = c[2].number_input(
            "Gabarito no apoio (mm)", 1.0, 500.0, PADRAO_CANT.gabarito_apoio_mm, 5.0,
            key="lig_c_g_apoio", persist_state="session", help=AJUDA["gabarito_apoio"],
        )  # fmt: skip
        borda_alma = c[3].number_input(
            "Furo à ponta da viga (mm)", 1.0, 1000.0, PADRAO_CANT.borda_alma_mm, 5.0,
            key="lig_c_borda_alma", persist_state="session", help=AJUDA["borda_alma"],
        )  # fmt: skip
        topo = c[4].number_input(
            "Parafuso ao topo da alma (mm)", 1.0, 1000.0, PADRAO_CANT.topo_alma_mm, 5.0,
            key="lig_c_topo", persist_state="session", help=AJUDA["topo_alma"],
        )  # fmt: skip
    with st.container(border=True), secao_protegida("3. Esforço de cálculo"):
        st.subheader("3. Esforço de cálculo", help=AJUDA["sec_esforcos"])
        robot_ui.ligacao("lig_robot_cant", {"lig_c_v": "v"})
        registradas = lg.reacoes_do_projeto(obter_projeto_ativo())
        if registradas:
            rotulos = [r.rotulo for r in registradas]
            c = st.columns([3, 1])
            escolhida = c[0].selectbox(
                "Trazer de um cálculo ou do modelo", rotulos, key="lig_c_origem",
                help=AJUDA["origem"],
            )  # fmt: skip
            c[1].button(
                "Usar esta reação",
                icon=":material/input:",
                key="lig_c_usar_reacao",
                help=AJUDA["usar_reacao"],
                on_click=st.session_state.update,
                kwargs={"lig_c_v": round(registradas[rotulos.index(escolhida)].v_kN, 2)},
            )
        c = st.columns(2)
        v_sd = c[0].number_input(
            "V_Sd (kN)", 0.0, 5000.0, PADRAO_CANT.v_sd_kN, 1.0, key="lig_c_v",
            persist_state="session", help=AJUDA["v_sd"],
        )  # fmt: skip
        anglo = c[1].toggle(
            "Critério Anglo American", key="lig_c_anglo", persist_state="session",
            help=AJUDA["anglo"],
        )  # fmt: skip
    entrada = lg.EntradaCantoneiraDupla(
        perfil=perfil,
        aco_viga=aco_viga,
        apoio=apoio,
        t_apoio_mm=float(t_apoio),
        aco_apoio=aco_apoio,
        recorte=bool(recorte),
        recorte_altura_mm=float(rec_h),
        recorte_comprimento_mm=float(rec_c),
        cantoneira=cantoneira,
        aco_cantoneira=aco_cant,
        comprimento_mm=float(comprimento),
        parafuso=parafuso,
        grau=grau,
        rosca_no_plano=bool(rosca),
        furo_com_broca=bool(broca_c),
        n_parafusos=int(n_par),
        passo_mm=float(passo),
        borda_vertical_mm=float(borda_v),
        gabarito_alma_mm=float(g_alma),
        gabarito_apoio_mm=float(g_apoio),
        borda_alma_mm=float(borda_alma),
        topo_alma_mm=float(topo),
        v_sd_kN=float(v_sd),
        norma=norma,
        anglo=bool(anglo),
    )
elif tipo == lg.PERFIL_FRIO:
    with st.container(border=True), secao_protegida("1. Perfil e chapa"):
        st.subheader("1. Perfil e chapa", help=AJUDA["sec_perfil_frio"])
        c = st.columns(4)
        perfil = c[0].selectbox(
            "Perfil",
            PERFIS_FRIOS,
            index=_indice(PERFIS_FRIOS, PADRAO_FRIO.perfil),
            key="lig_f_perfil",
            persist_state="session",
            help=AJUDA["perfil_frio"],
        )
        acos_frio = list(lg.ACOS)
        aco_perfil = c[1].selectbox(
            "Aço do perfil",
            acos_frio,
            index=_indice(acos_frio, PADRAO_FRIO.aco_perfil),
            key="lig_f_aco",
            persist_state="session",
            help=AJUDA["aco_perfil"],
        )
        t_chapa = c[2].number_input(
            "Espessura da chapa (mm)",
            0.5,
            50.0,
            PADRAO_FRIO.t_chapa_mm,
            0.25,
            key="lig_f_t_chapa",
            persist_state="session",
            help=AJUDA["t_chapa_frio"],
        )
        aco_chapa = c[3].selectbox(
            "Aço da chapa",
            acos_frio,
            index=_indice(acos_frio, PADRAO_FRIO.aco_chapa),
            key="lig_f_aco_chapa",
            persist_state="session",
            help=AJUDA["aco_chapa_frio"],
        )
        t_mao = area_mao = x_mao = None
        if perfil == lg.PERFIL_A_MAO:
            c = st.columns(3)
            t_mao = c[0].number_input(
                "Espessura do perfil (mm)",
                0.4,
                8.0,
                3.0,
                0.05,
                key="lig_f_t",
                persist_state="session",
                help=AJUDA["t_perfil"],
            )
            area_mao = c[1].number_input(
                "Área (mm²)",
                10.0,
                20000.0,
                600.0,
                10.0,
                key="lig_f_area",
                persist_state="session",
                help=AJUDA["area_perfil"],
            )
            x_mao = c[2].number_input(
                "x̄ (mm)",
                0.0,
                300.0,
                12.0,
                0.5,
                key="lig_f_x",
                persist_state="session",
                help=AJUDA["x_perfil"],
            )
    with st.container(border=True), secao_protegida("2. Parafusos e furos"):
        st.subheader("2. Parafusos e furos", help=AJUDA["sec_parafusos_frio"])
        c = st.columns(4)
        parafusos = list(bc.PARAFUSOS)
        parafuso = c[0].selectbox(
            "Parafuso",
            parafusos,
            index=_indice(parafusos, PADRAO_FRIO.parafuso),
            key="lig_f_parafuso",
            persist_state="session",
            help=AJUDA["parafuso"],
        )
        especificacao = c[1].selectbox(
            "Especificação",
            list(lg.PARAFUSOS_FRIO),
            key="lig_f_espec",
            persist_state="session",
            help=AJUDA["especificacao"],
        )
        planos = c[2].selectbox(
            "Planos de corte",
            [1, 2],
            key="lig_f_planos",
            persist_state="session",
            help=AJUDA["planos"],
        )
        rosca = c[3].toggle(
            "Rosca no plano de corte",
            value=True,
            key="lig_f_rosca",
            persist_state="session",
            help=AJUDA["rosca"],
        )
        c = st.columns(6)
        n_linhas = c[0].number_input(
            "Linhas", 1, 6, PADRAO_FRIO.n_linhas, 1, key="lig_f_linhas",
            persist_state="session", help=AJUDA["n_linhas"],
        )  # fmt: skip
        n_por_linha = c[1].number_input(
            "Por linha", 1, 12, PADRAO_FRIO.n_por_linha, 1, key="lig_f_por_linha",
            persist_state="session", help=AJUDA["n_por_linha"],
        )  # fmt: skip
        passo = c[2].number_input(
            "Passo s (mm)", 1.0, 500.0, PADRAO_FRIO.passo_mm, 5.0, key="lig_f_passo",
            persist_state="session", help=AJUDA["passo_frio"],
        )  # fmt: skip
        gabarito = c[3].number_input(
            "Gabarito g (mm)", 1.0, 500.0, PADRAO_FRIO.gabarito_mm, 5.0, key="lig_f_g",
            persist_state="session", help=AJUDA["gabarito"],
        )  # fmt: skip
        borda = c[4].number_input(
            "Borda e (mm)", 1.0, 500.0, PADRAO_FRIO.borda_mm, 5.0, key="lig_f_e",
            persist_state="session", help=AJUDA["borda_frio"],
        )  # fmt: skip
        borda_lat = c[5].number_input(
            "Borda lateral e₁ (mm)", 1.0, 500.0, PADRAO_FRIO.borda_lateral_mm, 5.0,
            key="lig_f_e1", persist_state="session", help=AJUDA["borda_lateral"],
        )  # fmt: skip
    with st.container(border=True), secao_protegida("3. Esforços de cálculo"):
        st.subheader("3. Esforços de cálculo", help=AJUDA["sec_esforcos"])
        robot_ui.ligacao("lig_robot_frio", {"lig_f_n": "n", "lig_f_v": "v"})
        c = st.columns(4)
        n_sd = c[0].number_input(
            "N_Sd (kN)", -5000.0, 5000.0, PADRAO_FRIO.n_sd_kN, 1.0, key="lig_f_n",
            persist_state="session", help=AJUDA["n_sd_frio"],
        )  # fmt: skip
        v_sd = c[1].number_input(
            "V_Sd (kN)", -5000.0, 5000.0, 0.0, 1.0, key="lig_f_v",
            persist_state="session", help=AJUDA["v_sd_frio"],
        )  # fmt: skip
        barra_axial = c[2].toggle(
            "Barra de treliça ou contraventamento",
            value=True,
            key="lig_f_axial",
            persist_state="session",
            help=AJUDA["barra_axial"],
        )
        n_rd_barra = c[3].number_input(
            "N_Rd da barra (kN)",
            0.0,
            100000.0,
            value=None,
            step=1.0,
            placeholder="a tração calculada",
            key="lig_f_nrd",
            persist_state="session",
            help=AJUDA["n_rd_barra"],
        )
    entrada = lg.EntradaPerfilFrio(
        perfil=perfil,
        t_perfil_mm=t_mao,
        area_perfil_mm2=area_mao,
        excentricidade_mm=x_mao,
        aco_perfil=aco_perfil,
        t_chapa_mm=float(t_chapa),
        aco_chapa=aco_chapa,
        parafuso=parafuso,
        especificacao=especificacao,
        rosca_no_plano=bool(rosca),
        planos_de_corte=int(planos),
        n_linhas=int(n_linhas),
        n_por_linha=int(n_por_linha),
        passo_mm=float(passo),
        gabarito_mm=float(gabarito),
        borda_mm=float(borda),
        borda_lateral_mm=float(borda_lat),
        n_sd_kN=float(n_sd),
        v_sd_kN=float(v_sd),
        barra_axial=bool(barra_axial),
        n_rd_barra_kN=float(n_rd_barra) if n_rd_barra else None,
    )
elif tipo == lg.SOLDA:
    with st.container(border=True), secao_protegida("1. Os filetes"):
        st.subheader("1. Os filetes", help=AJUDA["sec_solda"])
        c = st.columns(3)
        norma_s, comb_s = _norma_e_combinacao(c, "lig_s")
        metodos = list(lg.METODOS_SOLDA)
        metodo = c[2].selectbox(
            "Método",
            metodos,
            format_func=lg.METODOS_SOLDA.get,
            key="lig_s_metodo",
            persist_state="session",
            help=AJUDA["metodo_solda"],
        )
        c = st.columns(4)
        arranjo = c[0].selectbox(
            "Arranjo",
            list(lg.ARRANJOS),
            format_func=lg.ARRANJOS.get,
            index=list(lg.ARRANJOS).index(PADRAO_SOLDA.arranjo),
            key="lig_s_arranjo",
            persist_state="session",
            help=AJUDA["arranjo"],
        )
        comprimento = c[1].number_input(
            "Comprimento L (mm)", 5.0, 5000.0, PADRAO_SOLDA.comprimento_mm, 5.0,
            key="lig_s_l", persist_state="session", help=AJUDA["comprimento_solda"],
        )  # fmt: skip
        if arranjo == lg.ARRANJO_UM:
            largura = _valor("lig_s_b", PADRAO_SOLDA.largura_mm)
        else:
            largura = c[2].number_input(
                "Largura b (mm)", 5.0, 5000.0, PADRAO_SOLDA.largura_mm, 5.0, key="lig_s_b",
                persist_state="session", help=AJUDA["largura_solda"],
            )  # fmt: skip
        perna = c[3].number_input(
            "Perna (mm)", 1.0, 25.0, PADRAO_SOLDA.perna_mm, 1.0, key="lig_s_perna",
            persist_state="session", help=AJUDA["perna_solda"],
        )  # fmt: skip
        c = st.columns(4)
        eletrodos = list(lg.ELETRODOS)
        eletrodo = c[0].selectbox(
            "Eletrodo",
            eletrodos,
            index=_indice(eletrodos, "E70"),
            key="lig_s_eletrodo",
            persist_state="session",
            help=AJUDA["eletrodo"],
        )
        t1 = c[1].number_input(
            "t₁ chapa soldada (mm)", 0.4, 100.0, PADRAO_SOLDA.t1_mm, 0.5, key="lig_s_t1",
            persist_state="session", help=AJUDA["t1"],
        )  # fmt: skip
        t2 = c[2].number_input(
            "t₂ peça que recebe (mm)", 0.4, 100.0, PADRAO_SOLDA.t2_mm, 0.5, key="lig_s_t2",
            persist_state="session", help=AJUDA["t2"],
        )  # fmt: skip
        acos_solda = list(lg.ACOS)
        aco = c[3].selectbox(
            "Aço",
            acos_solda,
            index=_indice(acos_solda, PADRAO_SOLDA.aco),
            key="lig_s_aco",
            persist_state="session",
            help=AJUDA["aco_solda"],
        )
    with st.container(border=True), secao_protegida("2. Esforços de cálculo"):
        st.subheader("2. Esforços de cálculo", help=AJUDA["sec_esforcos"])
        c = st.columns(3)
        v_sd = c[0].number_input(
            "V_Sd (kN)", -5000.0, 5000.0, PADRAO_SOLDA.v_sd_kN, 1.0, key="lig_s_v",
            persist_state="session", help=AJUDA["v_solda"],
        )  # fmt: skip
        n_sd = c[1].number_input(
            "N_Sd (kN)", -5000.0, 5000.0, 0.0, 1.0, key="lig_s_n",
            persist_state="session", help=AJUDA["n_solda"],
        )  # fmt: skip
        m_sd = c[2].number_input(
            "M_Sd (kN·m)", -1000.0, 1000.0, 0.0, 0.1, key="lig_s_m",
            persist_state="session", help=AJUDA["m_solda"],
        )  # fmt: skip
    entrada = lg.EntradaSolda(
        arranjo=arranjo,
        comprimento_mm=float(comprimento),
        largura_mm=float(largura),
        perna_mm=float(perna),
        eletrodo=eletrodo,
        t1_mm=float(t1),
        t2_mm=float(t2),
        aco=aco,
        v_sd_kN=float(v_sd),
        n_sd_kN=float(n_sd),
        m_sd_kNm=float(m_sd),
        norma=norma_s,
        combinacao=comb_s,
        metodo=metodo,
    )
elif tipo == lg.BARRA_SOLDADA:
    P = PADRAO_BARRA
    with st.container(border=True), secao_protegida("1. A barra e a chapa de nó"):
        st.subheader("1. A barra e a chapa de nó", help=AJUDA["sec_barra"])
        c = st.columns(3)
        modos = list(ls.MODOS)
        modo_b = c[0].selectbox(
            "O que fazer", modos, format_func=ls.MODOS.get, key="lig_b_modo",
            persist_state="session", help=AJUDA["modo"],
        )  # fmt: skip
        norma_b, comb_b = _norma_e_combinacao(c[1:], "lig_b")
        dimensionar = modo_b == ls.MODO_DIMENSIONAR
        colunas = iter(st.columns(4))
        pecas = list(ls.PECAS)
        peca = next(colunas).selectbox(
            "A barra", pecas, format_func=ls.PECAS.get, key="lig_b_peca",
            persist_state="session", help=AJUDA["peca"],
        )  # fmt: skip
        e_cant = peca == ls.PECA_CANTONEIRA
        if e_cant:
            cantoneira = next(colunas).selectbox(
                "Cantoneira", CANTONEIRAS, index=_indice(CANTONEIRAS, P.cantoneira),
                key="lig_b_cant", persist_state="session", help=AJUDA["cantoneira_barra"],
            )  # fmt: skip
            largura_b = _valor("lig_b_larg", P.largura_mm)
            t_b = _valor("lig_b_t", P.t_peca_mm)
        else:
            cantoneira = _valor("lig_b_cant", P.cantoneira)
            largura_b = next(colunas).number_input(
                "Largura da chapa (mm)", 5.0, 1000.0, P.largura_mm, 5.0, key="lig_b_larg",
                persist_state="session", help=AJUDA["largura_barra"],
            )  # fmt: skip
            t_b = next(colunas).number_input(
                "Espessura da chapa (mm)", 1.0, 100.0, P.t_peca_mm, 0.5, key="lig_b_t",
                persist_state="session", help=AJUDA["t_barra"],
            )  # fmt: skip
        acos_b = list(lg.ACOS)
        aco_b = next(colunas).selectbox(
            "Aço da barra", acos_b, index=_indice(acos_b, P.aco_peca), key="lig_b_aco",
            persist_state="session", help=AJUDA["aco_barra"],
        )  # fmt: skip
        c = st.columns(4)
        duas = c[0].toggle(
            "Uma peça de cada lado da chapa de nó", key="lig_b_duas", persist_state="session",
            help=AJUDA["duas_pecas"],
        )  # fmt: skip
        t_no = c[1].number_input(
            "Espessura da chapa de nó (mm)", 1.0, 100.0, P.t_no_mm, 0.5, key="lig_b_tno",
            persist_state="session", help=AJUDA["t_no"],
        )  # fmt: skip
        aco_no = c[2].selectbox(
            "Aço da chapa de nó", acos_b, index=_indice(acos_b, P.aco_no), key="lig_b_aco_no",
            persist_state="session", help=AJUDA["aco_no"],
        )  # fmt: skip
        largura_no = c[3].number_input(
            "Largura da chapa de nó na seção de Whitmore (mm)", 0.0, 3000.0, P.largura_no_mm,
            5.0, key="lig_b_larg_no", persist_state="session", help=AJUDA["largura_no"],
        )  # fmt: skip
    with st.container(border=True), secao_protegida("2. Os filetes da barra"):
        st.subheader("2. Os filetes da barra", help=AJUDA["sec_filetes_barra"])
        colunas = iter(st.columns(4))
        perna_b = next(colunas).number_input(
            "Perna (mm)", 1.0, 25.0, P.perna_mm, 1.0, key="lig_b_perna",
            persist_state="session", help=AJUDA["perna_barra"],
        )  # fmt: skip
        eletrodos = list(lg.ELETRODOS)
        eletrodo_b = next(colunas).selectbox(
            "Eletrodo", eletrodos, index=_indice(eletrodos, P.eletrodo), key="lig_b_eletrodo",
            persist_state="session", help=AJUDA["eletrodo"],
        )  # fmt: skip
        distribuicoes = list(ls.DISTRIBUICOES)
        if e_cant:
            distribuicao = next(colunas).selectbox(
                "Comprimentos no dorso e na borda", distribuicoes,
                format_func=ls.DISTRIBUICOES.get, key="lig_b_dist", persist_state="session",
                help=AJUDA["distribuicao"],
            )  # fmt: skip
        else:
            distribuicao = _valor("lig_b_dist", P.distribuicao)
        ponta = next(colunas).toggle(
            "Filete também na ponta da barra", key="lig_b_ponta", persist_state="session",
            help=AJUDA["solda_na_ponta"],
        )  # fmt: skip
        colunas = iter(st.columns(4))
        if dimensionar:
            l_dorso = _valor("lig_b_la", P.l_dorso_mm)
            l_borda = _valor("lig_b_lb", P.l_borda_mm)
        else:
            l_dorso = next(colunas).number_input(
                "Filete do dorso (mm)", 5.0, 3000.0, P.l_dorso_mm, 5.0, key="lig_b_la",
                persist_state="session", help=AJUDA["l_dorso"],
            )  # fmt: skip
            l_borda = next(colunas).number_input(
                "Filete da borda (mm)", 5.0, 3000.0, P.l_borda_mm, 5.0, key="lig_b_lb",
                persist_state="session", help=AJUDA["l_borda"],
            )  # fmt: skip
        cobrimento = next(colunas).number_input(
            "Cobrimento da superposição (mm)", 0.0, 3000.0, P.cobrimento_mm, 5.0,
            key="lig_b_cob", persist_state="session", help=AJUDA["cobrimento"],
        )  # fmt: skip
        if dimensionar:
            passo_b = next(colunas).number_input(
                "Arredondar para (mm)", 1.0, 50.0, P.passo_arredondamento_mm, 1.0,
                key="lig_b_passo", persist_state="session", help=AJUDA["passo_arredondamento"],
            )  # fmt: skip
        else:
            passo_b = _valor("lig_b_passo", P.passo_arredondamento_mm)
    with st.container(border=True), secao_protegida("3. Esforços de cálculo"):
        st.subheader("3. Esforços de cálculo", help=AJUDA["sec_esforcos_barra"])
        c = st.columns(4)
        n_t = c[0].number_input(
            "Tração N_t,Sd (kN)", 0.0, 20000.0, P.n_t_sd_kN, 1.0, key="lig_b_nt",
            persist_state="session", help=AJUDA["n_t_barra"],
        )  # fmt: skip
        n_c = c[1].number_input(
            "Compressão N_c,Sd (kN)", 0.0, 20000.0, P.n_c_sd_kN, 1.0, key="lig_b_nc",
            persist_state="session", help=AJUDA["n_c_barra"],
        )  # fmt: skip
        minimo_b = c[2].toggle(
            "Mínimo de 45 kN (6.1.5.2)", value=True, key="lig_b_45", persist_state="session",
            help=AJUDA["minimo_45"],
        )  # fmt: skip
        anglo_b = c[3].toggle(
            "Critério Anglo American", key="lig_b_anglo", persist_state="session",
            help=AJUDA["anglo_barra"],
        )  # fmt: skip
        if n_c > 0:  # a flambagem da chapa de nó só entra com compressão
            c = st.columns(4)
            k_no = c[0].number_input(
                "K da chapa de nó", 0.5, 3.0, P.k_no, 0.05, key="lig_b_k",
                persist_state="session", help=AJUDA["k_no"],
            )  # fmt: skip
            l_livre = c[1].number_input(
                "Comprimento livre da chapa de nó (mm)", 1.0, 3000.0, P.l_livre_no_mm, 5.0,
                key="lig_b_lliv", persist_state="session", help=AJUDA["l_livre_no"],
            )  # fmt: skip
        else:
            k_no = _valor("lig_b_k", P.k_no)
            l_livre = _valor("lig_b_lliv", P.l_livre_no_mm)
    with st.container(border=True), secao_protegida("4. A chapa de nó soldada no apoio"):
        st.subheader("4. A chapa de nó soldada no apoio", help=AJUDA["sec_apoio_barra"])
        com_apoio = st.toggle(
            "Verificar a solda da chapa de nó no apoio", value=True, key="lig_b_com_apoio",
            persist_state="session", help=AJUDA["com_apoio"],
        )  # fmt: skip
        if com_apoio:
            c = st.columns(4)
            theta = c[0].number_input(
                "Ângulo θ entre a barra e o apoio (°)", 1.0, 90.0, P.theta_graus, 1.0,
                key="lig_b_theta", persist_state="session", help=AJUDA["theta"],
            )  # fmt: skip
            l_apoio = c[1].number_input(
                "Comprimento disponível no apoio (mm)" if dimensionar else "Comprimento da solda no apoio (mm)",
                5.0, 5000.0, P.l_apoio_mm, 5.0, key="lig_b_lapoio", persist_state="session",
                help=AJUDA["l_apoio"],
            )  # fmt: skip
            perna_apoio = c[2].number_input(
                "Perna no apoio (mm)", 1.0, 25.0, P.perna_apoio_mm, 1.0, key="lig_b_perna_apoio",
                persist_state="session", help=AJUDA["perna_apoio"],
            )  # fmt: skip
            excentricidade = c[3].number_input(
                "Excentricidade no apoio (mm)", -2000.0, 2000.0, P.excentricidade_mm, 5.0,
                key="lig_b_exc", persist_state="session", help=AJUDA["excentricidade"],
            )  # fmt: skip
            apoio_b = _apoio_da_solda("lig_b", P)
        else:
            theta = _valor("lig_b_theta", P.theta_graus)
            l_apoio = _valor("lig_b_lapoio", P.l_apoio_mm)
            perna_apoio = _valor("lig_b_perna_apoio", P.perna_apoio_mm)
            excentricidade = _valor("lig_b_exc", P.excentricidade_mm)
            apoio_b = {
                "apoio": _valor("lig_b_apoio", P.apoio),
                "t_apoio_mm": float(_valor("lig_b_t_apoio", P.t_apoio_mm)),
                "aco_apoio": _valor("lig_b_aco_apoio", P.aco_apoio),
                "perfil_apoio": "",
                "orientacao": _valor("lig_b_orient", P.orientacao),
                "perto_da_extremidade": bool(_valor("lig_b_perto", False)),
            }
    entrada = ls.EntradaBarraSoldada(
        norma=norma_b,
        combinacao=comb_b,
        modo=modo_b,
        peca=peca,
        cantoneira=cantoneira,
        largura_mm=float(largura_b),
        t_peca_mm=float(t_b),
        aco_peca=aco_b,
        duas_pecas=bool(duas),
        t_no_mm=float(t_no),
        aco_no=aco_no,
        largura_no_mm=float(largura_no),
        eletrodo=eletrodo_b,
        perna_mm=float(perna_b),
        distribuicao=distribuicao,
        solda_na_ponta=bool(ponta),
        l_dorso_mm=float(l_dorso),
        l_borda_mm=float(l_borda),
        cobrimento_mm=float(cobrimento),
        passo_arredondamento_mm=float(passo_b),
        n_t_sd_kN=float(n_t),
        n_c_sd_kN=float(n_c),
        k_no=float(k_no),
        l_livre_no_mm=float(l_livre),
        minimo_45kN=bool(minimo_b),
        anglo=bool(anglo_b),
        com_apoio=bool(com_apoio),
        theta_graus=float(theta),
        l_apoio_mm=float(l_apoio),
        perna_apoio_mm=float(perna_apoio),
        excentricidade_mm=float(excentricidade),
        **apoio_b,  # type: ignore[arg-type]
    )
elif tipo == lg.PERFIL_NO_CONTORNO:
    K = PADRAO_K
    with st.container(border=True), secao_protegida("1. O perfil e a chapa"):
        st.subheader("1. O perfil e a chapa", help=AJUDA["sec_contorno"])
        c = st.columns(3)
        norma_k, comb_k = _norma_e_combinacao(c[:2], "lig_k")
        formas = list(lc.FORMAS)
        forma_k = c[2].selectbox(
            "Tipo de perfil", formas, format_func=lc.FORMAS.get, key="lig_k_forma",
            persist_state="session", help=AJUDA["forma_contorno"],
        )  # fmt: skip
        c = st.columns(4)
        perfis_k = lc.perfis_da_forma(forma_k)
        perfil_k = c[0].selectbox(
            "Perfil", perfis_k, index=_indice(perfis_k, PERFIL_INICIAL[forma_k]),
            key=f"lig_k_perfil_{forma_k}", persist_state="session", help=AJUDA["perfil_contorno"],
        )  # fmt: skip
        acos_k = list(lg.ACOS)
        aco_perfil_k = c[1].selectbox(
            "Aço do perfil", acos_k, index=_indice(acos_k, K.aco_perfil), key="lig_k_aco",
            persist_state="session", help=AJUDA["aco_perfil_contorno"],
        )  # fmt: skip
        t_chapa_k = c[2].number_input(
            "Espessura da chapa (mm)", 1.0, 200.0, K.t_chapa_mm, 0.5, key="lig_k_t",
            persist_state="session", help=AJUDA["t_chapa_contorno"],
        )  # fmt: skip
        aco_chapa_k = c[3].selectbox(
            "Aço da chapa", acos_k, index=_indice(acos_k, K.aco_chapa), key="lig_k_aco_chapa",
            persist_state="session", help=AJUDA["aco_chapa_contorno"],
        )  # fmt: skip
        c = st.columns(4)
        eletrodos = list(lg.ELETRODOS)
        eletrodo_k = c[0].selectbox(
            "Eletrodo", eletrodos, index=_indice(eletrodos, K.eletrodo), key="lig_k_eletrodo",
            persist_state="session", help=AJUDA["eletrodo"],
        )  # fmt: skip
        perna_k = c[1].number_input(
            "Perna do filete (mm, 0 = automática)", 0.0, 25.0, K.perna_mm, 1.0, key="lig_k_perna",
            persist_state="session", help=AJUDA["perna_contorno"],
        )  # fmt: skip
    with st.container(border=True), secao_protegida("2. Esforços de cálculo"):
        st.subheader("2. Esforços de cálculo (no centro da seção)", help=AJUDA["sec_esforcos_contorno"])  # fmt: skip
        c = st.columns(3)
        n_k = c[0].number_input(
            "N_Sd (kN, tração +)", -20000.0, 20000.0, K.n_sd_kN, 1.0, key="lig_k_n",
            persist_state="session", help=AJUDA["n_contorno"],
        )  # fmt: skip
        vx_k = c[1].number_input(
            "V_x,Sd (kN)", -20000.0, 20000.0, K.vx_sd_kN, 1.0, key="lig_k_vx",
            persist_state="session", help=AJUDA["vx_contorno"],
        )  # fmt: skip
        vy_k = c[2].number_input(
            "V_y,Sd (kN)", -20000.0, 20000.0, K.vy_sd_kN, 1.0, key="lig_k_vy",
            persist_state="session", help=AJUDA["vy_contorno"],
        )  # fmt: skip
        c = st.columns(3)
        mx_k = c[0].number_input(
            "M_x,Sd (kN·m)", -5000.0, 5000.0, K.mx_sd_kNm, 0.1, key="lig_k_mx",
            persist_state="session", help=AJUDA["mx_contorno"],
        )  # fmt: skip
        my_k = c[1].number_input(
            "M_y,Sd (kN·m)", -5000.0, 5000.0, K.my_sd_kNm, 0.1, key="lig_k_my",
            persist_state="session", help=AJUDA["my_contorno"],
        )  # fmt: skip
        t_k = c[2].number_input(
            "T_Sd, torção (kN·m)", -5000.0, 5000.0, K.t_sd_kNm, 0.1, key="lig_k_tor",
            persist_state="session", help=AJUDA["t_contorno"],
        )  # fmt: skip
        contato_k = st.toggle(
            "Ponta faceada: a compressão passa por contato", key="lig_k_contato",
            persist_state="session", help=AJUDA["contato_contorno"],
        )  # fmt: skip
    entrada = lc.EntradaPerfilNoContorno(
        norma=norma_k,
        combinacao=comb_k,
        forma=forma_k,
        perfil=perfil_k,
        aco_perfil=aco_perfil_k,
        t_chapa_mm=float(t_chapa_k),
        aco_chapa=aco_chapa_k,
        eletrodo=eletrodo_k,
        perna_mm=float(perna_k),
        n_sd_kN=float(n_k),
        vx_sd_kN=float(vx_k),
        vy_sd_kN=float(vy_k),
        mx_sd_kNm=float(mx_k),
        my_sd_kNm=float(my_k),
        t_sd_kNm=float(t_k),
        contato=bool(contato_k),
    )
elif tipo == lg.CHAPA_DE_CABECA:
    CC = PADRAO_CABECA
    with st.container(border=True), secao_protegida("1. A viga e o apoio"):
        st.subheader("1. A viga e o apoio", help=AJUDA["sec_viga_cabeca"])
        c = st.columns(4)
        normas_cc = ["NBR8800_2024", "NBR8800_2008"]
        norma_cc = c[0].selectbox(
            "Norma", normas_cc, format_func=sd.NORMAS_ROTULOS.get, key="lig_cc_norma",
            persist_state="session", help=AJUDA["norma"],
        )  # fmt: skip
        perfis_cc = lcc.perfis_de_viga()
        perfil_cc = c[1].selectbox(
            "Perfil da viga (W, I ou U)", perfis_cc, index=_indice(perfis_cc, CC.perfil),
            key="lig_cc_perfil", persist_state="session", help=AJUDA["perfil_cabeca"],
        )  # fmt: skip
        acos_cc = list(bc.ACOS)
        aco_viga_cc = c[2].selectbox(
            "Aço da viga", acos_cc, index=_indice(acos_cc, CC.aco_viga), key="lig_cc_aco_viga",
            persist_state="session", help=AJUDA["aco_viga"],
        )  # fmt: skip
        v_cc = c[3].number_input(
            "Cortante V_Sd (kN)", 0.1, 5000.0, CC.v_sd_kN, 1.0, key="lig_cc_v",
            persist_state="session", help=AJUDA["v_sd"],
        )  # fmt: skip
        c = st.columns(3)
        apoios_cc = list(lcc.APOIOS)
        apoio_cc = c[0].selectbox(
            "Apoio", apoios_cc, format_func=lcc.APOIOS.get, index=_indice(apoios_cc, CC.apoio),
            key="lig_cc_apoio", persist_state="session", help=AJUDA["apoio"],
        )  # fmt: skip
        t_apoio_cc = c[1].number_input(
            "Espessura no apoio (mm)", 1.0, 100.0, CC.t_apoio_mm, 0.5, key="lig_cc_t_apoio",
            persist_state="session", help=AJUDA["t_apoio_cabeca"],
        )  # fmt: skip
        aco_apoio_cc = c[2].selectbox(
            "Aço do apoio", acos_cc, index=_indice(acos_cc, CC.aco_apoio),
            key="lig_cc_aco_apoio", persist_state="session", help=AJUDA["aco_apoio"],
        )  # fmt: skip
    with st.container(border=True), secao_protegida("2. A chapa e a solda"):
        st.subheader("2. A chapa e a solda", help=AJUDA["sec_chapa_cabeca"])
        c = st.columns(3)
        coberturas_cc = list(lcc.COBERTURAS)
        cobertura_cc = c[0].selectbox(
            "O que a chapa cobre", coberturas_cc, format_func=lcc.COBERTURAS.get,
            key="lig_cc_cobertura", persist_state="session", help=AJUDA["cobertura_cabeca"],
        )  # fmt: skip
        if cobertura_cc == lcc.COBRE_SECAO:
            tamanhos_cc = list(lcc.TAMANHOS)
            tamanho_cc = c[1].selectbox(
                "Tamanho da chapa", tamanhos_cc, format_func=lcc.TAMANHOS.get,
                index=_indice(tamanhos_cc, CC.tamanho), key="lig_cc_tamanho",
                persist_state="session", help=AJUDA["tamanho_cabeca"],
            )  # fmt: skip
            perna_mesa_cc = c[2].number_input(
                "Perna do filete nas mesas (mm)", 3.0, 25.0, CC.perna_mesa_mm, 1.0,
                key="lig_cc_perna_mesa", persist_state="session", help=AJUDA["perna_mesa_cabeca"],
            )  # fmt: skip
        else:
            tamanho_cc = _valor("lig_cc_tamanho", CC.tamanho)
            perna_mesa_cc = _valor("lig_cc_perna_mesa", CC.perna_mesa_mm)
        if cobertura_cc == lcc.COBRE_SECAO and tamanho_cc == lcc.TAMANHO_MAIOR:
            c = st.columns(3)
            extensao_cc = c[0].number_input(
                "Sobra acima e abaixo das mesas (mm)", 0.0, 200.0, CC.extensao_mm, 5.0,
                key="lig_cc_extensao", persist_state="session", help=AJUDA["extensao_cabeca"],
            )  # fmt: skip
            sobra_lateral_cc = c[1].number_input(
                "Sobra dos lados (mm)", 0.0, 200.0, CC.sobra_lateral_mm, 5.0,
                key="lig_cc_sobra_lateral", persist_state="session",
                help=AJUDA["sobra_lateral_cabeca"],
            )  # fmt: skip
        else:
            extensao_cc = _valor("lig_cc_extensao", CC.extensao_mm)
            sobra_lateral_cc = _valor("lig_cc_sobra_lateral", CC.sobra_lateral_mm)
        c = st.columns(4)
        t_cc = c[0].number_input(
            "Espessura da chapa (mm)", 3.0, 50.0, CC.t_chapa_mm, 0.5, key="lig_cc_t",
            persist_state="session", help=AJUDA["t_chapa_cabeca"],
        )  # fmt: skip
        aco_chapa_cc = c[1].selectbox(
            "Aço da chapa", acos_cc, index=_indice(acos_cc, CC.aco_chapa),
            key="lig_cc_aco_chapa", persist_state="session", help=AJUDA["aco_chapa"],
        )  # fmt: skip
        perna_cc = c[2].number_input(
            "Perna do filete (mm)", 3.0, 25.0, CC.perna_solda_mm, 1.0, key="lig_cc_perna",
            persist_state="session", help=AJUDA["perna_cabeca"],
        )  # fmt: skip
        eletrodos_cc = list(lg.ELETRODOS)
        eletrodo_cc = c[3].selectbox(
            "Eletrodo", eletrodos_cc, index=_indice(eletrodos_cc, CC.eletrodo),
            key="lig_cc_eletrodo", persist_state="session", help=AJUDA["eletrodo"],
        )  # fmt: skip
    with st.container(border=True), secao_protegida("3. Os parafusos"):
        st.subheader("3. Os parafusos", help=AJUDA["sec_parafusos_cabeca"])
        c = st.columns(4)
        designacoes_cc = list(bc.PARAFUSOS)
        parafuso_cc = c[0].selectbox(
            "Parafuso", designacoes_cc, index=_indice(designacoes_cc, CC.parafuso),
            key="lig_cc_paraf", persist_state="session", help=AJUDA["parafuso"],
        )  # fmt: skip
        graus_cc = list(bc.GRAUS)
        grau_cc = c[1].selectbox(
            "Grau", graus_cc, index=_indice(graus_cc, CC.grau), key="lig_cc_grau",
            persist_state="session", help=AJUDA["grau"],
        )  # fmt: skip
        rosca_cc = c[2].toggle(
            "Rosca no plano de corte", value=CC.rosca_no_plano, key="lig_cc_rosca",
            persist_state="session", help=AJUDA["rosca"],
        )  # fmt: skip
        broca_cc = c[3].toggle(
            "Furo feito com broca", key="lig_cc_broca", persist_state="session",
            help=AJUDA["furo_broca"],
        )  # fmt: skip
        viga_u = lcc.e_perfil_u(lcc.EntradaChapaDeCabeca(perfil=str(perfil_cc)))
        if viga_u:
            arranjos_cc = list(lcc.ARRANJOS_U)
            arranjo_cc = st.selectbox(
                "Arranjo dos parafusos na viga U", arranjos_cc, format_func=lcc.ARRANJOS_U.get,
                index=_indice(arranjos_cc, CC.arranjo_u), key="lig_cc_arranjo", persist_state="session", help=AJUDA["arranjo_u_cabeca"],
            )  # fmt: skip
        else:
            arranjo_cc = _valor("lig_cc_arranjo", CC.arranjo_u)
        c = st.columns(5)
        n_cc = c[0].number_input(
            "Parafusos por linha", 1, 12, CC.n_por_linha, 1, key="lig_cc_n",
            persist_state="session", help=AJUDA["n_por_linha_cabeca"],
        )  # fmt: skip
        passo_cc = c[1].number_input(
            "Passo s (mm)", 10.0, 300.0, CC.passo_mm, 5.0, key="lig_cc_passo",
            persist_state="session", help=AJUDA["passo"],
        )  # fmt: skip
        borda_v_cc = c[2].number_input(
            "Borda vertical (mm)", 5.0, 200.0, CC.borda_vertical_mm, 1.0, key="lig_cc_bv",
            persist_state="session", help=AJUDA["borda_vertical_cabeca"],
        )  # fmt: skip
        if viga_u:
            distancia_cc = c[3].number_input(
                "Da face da alma ao furo (mm)", 10.0, 200.0, CC.distancia_alma_mm, 1.0,
                key="lig_cc_c", persist_state="session", help=AJUDA["distancia_alma_cabeca"],
            )  # fmt: skip
            gabarito_cc = _valor("lig_cc_g", CC.gabarito_mm)
        else:
            gabarito_cc = c[3].number_input(
                "Gabarito g (mm)", 20.0, 400.0, CC.gabarito_mm, 5.0, key="lig_cc_g",
                persist_state="session", help=AJUDA["gabarito_cabeca"],
            )  # fmt: skip
            distancia_cc = _valor("lig_cc_c", CC.distancia_alma_mm)
        borda_h_cc = c[4].number_input(
            "Borda lateral (mm)", 5.0, 200.0, CC.borda_horizontal_mm, 1.0, key="lig_cc_bh",
            persist_state="session", help=AJUDA["borda_lateral_cabeca"],
        )  # fmt: skip
    entrada = lcc.EntradaChapaDeCabeca(
        norma=str(norma_cc),
        perfil=str(perfil_cc),
        aco_viga=str(aco_viga_cc),
        apoio=str(apoio_cc),
        t_apoio_mm=float(t_apoio_cc),
        aco_apoio=str(aco_apoio_cc),
        t_chapa_mm=float(t_cc),
        aco_chapa=str(aco_chapa_cc),
        parafuso=str(parafuso_cc),
        grau=str(grau_cc),
        rosca_no_plano=bool(rosca_cc),
        furo_com_broca=bool(broca_cc),
        n_por_linha=int(n_cc),
        passo_mm=float(passo_cc),
        borda_vertical_mm=float(borda_v_cc),
        gabarito_mm=float(gabarito_cc),  # type: ignore[arg-type]
        borda_horizontal_mm=float(borda_h_cc),
        perna_solda_mm=float(perna_cc),
        eletrodo=str(eletrodo_cc),
        v_sd_kN=float(v_cc),
        cobertura=str(cobertura_cc),
        extensao_mm=float(extensao_cc),  # type: ignore[arg-type]
        perna_mesa_mm=float(perna_mesa_cc),  # type: ignore[arg-type]
        arranjo_u=str(arranjo_cc),
        distancia_alma_mm=float(distancia_cc),  # type: ignore[arg-type]
        tamanho=str(tamanho_cc),
        sobra_lateral_mm=float(sobra_lateral_cc),  # type: ignore[arg-type]
    )
elif tipo == lg.BARRA_PARAFUSADA:
    BP = PADRAO_BARRA_PARAFUSADA
    with st.container(border=True), secao_protegida("1. A barra e a chapa de nó"):
        st.subheader("1. A barra e a chapa de nó", help=AJUDA["sec_barra_parafusada"])
        colunas = iter(st.columns(4))
        normas_bp = list(lbp.NORMAS)
        norma_bp = next(colunas).selectbox(
            "Norma", normas_bp, format_func=sd.NORMAS_ROTULOS.get, key="lig_bp_norma",
            persist_state="session", help=AJUDA["norma"],
        )  # fmt: skip
        pecas_bp = list(lbp.PECAS)
        peca_bp = next(colunas).selectbox(
            "A barra", pecas_bp, format_func=lbp.PECAS.get, key="lig_bp_peca",
            persist_state="session", help=AJUDA["peca_parafusada"],
        )  # fmt: skip
        cant_bp = peca_bp == lbp.PECA_CANTONEIRA
        if cant_bp:
            cantoneira_bp = next(colunas).selectbox(
                "Cantoneira", CANTONEIRAS, index=_indice(CANTONEIRAS, BP.cantoneira),
                key="lig_bp_cant", persist_state="session", help=AJUDA["cantoneira_barra"],
            )  # fmt: skip
            largura_bp = _valor("lig_bp_larg", BP.largura_mm)
            t_bp = _valor("lig_bp_t", BP.t_peca_mm)
        else:
            cantoneira_bp = _valor("lig_bp_cant", BP.cantoneira)
            largura_bp = next(colunas).number_input(
                "Largura da chapa (mm)", 5.0, 1000.0, BP.largura_mm, 5.0, key="lig_bp_larg",
                persist_state="session", help=AJUDA["largura_barra"],
            )  # fmt: skip
            t_bp = st.number_input(
                "Espessura da chapa (mm)", 1.0, 100.0, BP.t_peca_mm, 0.5, key="lig_bp_t",
                persist_state="session", help=AJUDA["t_barra"],
            )  # fmt: skip
        acos_bp = list(bc.ACOS)
        aco_bp = next(colunas).selectbox(
            "Aço da barra", acos_bp, index=_indice(acos_bp, BP.aco_peca), key="lig_bp_aco",
            persist_state="session", help=AJUDA["aco_barra"],
        )  # fmt: skip
        c = st.columns(4)
        duas_bp = (
            c[0].toggle(
                "Cantoneira dupla (uma de cada lado)",
                key="lig_bp_duas",
                persist_state="session",
                help=AJUDA["duas_cantoneiras"],
            )  # fmt: skip
            if cant_bp
            else False
        )
        t_no_bp = c[1].number_input(
            "Espessura da chapa de nó (mm)", 1.0, 100.0, BP.t_no_mm, 0.5, key="lig_bp_tno",
            persist_state="session", help=AJUDA["t_no"],
        )  # fmt: skip
        aco_no_bp = c[2].selectbox(
            "Aço da chapa de nó", acos_bp, index=_indice(acos_bp, BP.aco_no), key="lig_bp_aco_no",
            persist_state="session", help=AJUDA["aco_no"],
        )  # fmt: skip
        largura_no_bp = c[3].number_input(
            "Largura da chapa de nó na seção de Whitmore (mm)", 0.0, 3000.0, BP.largura_no_mm,
            5.0, key="lig_bp_larg_no", persist_state="session", help=AJUDA["largura_no"],
        )  # fmt: skip
    with st.container(border=True), secao_protegida("2. Os parafusos"):
        st.subheader("2. Os parafusos", help=AJUDA["sec_parafusos_barra"])
        c = st.columns(4)
        designacoes_bp = list(bc.PARAFUSOS)
        parafuso_bp = c[0].selectbox(
            "Parafuso", designacoes_bp, index=_indice(designacoes_bp, BP.parafuso),
            key="lig_bp_paraf", persist_state="session", help=AJUDA["parafuso"],
        )  # fmt: skip
        graus_bp = list(bc.GRAUS)
        grau_bp = c[1].selectbox(
            "Grau", graus_bp, index=_indice(graus_bp, BP.grau), key="lig_bp_grau",
            persist_state="session", help=AJUDA["grau"],
        )  # fmt: skip
        rosca_bp = c[2].toggle(
            "Rosca no plano de corte", value=BP.rosca_no_plano, key="lig_bp_rosca",
            persist_state="session", help=AJUDA["rosca"],
        )  # fmt: skip
        broca_bp = c[3].toggle(
            "Furo feito com broca", key="lig_bp_broca", persist_state="session",
            help=AJUDA["furo_broca"],
        )  # fmt: skip
        c = st.columns(5)
        n_bp = c[0].number_input(
            "Parafusos na linha", 1, 12, BP.n_parafusos, 1, key="lig_bp_n",
            persist_state="session", help=AJUDA["n_parafusos_barra"],
        )  # fmt: skip
        passo_bp = c[1].number_input(
            "Passo s (mm)", 10.0, 500.0, BP.passo_mm, 5.0, key="lig_bp_passo",
            persist_state="session", help=AJUDA["passo_barra"],
        )  # fmt: skip
        borda_b_bp = c[2].number_input(
            "Ponta da barra (mm)", 5.0, 300.0, BP.borda_barra_mm, 1.0, key="lig_bp_borda_b",
            persist_state="session", help=AJUDA["borda_barra"],
        )  # fmt: skip
        borda_n_bp = c[3].number_input(
            "Borda da chapa de nó (mm)", 5.0, 300.0, BP.borda_no_mm, 1.0, key="lig_bp_borda_n",
            persist_state="session", help=AJUDA["borda_no_barra"],
        )  # fmt: skip
        gabarito_bp = c[4].number_input(
            "Gabarito g (mm)", 5.0, 300.0, BP.gabarito_mm, 1.0, key="lig_bp_g",
            persist_state="session", help=AJUDA["gabarito_barra"],
        )  # fmt: skip
    with st.container(border=True), secao_protegida("3. Os esforços"):
        st.subheader("3. Os esforços", help=AJUDA["sec_esforcos_parafusada"])
        c = st.columns(3)
        n_t_bp = c[0].number_input(
            "Tração N_t,Sd (kN)", 0.0, 20000.0, BP.n_t_sd_kN, 1.0, key="lig_bp_nt",
            persist_state="session", help=AJUDA["n_t_barra"],
        )  # fmt: skip
        n_c_bp = c[1].number_input(
            "Compressão N_c,Sd (kN)", 0.0, 20000.0, BP.n_c_sd_kN, 1.0, key="lig_bp_nc",
            persist_state="session", help=AJUDA["n_c_barra"],
        )  # fmt: skip
        minimo_bp = c[2].toggle(
            "Força mínima de 45 kN", value=BP.minimo_45kN, key="lig_bp_min",
            persist_state="session", help=AJUDA["minimo_45"],
        )  # fmt: skip
        c = st.columns(3)
        if n_c_bp > 0:
            k_no_bp = c[0].number_input(
                "K da chapa de nó", 0.5, 3.0, BP.k_no, 0.05, key="lig_bp_k",
                persist_state="session", help=AJUDA["k_no"],
            )  # fmt: skip
            l_livre_bp = c[1].number_input(
                "Comprimento livre da chapa de nó (mm)", 1.0, 3000.0, BP.l_livre_no_mm, 5.0,
                key="lig_bp_lliv", persist_state="session", help=AJUDA["l_livre_no"],
            )  # fmt: skip
        else:
            k_no_bp = _valor("lig_bp_k", BP.k_no)
            l_livre_bp = _valor("lig_bp_lliv", BP.l_livre_no_mm)
        theta_bp = c[2].number_input(
            "Ângulo θ entre a barra e o apoio (°)", 1.0, 90.0, BP.theta_graus, 1.0,
            key="lig_bp_theta", persist_state="session", help=AJUDA["theta"],
        )  # fmt: skip
    entrada = lbp.EntradaBarraParafusada(
        norma=str(norma_bp),
        peca=str(peca_bp),
        cantoneira=str(cantoneira_bp),
        largura_mm=float(largura_bp),  # type: ignore[arg-type]
        t_peca_mm=float(t_bp),  # type: ignore[arg-type]
        aco_peca=str(aco_bp),
        duas_pecas=bool(duas_bp),
        t_no_mm=float(t_no_bp),
        aco_no=str(aco_no_bp),
        largura_no_mm=float(largura_no_bp),
        parafuso=str(parafuso_bp),
        grau=str(grau_bp),
        rosca_no_plano=bool(rosca_bp),
        furo_de_broca=bool(broca_bp),
        n_parafusos=int(n_bp),
        passo_mm=float(passo_bp),
        borda_barra_mm=float(borda_b_bp),
        borda_no_mm=float(borda_n_bp),
        gabarito_mm=float(gabarito_bp),
        n_t_sd_kN=float(n_t_bp),
        n_c_sd_kN=float(n_c_bp),
        k_no=float(k_no_bp),  # type: ignore[arg-type]
        l_livre_no_mm=float(l_livre_bp),  # type: ignore[arg-type]
        minimo_45kN=bool(minimo_bp),
        theta_graus=float(theta_bp),
    )
else:
    T = PADRAO_T
    with st.container(border=True), secao_protegida("1. A solda"):
        st.subheader("1. A solda", help=AJUDA["sec_chapa_apoio"])
        c = st.columns(4)
        modo_t = c[0].selectbox(
            "O que fazer", list(ls.MODOS), format_func=ls.MODOS.get, key="lig_c2_modo",
            persist_state="session", help=AJUDA["modo_chapa"],
        )  # fmt: skip
        norma_t, comb_t = _norma_e_combinacao(c[1:3], "lig_c2")
        tipos_de_solda = list(ls.TIPOS_DE_SOLDA)
        tipo_solda = c[3].selectbox(
            "Tipo de solda", tipos_de_solda, format_func=ls.TIPOS_DE_SOLDA.get, key="lig_c2_tipo",
            persist_state="session", help=AJUDA["tipo_solda"],
        )  # fmt: skip
        filete = tipo_solda == ls.TIPO_FILETE
        parcial = tipo_solda == ls.TIPO_PARCIAL
        dimensionar_t = modo_t == ls.MODO_DIMENSIONAR
        colunas = iter(st.columns(4))
        if tipo_solda == ls.TIPO_TOTAL:
            lados = _valor("lig_c2_lados", 2)
        else:
            lados = next(colunas).selectbox(
                "Lados da chapa com solda", [2, 1], format_func=LADOS.get, key="lig_c2_lados",
                persist_state="session", help=AJUDA["lados"],
            )  # fmt: skip
        if filete:
            perna_t = next(colunas).number_input(
                "Perna do filete (mm)", 1.0, 25.0, T.perna_mm, 1.0, key="lig_c2_perna",
                persist_state="session", help=AJUDA["perna_chapa"],
            )  # fmt: skip
        else:
            perna_t = _valor("lig_c2_perna", T.perna_mm)
        if parcial:
            profundidade = next(colunas).number_input(
                "Profundidade do chanfro S (mm)", 1.0, 100.0, T.profundidade_mm, 0.5,
                key="lig_c2_prof", persist_state="session", help=AJUDA["profundidade"],
            )  # fmt: skip
            menos3 = next(colunas).toggle(
                "Garganta = S − 3 mm", key="lig_c2_menos3", persist_state="session",
                help=AJUDA["menos_3mm"],
            )  # fmt: skip
        else:
            profundidade = _valor("lig_c2_prof", T.profundidade_mm)
            menos3 = _valor("lig_c2_menos3", False)
        eletrodos = list(lg.ELETRODOS)
        eletrodo_t = next(colunas).selectbox(
            "Eletrodo", eletrodos, index=_indice(eletrodos, T.eletrodo), key="lig_c2_eletrodo",
            persist_state="session", help=AJUDA["eletrodo"],
        )  # fmt: skip
        if filete:
            intermitente = next(colunas).toggle(
                "Filete intermitente", value=T.intermitente, key="lig_c2_inter",
                persist_state="session", help=AJUDA["intermitente"],
            )  # fmt: skip
        else:
            intermitente = _valor("lig_c2_inter", T.intermitente)
        inter = filete and bool(intermitente)
        if inter:
            colunas = iter(st.columns(4))
            segmento = next(colunas).number_input(
                "Segmento (mm)", 5.0, 1000.0, T.segmento_mm, 5.0, key="lig_c2_seg",
                persist_state="session", help=AJUDA["segmento"],
            )  # fmt: skip
            if dimensionar_t:
                n_seg = _valor("lig_c2_nseg", T.n_segmentos)
            else:
                n_seg = next(colunas).number_input(
                    "Segmentos por linha", 1, 50, T.n_segmentos, 1, key="lig_c2_nseg",
                    persist_state="session", help=AJUDA["n_segmentos"],
                )  # fmt: skip
        else:
            segmento = _valor("lig_c2_seg", T.segmento_mm)
            n_seg = _valor("lig_c2_nseg", T.n_segmentos)
    with st.container(border=True), secao_protegida("2. A chapa e o apoio"):
        st.subheader("2. A chapa e o apoio", help=AJUDA["sec_chapa_e_apoio"])
        c = st.columns(4)
        t_t = c[0].number_input(
            "Espessura da chapa (mm)", 1.0, 200.0, T.t_chapa_mm, 0.5, key="lig_c2_t",
            persist_state="session", help=AJUDA["t_chapa_apoio"],
        )  # fmt: skip
        acos_t = list(lg.ACOS)
        aco_t = c[1].selectbox(
            "Aço da chapa", acos_t, index=_indice(acos_t, T.aco_chapa), key="lig_c2_aco",
            persist_state="session", help=AJUDA["aco_chapa_apoio"],
        )  # fmt: skip
        comprimento_t = c[2].number_input(
            "Comprimento da junta (mm)", 5.0, 5000.0, T.comprimento_mm, 5.0, key="lig_c2_l",
            persist_state="session", help=AJUDA["comprimento_junta"],
        )  # fmt: skip
        if dimensionar_t:
            passo_t = c[3].number_input(
                "Arredondar para (mm)", 1.0, 50.0, T.passo_arredondamento_mm, 1.0,
                key="lig_c2_passo", persist_state="session", help=AJUDA["passo_arredondamento"],
            )  # fmt: skip
        else:
            passo_t = _valor("lig_c2_passo", T.passo_arredondamento_mm)
        apoio_t = _apoio_da_solda("lig_c2", T)
    with st.container(border=True), secao_protegida("3. Esforços de cálculo"):
        st.subheader("3. Esforços de cálculo", help=AJUDA["sec_esforcos_chapa"])
        c = st.columns(4)
        n_t2 = c[0].number_input(
            "N_Sd normal ao apoio (kN)", -20000.0, 20000.0, T.n_sd_kN, 1.0, key="lig_c2_n",
            persist_state="session", help=AJUDA["n_chapa"],
        )  # fmt: skip
        v_t2 = c[1].number_input(
            "V_Sd ao longo da solda (kN)", -20000.0, 20000.0, T.v_sd_kN, 1.0, key="lig_c2_v",
            persist_state="session", help=AJUDA["v_chapa"],
        )  # fmt: skip
        m_t2 = c[2].number_input(
            "M_Sd no plano da chapa (kN·m)", -5000.0, 5000.0, T.m_sd_kNm, 0.1, key="lig_c2_m",
            persist_state="session", help=AJUDA["m_chapa"],
        )  # fmt: skip
        minimo_t = c[3].toggle(
            "Mínimo de 45 kN (6.1.5.2)", value=True, key="lig_c2_45", persist_state="session",
            help=AJUDA["minimo_45"],
        )  # fmt: skip
    entrada = ls.EntradaChapaNoApoio(
        norma=norma_t,
        combinacao=comb_t,
        modo=modo_t,
        tipo_solda=tipo_solda,
        lados=int(lados),
        t_chapa_mm=float(t_t),
        aco_chapa=aco_t,
        comprimento_mm=float(comprimento_t),
        perna_mm=float(perna_t),
        profundidade_mm=float(profundidade),
        descontar_3mm=bool(menos3),
        eletrodo=eletrodo_t,
        intermitente=bool(inter),
        segmento_mm=float(segmento),
        n_segmentos=int(n_seg),
        passo_arredondamento_mm=float(passo_t),
        n_sd_kN=float(n_t2),
        v_sd_kN=float(v_t2),
        m_sd_kNm=float(m_t2),
        minimo_45kN=bool(minimo_t),
        **apoio_t,  # type: ignore[arg-type]
    )

try:
    resultado = lg.calcular(entrada)
except lg.LigacaoInvalida as erro:
    st.error(f"Não foi possível calcular: {erro}", icon=":material/error:")
    st.stop()

st.header("Resultados")
mensagem = {"OK": st.success, "NÃO OK": st.error}.get(resultado.status, st.warning)
mensagem(
    lg.frase_do_resultado(resultado),
    icon={"OK": ":material/check_circle:", "NÃO OK": ":material/error:"}.get(
        resultado.status, ":material/warning:"
    ),
)
pendentes = lg.referencias_pendentes(resultado)
if pendentes:
    st.caption(
        f"{len(pendentes)} referência(s) da NBR 8800:2025 ainda pendente(s) de confirmação no "
        "texto da norma (seguem a 2008): aparecem com “(a confirmar)” nas fórmulas e itens da "
        "norma, abaixo das tabelas."
    )
c = st.columns(3)
c[0].metric("Status", resultado.status, help=AJUDA["res_status"])
c[1].metric(
    "Aproveitamento",
    f"{100 * resultado.aproveitamento_maximo:.0f} %",
    help=AJUDA["res_aproveitamento"],
)
margem = 100 * (1 - resultado.aproveitamento_maximo)
c[2].metric(
    "Margem restante",
    f"{margem:.0f} %" if margem >= 0 else f"excede {-margem:.0f} %",
    help=AJUDA["res_margem"],
)
governante = resultado.governante
if governante is not None:
    st.markdown(f"**Governa:** {texto_markdown(governante.nome)}", help=AJUDA["res_governa"])
for aviso in resultado.avisos:
    st.warning(aviso, icon=":material/warning:")
detalhamento = lg.detalhamento_adotado(resultado)
if detalhamento:
    st.subheader("Detalhamento adotado", help=AJUDA["res_adotado"])
    st.table(pd.DataFrame(detalhamento, columns=["Item", "Valor"]).set_index("Item"))
giro = 0  # o giro do desenho (só o das soldas gira); vai também para o memorial
with secao_protegida("Figura da ligação"):
    st.subheader("A ligação", help=AJUDA["res_figura"])
    if resultado.tipo in lg.TIPOS_QUE_GIRAM:
        giro = st.slider(
            "Girar o desenho",
            min_value=-180,
            max_value=180,
            value=0,
            step=5,
            format="%d°",
            key="lig_giro",
            persist_state="session",
            help=AJUDA["giro_desenho"],
        )
    desenho = lg.figura(resultado, giro_graus=giro)
    mostrar_figura(desenho)
st.subheader("Verificações", help=AJUDA["res_verificacoes"])
mostrar_verificacoes_resumidas(lg.verificacoes_por_grupo(resultado), nome=lg.nome_no_grupo)
st.download_button(
    "Verificações (CSV)",
    data=csv_verificacoes(list(resultado.verificacoes)),
    file_name=f"ligacao_{resultado.tipo}_verificacoes.csv",
    mime="text/csv",
    icon=":material/download:",
    key="lig_csv",
    help=AJUDA["btn_csv"],
)
with st.container(border=True), secao_protegida("Memorial desta ligação"):
    st.subheader("Memorial desta ligação", help=AJUDA["sec_memorial"])
    projeto_ativo = obter_projeto_ativo()
    registro_ligacao = lg.registro_ligacao(resultado, giro_graus=giro)
    if tipo == lg.CHAPA_SIMPLES:
        registro_ligacao = robot_ui.registro(
            "lig_robot_chapa", registro_ligacao, {"lig_v": v_sd, "lig_n_sd": n_sd}
        )
    elif tipo == lg.CANTONEIRA_DUPLA:
        registro_ligacao = robot_ui.registro("lig_robot_cant", registro_ligacao, {"lig_c_v": v_sd})
    elif tipo == lg.PERFIL_FRIO:
        registro_ligacao = robot_ui.registro(
            "lig_robot_frio", registro_ligacao, {"lig_f_n": n_sd, "lig_f_v": v_sd}
        )
    botoes = st.columns(2)
    botoes[0].download_button(
        "Baixar o memorial (Word)",
        data=lambda: lg.memorial_da_ligacao(
            resultado,
            projeto=projeto_ativo,
            giro_graus=giro,
            registro_preparado=registro_ligacao,
        ),
        file_name=f"memorial_ligacao_{resultado.tipo}.docx",
        mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        icon=":material/description:",
        width="stretch",
        on_click="ignore",
        key="lig_memorial_word",
        help=AJUDA["btn_memorial_word"],
    )
    botoes[1].download_button(
        "Baixar o memorial (PDF)",
        data=lambda: lg.memorial_da_ligacao(
            resultado,
            projeto=projeto_ativo,
            formato="pdf",
            giro_graus=giro,
            registro_preparado=registro_ligacao,
        ),
        file_name=f"memorial_ligacao_{resultado.tipo}.pdf",
        mime="application/pdf",
        icon=":material/picture_as_pdf:",
        width="stretch",
        on_click="ignore",
        key="lig_memorial_pdf",
        help=AJUDA["btn_memorial_pdf"],
    )
with st.container(border=True), secao_protegida("Registrar no projeto"):
    st.subheader("Registrar no projeto", help=AJUDA["reg_registrar"])
    botao_registrar_calculo(
        registro_ligacao,
        key="registrar_ligacao",
        rotulo="Registrar a ligação no projeto ativo",
    )
