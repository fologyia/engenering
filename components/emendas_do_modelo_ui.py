"""A Emenda de pilar ligada ao modelo (SolidWorks ou Robot): trazer uma emenda, sugerir as talas,
a emenda padronizada (uma tala por perfil de coluna) e verificar todas as emendas do modelo de uma
vez (:mod:`core.emendas_do_modelo`, :mod:`core.emendas_padronizadas`)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace
from typing import Any

import pandas as pd
import streamlit as st

from components.emenda_pilar_help import AJUDA
from components.project_tools import botao_registrar_calculo
from core import colunas_do_modelo as cdm
from core import emenda_pilar as ep
from core import emendas_do_modelo as edm
from core import emendas_padronizadas as epz
from core import leitura_do_modelo as ld
from core import load_combinations as comb
from core import memorial_modelo as mmod
from core import plano_de_cargas as pc
from core import robot
from core import robot_integracao as ri
from core import tratamento_do_modelo as tm
from core.project_store import CAMPO_GRAVACAO

PENDENTE = "emp_valores_pendentes"
NOTAS = "emp_notas_da_origem"
CASOS_BASE = "emp_casos_base"


# ---------------------------------------------------------------------------------------------
# Os campos da página
# ---------------------------------------------------------------------------------------------
def _sufixo(e: ep.EntradaEmenda) -> str:
    return "_u" if ep.PERFIS[e.perfil_superior].familia == ep.FAMILIA_U else ""


def campos_dos_perfis_e_esforcos(e: ep.EntradaEmenda) -> dict[str, Any]:
    """Os valores dos campos da página que vêm do modelo: perfis, aço, pilar e esforços."""
    s = _sufixo(e)
    campos: dict[str, Any] = {
        "emp_familia": ep.PERFIS[e.perfil_superior].familia,
        f"emp_perfil_s{s}": e.perfil_superior,
        f"emp_perfil_i{s}": e.perfil_inferior,
        "emp_aco_p": e.aco_perfis,
        "emp_Lx": float(e.Lx), "emp_Kx": float(e.Kx), "emp_Ly": float(e.Ly),
        "emp_Ky": float(e.Ky), "emp_a": float(e.a),
        "emp_vao_b": float(e.vao_b or 0.0),
        "emp_usar_nc": e.Nc_Rd_informado is not None,
    }  # fmt: skip
    if e.Nc_Rd_informado is not None:
        campos["emp_nc"] = float(e.Nc_Rd_informado)
    campos[CASOS_BASE] = [
        {"Caso": c.nome, "N (kN)": c.N, "M_x (kN·m)": c.Mx, "V (kN)": c.V, "M_y (kN·m)": c.My}
        for c in e.casos
    ]
    return campos


def campos_das_talas(e: ep.EntradaEmenda) -> dict[str, Any]:
    s = _sufixo(e)
    return {
        f"emp_bp{s}": float(e.bp), f"emp_tp{s}": float(e.tp), f"emp_nl{s}": int(e.nl),
        "emp_nr": int(e.nr), f"emp_g{s}": float(e.g), "emp_s": float(e.s), "emp_ep": float(e.ep),
        "emp_ec": float(e.ec), "emp_x1_u": float(e.x1_u), "emp_bw": float(e.bw),
        "emp_twp": float(e.twp), "emp_nc_alma": int(e.nc), "emp_m": int(e.m),
        "emp_sh": float(e.sh), "emp_sv": float(e.sv), "emp_ewv": float(e.ewv),
        "emp_ewc": float(e.ewc),
    }  # fmt: skip


def deixar_para_a_proxima(campos: Mapping[str, Any], notas: list[str]) -> None:
    """Os valores entram nos campos na próxima execução, antes de os campos serem desenhados (o
    Streamlit não deixa trocar o valor de um campo que já está na tela)."""
    st.session_state[PENDENTE] = dict(campos)
    st.session_state[NOTAS] = list(notas)


def aplicar_pendentes() -> None:
    """Chamado no começo da página, antes de qualquer campo."""
    campos = st.session_state.pop(PENDENTE, None)
    if not campos:
        return
    for chave, valor in campos.items():
        st.session_state[chave] = valor
    if CASOS_BASE in campos:
        st.session_state.pop("emp_casos", None)  # as edições antigas da tabela não valem mais


def casos_da_tabela(padrao: list[dict[str, Any]]) -> pd.DataFrame:
    linhas = st.session_state.get(CASOS_BASE) or padrao
    return pd.DataFrame(linhas, columns=["Caso", "N (kN)", "M_x (kN·m)", "V (kN)", "M_y (kN·m)"])


def mostrar_notas_da_origem() -> None:
    notas = st.session_state.get(NOTAS) or []
    if notas:
        st.info("\n".join(f"- {n}" for n in notas), icon=":material/info:")


# ---------------------------------------------------------------------------------------------
# O modelo do projeto
# ---------------------------------------------------------------------------------------------
class ModeloDoProjeto:
    def __init__(self, projeto: Mapping[str, Any] | None) -> None:
        self.dados = tm.do_projeto(projeto).dados if projeto else None
        self.geometria = ld.geometria_do_projeto(projeto) if projeto else ld.GeometriaDoModelo()
        self.plano = pc.plano_do_projeto(projeto) if projeto else pc.PlanoDeCargas()
        self.leituras: list[ld.LeituraDaBarra] = []
        self.emendas: list[edm.EmendaDoModelo] = []
        if self.dados is not None and self.dados.casos and self.geometria.corpos:
            self.leituras = ld.ler_barras(self.dados, self.geometria, self.plano)
            self.emendas = edm.achar_emendas(self.dados, self.leituras)

    @property
    def tem_modelo(self) -> bool:
        return self.dados is not None and bool(self.dados.casos) and bool(self.geometria.corpos)


def secao_trazer_do_modelo(modelo: ModeloDoProjeto, padrao: ep.EntradaEmenda) -> None:
    st.subheader("Trazer do modelo do SolidWorks", help=AJUDA["sec_do_modelo"])
    if not modelo.tem_modelo:
        st.caption(
            "O projeto ativo não tem o modelo do SolidWorks (os casos e o esqueleto). Envie em "
            "Esforços do modelo para trazer as emendas de lá; aqui dá para digitar tudo."
        )
        st.page_link("app_pages/esforcos_modelo.py", label="Esforços do modelo",
                     icon=":material/upload_file:")  # fmt: skip
        return
    if not modelo.emendas:
        st.caption(
            "Nenhuma emenda no modelo: dois pilares em pé que se encontram viram emenda, e em "
            "Esforços do modelo (seção Emendas dos pilares) dá para informar uma no meio de um "
            "pilar."
        )
        st.page_link("app_pages/esforcos_modelo.py", label="Esforços do modelo",
                     icon=":material/upload_file:")  # fmt: skip
        return
    c = st.columns([2, 1.4, 1])
    nomes = [e.nome for e in modelo.emendas]
    escolhida = c[0].selectbox("Emenda do modelo", nomes, key="emp_emenda_do_modelo",
                               help=AJUDA["emenda_do_modelo"])  # fmt: skip
    estados = c[1].multiselect(
        "Estados-limite", list(comb.COMBINACOES_ULTIMAS), default=[comb.ELU_NORMAL],
        key="emp_estados", help=AJUDA["estados"],
    )  # fmt: skip
    base = c[2].radio("Base no apoio", cdm.BASES, key="emp_base_modelo", help=AJUDA["base"])
    if not estados:
        st.caption("Escolha pelo menos um estado-limite.")
        return
    if st.button("Trazer esta emenda", icon=":material/download:", key="emp_trazer",
                 help=AJUDA["btn_trazer"]):  # fmt: skip
        assert modelo.dados is not None
        emenda = modelo.emendas[nomes.index(escolhida)]
        preparo = edm.preparar(modelo.dados, modelo.plano, estados)
        if preparo is None:
            st.error("Nenhum caso do plano de cargas foi importado.", icon=":material/error:")
            return
        (esforcos,) = edm.ler_esforcos(modelo.dados, modelo.leituras, preparo, [emenda])
        montada = edm.montar_entrada(
            esforcos, modelo.dados, modelo.geometria, modelo.leituras, padrao, base=str(base)
        )
        if montada.entrada is None:
            st.error(f"{emenda.nome}: {montada.motivo}", icon=":material/error:")
            return
        notas = [f"Trazido do modelo: {emenda.nome} ({emenda.origem}); esforços {esforcos.como}."]
        deixar_para_a_proxima(
            campos_dos_perfis_e_esforcos(montada.entrada),
            notas + list(montada.notas) + list(esforcos.avisos),
        )
        st.rerun()


def botao_sugerir_talas(entrada: ep.EntradaEmenda) -> None:
    st.subheader("Sugerir as talas", help=AJUDA["sec_sugerir"])
    if not st.button("Sugerir as talas para estes perfis, parafuso e esforços",
                     icon=":material/auto_fix_high:", key="emp_sugerir",
                     help=AJUDA["btn_sugerir"]):  # fmt: skip
        return
    try:
        s = ep.sugerir_talas(entrada)
    except ValueError as falha:
        st.error(str(falha), icon=":material/error:")
        return
    if not s.cabe:
        for nota in s.notas:
            st.error(nota, icon=":material/error:")
        return
    deixar_para_a_proxima(campos_das_talas(s.entrada), list(s.notas))
    st.rerun()


# ---------------------------------------------------------------------------------------------
# Emenda padronizada: todas as emendas do modelo, uma tala por perfil de coluna
# ---------------------------------------------------------------------------------------------
PADRONIZADA = "emp_padronizada"
APLICADA = "emp_padronizada_aplicada"
GUARDADAS = "emp_emendas_guardadas"


def _estados() -> list[str]:
    return list(st.session_state.get("emp_estados") or [comb.ELU_NORMAL])


def _base() -> str:
    return str(st.session_state.get("emp_base_modelo") or cdm.BASE_ROTULADA)


def emendas_do_projeto(projeto: Mapping[str, Any] | None) -> epz.EmendasDoProjeto:
    """As emendas do modelo do projeto ativo, guardadas enquanto o projeto não for gravado de
    novo (a leitura passa pela Flambagem de colunas em cada emenda)."""
    if not projeto:
        return epz.EmendasDoProjeto("", motivo="sem projeto ativo")
    estados, base = _estados(), _base()
    chave = (
        projeto.get("id"), projeto.get(CAMPO_GRAVACAO), projeto.get("updated_at"),
        tuple(estados), base,
    )  # fmt: skip
    guardado = st.session_state.get(GUARDADAS)
    if guardado is not None and guardado[0] == chave:
        return guardado[1]
    emendas = epz.emendas_do_projeto(projeto, estados, ep.EntradaEmenda(), base=base)
    st.session_state[GUARDADAS] = (chave, emendas)
    return emendas


def _da_pagina(padrao: ep.EntradaEmenda) -> ep.EntradaEmenda:
    """O parafuso, os aços e o tipo de emenda como estão nos campos (da execução anterior)."""
    s = st.session_state
    return replace(
        padrao,
        diametro=s.get("emp_diam", padrao.diametro), grau=s.get("emp_grau", padrao.grau),
        rosca_no_plano=bool(s.get("emp_rosca", padrao.rosca_no_plano)),
        aco_talas=s.get("emp_aco_t", padrao.aco_talas),
        contato=bool(s.get("emp_contato", padrao.contato)),
        gap=float(s.get("emp_gap", padrao.gap)),
        criterio_minimo=s.get("emp_criterio", padrao.criterio_minimo),
        distribuicao=s.get("emp_distribuicao", padrao.distribuicao),
    )  # fmt: skip


def _aplicar_grupo(grupo: epz.GrupoDeEmendas, padrao: ep.EntradaEmenda, origem: str) -> None:
    """Os perfis, o pilar, as combinações de todas as emendas do grupo e as talas sugeridas vão
    para os campos (a página ainda não os desenhou)."""
    envoltoria = epz.entrada_do_grupo(grupo, _da_pagina(padrao))
    campos = campos_dos_perfis_e_esforcos(envoltoria)
    notas = [
        f"Emenda padronizada ({origem}): {grupo.nome}. O resultado da página é o da envoltória "
        f"das {len(grupo.montadas)} emendas (todas as combinações juntas); a seção Emenda a "
        "emenda, depois do resumo, confere cada uma."
    ]
    try:
        sugestao: ep.Sugestao | None = ep.sugerir_talas(envoltoria)
    except ValueError as falha:
        sugestao = None
        notas.append(f"Talas não sugeridas: {falha}")
    if sugestao is not None and sugestao.cabe:
        campos.update(campos_das_talas(sugestao.entrada))
        notas += [f"Talas sugeridas para a coluna {grupo.perfis}.", *sugestao.notas]
    elif sugestao is not None:
        notas += [f"Talas não sugeridas: {n}" for n in sugestao.notas]
    for chave, valor in campos.items():
        st.session_state[chave] = valor
    st.session_state.pop("emp_casos", None)  # as edições antigas da tabela não valem mais
    st.session_state[NOTAS] = notas


def secao_padronizada(
    projeto: Mapping[str, Any] | None, padrao: ep.EntradaEmenda
) -> epz.GrupoDeEmendas | None:
    """No topo da página. Ligada, devolve o grupo (o perfil de coluna) que a página verifica, com
    os perfis, as combinações e as talas já nos campos."""
    st.subheader("Emenda padronizada", help=AJUDA["sec_padronizada"])
    ligada = st.toggle(
        "Mesma emenda em todas as emendas do modelo (tala padronizada por perfil de coluna)",
        key=PADRONIZADA,
        persist_state="session",
        help=AJUDA["padronizada"],
    )
    if not ligada:
        st.session_state.pop(APLICADA, None)
        st.caption("Desligada: uma emenda de cada vez — digitada ou trazida do modelo abaixo.")
        return None
    c = st.columns([2, 1])
    c[0].multiselect(
        "Estados-limite", list(comb.COMBINACOES_ULTIMAS), default=[comb.ELU_NORMAL],
        key="emp_estados", help=AJUDA["estados"],
    )  # fmt: skip
    if projeto and not robot.ativo(projeto):
        c[1].radio("Base no apoio", cdm.BASES, key="emp_base_modelo", help=AJUDA["base"])
    if not st.session_state.get("emp_estados"):
        st.caption("Escolha pelo menos um estado-limite.")
        return None
    emendas = emendas_do_projeto(projeto)
    if not emendas.montadas:
        st.warning(
            f"Sem emendas no modelo: {emendas.motivo}. Desligue a opção para informar a emenda "
            "à mão.",
            icon=":material/warning:",
        )
        return None
    for aviso in emendas.avisos:
        st.warning(aviso, icon=":material/warning:")
    fora = [f"{m.emenda.nome} ({m.motivo})" for m in emendas.montadas if m.entrada is None]
    if fora:
        st.info("Ficaram de fora: " + "; ".join(fora) + ".", icon=":material/info:")
    grupos = epz.agrupar(emendas.montadas)
    if not grupos:
        st.warning("Nenhuma emenda tem os perfis e os esforços.", icon=":material/warning:")
        return None
    por_chave = {g.chave: g for g in grupos}
    if st.session_state.get("emp_grupo") not in por_chave:
        st.session_state["emp_grupo"] = grupos[0].chave
    if len(grupos) > 1:
        st.radio(
            "Perfil da coluna (a tala padronizada é de um par de perfis)",
            list(por_chave),
            format_func=lambda k: por_chave[k].nome,
            horizontal=True,
            key="emp_grupo",
            help=AJUDA["grupo"],
        )
    grupo = por_chave[str(st.session_state["emp_grupo"])]
    st.dataframe(
        pd.DataFrame(
            [
                {
                    "Emenda": m.emenda.nome,
                    "Origem": m.emenda.origem,
                    "Combinações": len(m.entrada.casos),
                    "N máx. (kN)": max(x.N for x in m.entrada.casos),
                    "M_x máx. (kN·m)": max(abs(x.Mx) for x in m.entrada.casos),
                    "V máx. (kN)": max(abs(x.V) for x in m.entrada.casos),
                }
                for m in grupo.montadas
                if m.entrada is not None
            ]
        ),
        hide_index=True,
        width="stretch",
        column_config={
            k: st.column_config.NumberColumn(format="%.2f")
            for k in ("N máx. (kN)", "M_x máx. (kN·m)", "V máx. (kN)")
        },
    )
    pagina = _da_pagina(padrao)
    assinatura = (
        st.session_state[GUARDADAS][0], grupo.chave, pagina.diametro, pagina.grau,
        pagina.aco_talas, pagina.contato,
    )  # fmt: skip
    if st.button("Sugerir de novo as talas desta coluna", icon=":material/auto_fix_high:",
                 key="emp_resugerir", help=AJUDA["btn_resugerir"]):  # fmt: skip
        st.session_state.pop(APLICADA, None)
    if st.session_state.get(APLICADA) != assinatura:
        _aplicar_grupo(grupo, padrao, emendas.origem)
        st.session_state[APLICADA] = assinatura
    st.caption(
        f":material/check: {len(grupo.montadas)} emenda(s) {grupo.perfis} ({emendas.origem}): "
        "os perfis, o pilar e as combinações de todas já estão nos campos, e as talas foram "
        "sugeridas para esta coluna. Escolha o parafuso abaixo; as talas acompanham."
    )
    return grupo


def _tabela_das_emendas(verificadas: list[edm.EmendaVerificada]) -> None:
    st.dataframe(
        pd.DataFrame(edm.linhas_da_tabela(verificadas), columns=list(edm.COLUNAS)),
        hide_index=True,
        width="stretch",
        column_config={
            "Aproveitamento (%)": st.column_config.ProgressColumn(
                min_value=0.0, max_value=100.0, format="%.0f %%"
            ),
            **{c: st.column_config.NumberColumn(format="%.2f") for c in edm.COLUNAS if "(kN" in c},
        },
    )


def secao_emenda_a_emenda(
    grupo: epz.GrupoDeEmendas, entrada: ep.EntradaEmenda
) -> list[edm.EmendaVerificada]:
    st.subheader(f"Emenda a emenda ({grupo.perfis})", help=AJUDA["sec_emenda_a_emenda"])
    verificadas = epz.verificar_com(grupo, entrada)
    _tabela_das_emendas(verificadas)
    nao = [v.emenda.nome for v in verificadas if v.status == "NÃO OK"]
    sem = [f"{v.emenda.nome} ({v.motivo})" for v in verificadas if v.status == edm.STATUS_PENDENTE]
    if nao:
        st.error("Não atendem com esta tala: " + "; ".join(nao) + ".", icon=":material/error:")
    if sem:
        st.warning("Sem verificação: " + "; ".join(sem) + ".", icon=":material/warning:")
    if not nao and not sem:
        st.success(
            f"As {len(verificadas)} emendas atendem com esta tala.", icon=":material/check_circle:"
        )
    return verificadas


def secao_todas_as_emendas(projeto: Mapping[str, Any] | None, padrao: ep.EntradaEmenda) -> None:
    st.subheader("Todas as emendas do modelo", help=AJUDA["sec_todas"])
    if not projeto:
        st.caption("Sem projeto ativo.")
        return
    if not st.toggle("Verificar todas as emendas", key="emp_verificar_todas",
                     help=AJUDA["verificar_todas"]):  # fmt: skip
        st.caption(
            "Cada perfil de coluna com a sua tala padronizada, com o parafuso, os aços das talas "
            "e o tipo de emenda desta página. Estados-limite: " + ", ".join(_estados()) + "."
        )
        return
    emendas = emendas_do_projeto(projeto)
    if not emendas.montadas:
        st.caption(f"Sem emendas no modelo: {emendas.motivo}.")
        return
    for aviso in emendas.avisos:
        st.warning(aviso, icon=":material/warning:")
    feitos, pendentes = epz.verificar_todas(emendas, padrao)
    st.markdown("**Uma tala por perfil de coluna**")
    st.dataframe(
        pd.DataFrame(epz.linhas_dos_grupos(feitos), columns=list(epz.COLUNAS_DOS_GRUPOS)),
        hide_index=True,
        width="stretch",
        column_config={
            "Aproveitamento máx. (%)": st.column_config.ProgressColumn(
                min_value=0.0, max_value=100.0, format="%.0f %%"
            )
        },
    )
    verificadas = [v for g in feitos for v in g.verificadas] + pendentes
    st.markdown("**Emenda a emenda**")
    _tabela_das_emendas(verificadas)
    registro = edm.registro_das_emendas(verificadas, padrao, _estados())
    if emendas.origem == epz.ORIGEM_ROBOT:
        registro = ri.registrar(registro, ri.fonte(projeto))
    else:
        registro = mmod.com_origem_solidworks(
            registro, projeto, elemento="Emendas dos pilares do modelo"
        )
    botao_registrar_calculo(
        registro,
        key="registrar_emendas_do_modelo",
        rotulo="Registrar todas as emendas no projeto ativo",
        identificar_peca=False,
    )
