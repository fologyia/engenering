"""Visão geral: a estação de trabalho — o que precisa ser feito agora.

Indicadores da carteira (cada um leva à lista filtrada na Gestão de projetos), projetos em
andamento por prioridade e prazo, a agenda da pessoa, as ferramentas favoritas e o trabalho para
retomar. Tudo vem do banco de projetos; onde não há dado, a página diz o que falta em vez de
mostrar número inventado.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import altair as alt
import pandas as pd
import streamlit as st

from components.project_tools import sincronizar_projeto_ativo
from components.projeto_dialogos import dialogo_novo_projeto, mostrar_aviso_de_gravacao
from components.robustez import secao_protegida
from components.workspace_ui import (
    PAGINA_GESTAO,
    PRIORIDADE,
    abrir_projeto,
    cabecalho_workspace,
    dados_da_carteira,
    data_curta,
    estado_vazio,
    selo,
    selo_situacao,
    texto_progresso,
)
from core import armazenamento
from core import navegacao as nv
from core import planejamento as pl
from core import preferencias_menu as pm

projeto_ativo = sincronizar_projeto_ativo()
mostrar_aviso_de_gravacao()
dados = dados_da_carteira()
linhas = dados["linhas"]
cabecalho_workspace(
    "Visão geral",
    "Seu ambiente de trabalho de engenharia.",
    chave="inicio",
    acao=("Novo projeto", ":material/add:", dialogo_novo_projeto),
    notificacoes=dados["notificacoes"],
)
kpi = pl.indicadores_da_carteira(linhas)


def _indicador(
    rotulo: str,
    valor: int,
    ajuda: str,
    consulta: Mapping[str, str] | None,
    destino: str,
    *,
    acao: str = "Ver a lista",
) -> None:
    with st.container(border=True, gap="small"):
        st.metric(rotulo, f"{valor:02d}", help=ajuda)
        st.page_link(
            destino,
            label=acao,
            icon=":material/arrow_forward:",
            query_params=dict(consulta) if consulta else None,
        )


# ------------------------------------------------------------ Indicadores
with secao_protegida("indicadores"), st.container(horizontal=True):
    _indicador(
        ":blue[:material/play_circle:] Projetos ativos",
        kpi["ativos"],
        "Projetos em elaboração ou em verificação (suspensos, emitidos e arquivados não entram).",
        {"recorte": pl.RECORTE_ATIVOS},
        PAGINA_GESTAO,
    )
    _indicador(
        ":orange[:material/rate_review:] Em verificação",
        kpi["em_verificacao"],
        "Projetos na situação Em verificação, aguardando o verificador.",
        {"situacao": "Em verificação"},
        PAGINA_GESTAO,
    )
    _indicador(
        ":red[:material/priority_high:] Pendências críticas",
        kpi["pendencias_criticas"],
        "Nos projetos em andamento: cálculos que não atendem ou estão desatualizados, itens do "
        "checklist vencidos e tarefas atrasadas.",
        {"recorte": pl.RECORTE_PENDENCIAS},
        PAGINA_GESTAO,
    )
    _indicador(
        ":green[:material/description:] Memoriais gerados",
        kpi["emissoes"],
        "Memoriais de cálculo gerados e gravados no histórico de emissões dos projetos.",
        None,
        "app_pages/central_relatorios.py",
        acao="Abrir o memorial",
    )


# ------------------------------------------------------------ Projetos e agenda
def _projetos_em_andamento(linhas: list[Mapping[str, Any]]) -> None:
    andamento = pl.ordenar_por_prioridade_e_prazo(
        linha for linha in linhas if linha["status"] in pl.SITUACOES_ABERTAS
    )
    st.markdown("**Projetos em andamento**")
    if not andamento:
        estado_vazio(
            "Nenhum projeto em andamento",
            "Crie um projeto com Novo projeto ou reabra um projeto na carteira.",
            pagina=PAGINA_GESTAO,
            rotulo="Abrir a carteira",
            icone=":material/folder_managed:",
        )
        return
    for linha in andamento[:6]:
        with st.container(horizontal=True, vertical_alignment="center"):
            with st.container(gap=None):
                st.markdown(f"**{linha['codigo']}** · {linha['nome']}")
                detalhes = []
                if linha["prazo_data"]:
                    prazo = data_curta(linha["prazo_data"])
                    detalhes.append(
                        f":red[prazo {prazo} · atrasado]" if linha["atrasado"] else f"prazo {prazo}"
                    )
                else:
                    detalhes.append("sem prazo")
                if linha["responsavel"]:
                    detalhes.append(linha["responsavel"])
                st.caption(" · ".join(detalhes))
            selo_situacao(linha["status"])
            with st.container(width=160, gap=None):
                if linha["progresso"] is not None:
                    st.progress(
                        min(1.0, linha["progresso"] / 100),
                        text=texto_progresso(linha["progresso"], linha["progresso_metodo"]),
                    )
                else:
                    st.caption("Progresso não definido")
            st.button(
                "Abrir",
                icon=":material/arrow_forward:",
                type="tertiary",
                key=f"inicio_abrir_{linha['id']}",
                on_click=abrir_projeto,
                args=(linha["id"],),
            )
    if len(andamento) > 6:
        st.page_link(
            PAGINA_GESTAO,
            label=f"Ver os {len(andamento)} projetos em andamento",
            icon=":material/arrow_forward:",
            query_params={"recorte": pl.RECORTE_ATIVOS},
        )


def _agenda(tarefas: list[Mapping[str, Any]], linhas: list[Mapping[str, Any]]) -> None:
    abertos = {linha["id"] for linha in linhas if linha["status"] in pl.SITUACOES_ABERTAS}
    nome = pm.nome_do_usuario()
    minhas = pl.agenda(
        [t for t in tarefas if t["projeto_id"] in abertos], responsavel=nome, limite=6
    )
    st.markdown("**Minha agenda**")
    if not nome:
        st.caption(
            "Mostrando as tarefas abertas de todos. Escreva seu nome no perfil (alto da página) "
            "para ver só as suas."
        )
    if not minhas:
        st.caption(
            "Nenhuma tarefa aberta"
            + (f" com {nome} como responsável." if nome else " nos projetos em andamento.")
            + " As tarefas são cadastradas no projeto (Gestão de projetos → Tarefas)."
        )
        return
    for tarefa in minhas:
        with st.container(horizontal=True, vertical_alignment="center"):
            with st.container(gap=None):
                st.markdown(f"**{tarefa['titulo']}**")
                partes = [tarefa["projeto"].split(" · ")[0]]
                if tarefa["prazo_data"]:
                    prazo = data_curta(tarefa["prazo_data"])
                    situacao = tarefa["prazo_situacao"]
                    if situacao == pl.PRAZO_VENCIDO:
                        partes.append(f":red[vencida em {prazo}]")
                    elif situacao in (pl.PRAZO_HOJE, pl.PRAZO_PROXIMO):
                        partes.append(f":orange[vence {prazo}]")
                    else:
                        partes.append(f"prazo {prazo}")
                partes.append(tarefa["status"])
                st.caption(" · ".join(partes))
            if tarefa["prioridade"]:
                cor, icone = PRIORIDADE[tarefa["prioridade"]]
                selo(tarefa["prioridade"], cor, icone)
            st.button(
                "Abrir",
                type="tertiary",
                icon=":material/arrow_forward:",
                key=f"inicio_tarefa_{tarefa['projeto_id']}_{tarefa['id']}",
                on_click=abrir_projeto,
                args=(tarefa["projeto_id"],),
                kwargs={"aba": "tarefas"},
            )


with secao_protegida("projetos e agenda"):
    esquerda, direita = st.columns([3, 2])
    with esquerda, st.container(border=True, height="stretch"):
        _projetos_em_andamento(linhas)
    with direita, st.container(border=True, height="stretch"):
        _agenda(dados["tarefas"], linhas)


# ------------------------------------------------------------ Favoritos
def _ferramentas() -> dict[str, nv.ItemMenu]:
    return {
        item.pagina: item
        for grupo in (
            *nv.disciplinas(),
            *nv.grupos_da_area(nv.AREA_DOCUMENTOS),
            *nv.grupos_da_area(nv.AREA_BIBLIOTECA),
        )
        for item in grupo.itens
    }


def _salvar_favoritos() -> None:
    pm.definir_fixados(list(st.session_state.get("inicio_favoritos") or []))


with secao_protegida("favoritos"):
    ferramentas = _ferramentas()
    favoritos = [ferramentas[p] for p in pm.fixados() if p in ferramentas]
    with st.container(horizontal=True, vertical_alignment="center"):
        st.markdown("**Ferramentas favoritas**")
        with st.popover("Editar favoritos", icon=":material/edit:", key="inicio_editar_favoritos"):
            st.multiselect(
                "Ferramentas no alto do menu e nesta página",
                list(ferramentas),
                default=[item.pagina for item in favoritos],
                format_func=lambda pagina: ferramentas[pagina].titulo,
                key="inicio_favoritos",
                on_change=_salvar_favoritos,
                help="Também dá para favoritar pelo botão no fim do menu de cada página.",
            )
    if favoritos:
        for inicio in range(0, len(favoritos), 4):
            colunas = st.columns(4)
            for coluna, item in zip(colunas, favoritos[inicio : inicio + 4], strict=False):
                grupo = nv.grupo_da_pagina(item.pagina)
                with coluna, st.container(border=True, gap=None):
                    st.page_link(item.pagina, label=item.titulo, icon=item.icone, width="stretch")
                    st.caption(grupo.nome if grupo else "")
    else:
        st.caption(
            "Nenhuma ferramenta favorita. Use Editar favoritos ou o botão Favoritar esta página "
            "no fim do menu de qualquer ferramenta."
        )


# ------------------------------------------------------------ Retomar trabalho
with secao_protegida("retomar"):
    st.markdown("**Retomar o trabalho**")
    recentes = [
        item
        for item in (nv.item_da_pagina(p) for p in pm.recentes())
        if item is not None and item.pagina in ferramentas
    ][:4]
    with st.container(horizontal=True):
        if projeto_ativo:
            st.page_link(
                PAGINA_GESTAO,
                label=f"Projeto {projeto_ativo['codigo']} · {projeto_ativo['nome']}",
                icon=":material/folder_open:",
                query_params={"vista": "Projeto"},
            )
        for item in recentes:
            st.page_link(item.pagina, label=item.titulo, icon=item.icone)
    if not projeto_ativo and not recentes:
        st.caption("Os projetos e as ferramentas abertas por último aparecem aqui.")

    tarefas_com_horas = [
        t for t in dados["tarefas"] if t["horas_realizadas"] and t["horas_realizadas"] > 0
    ]
    if tarefas_com_horas:
        horas = (
            pd.DataFrame(
                [
                    {
                        "Atividade": f"{t['titulo']} ({t['projeto'].split(' · ')[0]})"[:60],
                        "Horas": t["horas_realizadas"],
                    }
                    for t in tarefas_com_horas
                ]
            )
            .groupby("Atividade", as_index=False)["Horas"]
            .sum()
            .sort_values("Horas", ascending=False)
            .head(8)
        )
        with st.container(border=True):
            st.markdown("**Horas apontadas por atividade**")
            st.altair_chart(
                alt.Chart(horas)
                .mark_bar(cornerRadiusEnd=3)
                .encode(
                    x=alt.X("Horas:Q", title="Horas realizadas (h)"),
                    y=alt.Y("Atividade:N", title=None, sort="-x"),
                    tooltip=["Atividade:N", alt.Tooltip("Horas:Q", format=".1f")],
                )
                .properties(height=max(90, 26 * len(horas))),
                width="stretch",
            )
            st.caption("Soma das horas realizadas apontadas nas tarefas (as maiores 8).")

st.caption(armazenamento.frase_de_persistencia())
st.caption(
    ":material/engineering: Ferramenta de cálculo e conferência. O projeto e a responsabilidade "
    "técnica continuam do engenheiro habilitado; casos fora do escopo de cada página estão "
    "indicados nela e no memorial."
)
