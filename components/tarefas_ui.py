"""As tarefas de um projeto: lista, Kanban, cronograma e equipe, e os indicadores de desempenho.

Tudo grava no projeto (``documento["tarefas"]``) pelos diálogos e callbacks de
``components.projeto_dialogos``; a confirmação só aparece depois que o banco aceitou.

No Kanban, a tarefa muda de coluna pela caixa "Situação" do cartão (arrastar e soltar não é
confiável no Streamlit). A chave de cada caixa leva o carimbo de atualização da tarefa: depois de
qualquer gravação a caixa nasce de novo com o valor do banco, sem mostrar um estado velho.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import date
from typing import Any

import pandas as pd
import streamlit as st

from components.carteira_ui import grafico_cronograma
from components.projeto_dialogos import (
    dialogo_excluir_tarefa,
    dialogo_tarefa,
    gravar_alteracao,
)
from components.workspace_ui import (
    PRIORIDADE,
    SITUACAO_TAREFA,
    data_curta,
    estado_vazio,
    selo,
    texto_progresso,
)
from core import planejamento as pl

MODOS_TAREFAS = ("Lista", "Kanban", "Cronograma", "Equipe")


def indicadores_de_desempenho(projeto: Mapping[str, Any]) -> None:
    """Progresso físico, consumo e desvio de horas e entregáveis, cada um com o seu método."""
    progresso = pl.progresso_fisico(projeto)
    horas = pl.horas_do_projeto(projeto)
    entregaveis = pl.entregaveis_do_projeto(projeto)
    with st.container(horizontal=True):
        st.metric(
            ":material/donut_large: Progresso físico",
            texto_progresso(progresso["valor"], progresso["metodo"]),
            border=True,
            help=f"Método: {progresso['metodo']}. {progresso['detalhe']}",
        )
        consumo = horas["consumo"]
        st.metric(
            ":material/hourglass_bottom: Consumo de horas",
            f"{consumo:.0f}%" if consumo is not None else "—",
            border=True,
            help=(
                "Horas realizadas / previstas"
                + (f" ({horas['fonte_previstas']})" if horas["fonte_previstas"] else "")
                + ". Não é avanço físico."
                if consumo is not None
                else "Informe horas previstas (no planejamento ou nas tarefas) e aponte horas "
                "realizadas nas tarefas."
            ),
        )
        desvio = horas["desvio"]
        st.metric(
            ":material/compare_arrows: Desvio de horas",
            f"{desvio:+.1f} h" if desvio is not None else "—",
            border=True,
            help="Realizadas − previstas. Positivo = acima do previsto.",
        )
        st.metric(
            ":material/inventory: Entregáveis concluídos",
            f"{entregaveis['concluidos']}/{entregaveis['total']}" if entregaveis["total"] else "—",
            border=True,
            help="Tarefas ligadas a um entregável (documento ou memorial) já concluídas.",
        )


def _mover(projeto_id: str, tarefa: Mapping[str, Any], chave: str) -> None:
    novo = st.session_state.get(chave)
    if not novo or novo == tarefa["status"]:
        return
    salvo = gravar_alteracao(
        projeto_id,
        lambda doc: pl.atualizar_tarefa(
            doc,
            tarefa["id"],
            {"status": novo},
            esperado_atualizado_em=tarefa["atualizado_em"],
        ),
        f"Tarefa '{tarefa['titulo']}' movida para {novo}",
        confirmacao=f"Tarefa movida para {novo}.",
    )
    if salvo is None:
        st.session_state[chave] = tarefa["status"]


def _abrir_dialogo(projeto_id: str, tarefa_id: str | None = None) -> None:
    st.session_state["_tarefa_em_edicao"] = (projeto_id, tarefa_id)


def _lista(projeto_id: str, tarefas: Sequence[Mapping[str, Any]], hoje: date) -> None:
    linhas = []
    for tarefa in tarefas:
        prazo = pl.situacao_da_tarefa(tarefa, hoje=hoje)
        linhas.append(
            {
                "id": tarefa["id"],
                "Tarefa": tarefa["titulo"],
                "Responsável": tarefa["responsavel"] or "—",
                "Prioridade": tarefa["prioridade"] or "—",
                "Situação": tarefa["status"],
                "Início": pl.data_ou_none(tarefa["inicio"]),
                "Prazo": pl.data_ou_none(tarefa["prazo"]),
                "Prazo (situação)": prazo["situacao"],
                "Horas prev. (h)": tarefa["horas_previstas"],
                "Horas real. (h)": tarefa["horas_realizadas"],
                "Peso": tarefa["peso"],
                "Entregável": "sim" if tarefa["entregavel_id"] else "",
            }
        )
    tabela = pd.DataFrame(linhas)
    evento = st.dataframe(
        tabela,
        hide_index=True,
        width="stretch",
        key=f"tarefas_tabela_{projeto_id}",
        on_select="rerun",
        selection_mode="single-row",
        column_config={
            "id": None,
            "Tarefa": st.column_config.TextColumn(width="large"),
            "Início": st.column_config.DateColumn(format="DD/MM/YYYY"),
            "Prazo": st.column_config.DateColumn(format="DD/MM/YYYY"),
            "Horas prev. (h)": st.column_config.NumberColumn(format="%.1f"),
            "Horas real. (h)": st.column_config.NumberColumn(format="%.1f"),
        },
    )
    selecionadas = list(getattr(getattr(evento, "selection", None), "rows", []) or [])
    if selecionadas and selecionadas[0] < len(tarefas):
        tarefa = tarefas[selecionadas[0]]
        with st.container(border=True, horizontal=True, vertical_alignment="center"):
            st.markdown(f"**{tarefa['titulo']}**")
            st.button(
                "Editar",
                icon=":material/edit:",
                key=f"tarefa_editar_{tarefa['id']}",
                on_click=_abrir_dialogo,
                args=(projeto_id, tarefa["id"]),
            )
            if st.button("Excluir", icon=":material/delete:", key=f"tarefa_excluir_{tarefa['id']}"):
                dialogo_excluir_tarefa(projeto_id, tarefa["id"], tarefa["titulo"])
    else:
        st.caption("Selecione uma linha para editar ou excluir a tarefa.")


def _kanban(projeto_id: str, tarefas: Sequence[Mapping[str, Any]], hoje: date) -> None:
    colunas = st.columns(len(pl.STATUS_TAREFA))
    for coluna, situacao in zip(colunas, pl.STATUS_TAREFA, strict=True):
        cor, icone = SITUACAO_TAREFA[situacao]
        cartoes = [t for t in tarefas if t["status"] == situacao]
        with coluna:
            selo(f"{situacao} · {len(cartoes)}", cor, icone)
            for tarefa in cartoes:
                with st.container(border=True, gap="small"):
                    st.markdown(f"**{tarefa['titulo']}**")
                    detalhes = [tarefa["responsavel"] or ":orange[sem responsável]"]
                    prazo = pl.situacao_da_tarefa(tarefa, hoje=hoje)
                    if prazo["prazo"]:
                        texto = data_curta(prazo["prazo"])
                        detalhes.append(
                            f":red[{texto} · vencido]"
                            if prazo["situacao"] == pl.PRAZO_VENCIDO
                            else texto
                        )
                    st.caption(" · ".join(detalhes))
                    if tarefa["prioridade"]:
                        cor_p, icone_p = PRIORIDADE[tarefa["prioridade"]]
                        selo(tarefa["prioridade"], cor_p, icone_p)
                    chave = f"kanban_{projeto_id}_{tarefa['id']}_{tarefa['atualizado_em']}"
                    st.selectbox(
                        "Situação",
                        pl.STATUS_TAREFA,
                        index=pl.STATUS_TAREFA.index(tarefa["status"]),
                        key=chave,
                        on_change=_mover,
                        args=(projeto_id, tarefa, chave),
                        label_visibility="collapsed",
                        help="Mude a situação para mover a tarefa de coluna (grava na hora).",
                    )
                    st.button(
                        "Editar",
                        icon=":material/edit:",
                        type="tertiary",
                        key=f"kanban_editar_{tarefa['id']}",
                        on_click=_abrir_dialogo,
                        args=(projeto_id, tarefa["id"]),
                    )


def _cronograma(tarefas: Sequence[Mapping[str, Any]], hoje: date) -> None:
    com_datas = [t for t in tarefas if t["inicio"] and t["prazo"]]
    sem_datas = [t for t in tarefas if not (t["inicio"] and t["prazo"])]
    if com_datas:
        dados = pd.DataFrame(
            [
                {
                    "Item": t["titulo"][:60],
                    "Início": pd.Timestamp(pl.data_ou_none(t["inicio"])),
                    "Fim": pd.Timestamp(pl.data_ou_none(t["prazo"])),
                    "Situação": (
                        "Encerrado"
                        if t["status"] == pl.CONCLUIDA
                        else ("Vencido" if pl.tarefa_atrasada(t, hoje=hoje) else "No prazo")
                    ),
                    "Marco": bool(t["marco"]),
                }
                for t in com_datas
            ]
        )
        st.altair_chart(grafico_cronograma(dados, titulo_y=None, hoje=hoje), width="stretch")
        st.caption("Losango: marco. Linha tracejada: hoje.")
    else:
        st.info(
            "Nenhuma tarefa tem início e prazo. Edite as tarefas para planejar as datas.",
            icon=":material/event_busy:",
        )
    if sem_datas:
        st.caption(
            f"{len(sem_datas)} tarefa(s) sem início e prazo ficam fora do cronograma: "
            + ", ".join(t["titulo"] for t in sem_datas[:8])
            + ("…" if len(sem_datas) > 8 else "")
            + ". O programa não inventa datas."
        )


def _equipe(tarefas: Sequence[Mapping[str, Any]], hoje: date) -> None:
    com_prazo = [
        {**t, "prazo_situacao": pl.situacao_da_tarefa(t, hoje=hoje)["situacao"]} for t in tarefas
    ]
    pessoas = pl.distribuicao_da_equipe(com_prazo)
    st.dataframe(
        pd.DataFrame(
            [
                {
                    "Responsável": p["responsavel"],
                    "Tarefas": p["tarefas"],
                    "Abertas": p["abertas"],
                    "Atrasadas": p["atrasadas"],
                    "Horas previstas (h)": round(p["horas_previstas"], 1),
                    "Horas realizadas (h)": round(p["horas_realizadas"], 1),
                }
                for p in pessoas
            ]
        ),
        hide_index=True,
        width="stretch",
    )
    sem = next((p for p in pessoas if p["responsavel"] == "Sem responsável"), None)
    if sem and sem["abertas"]:
        st.warning(
            f"{sem['abertas']} tarefa(s) aberta(s) sem responsável.", icon=":material/person_off:"
        )
    st.caption(
        "A capacidade de cada pessoa não é cadastrada: a sobrecarga não é avaliada pelo programa."
    )


def renderizar_tarefas(projeto: Mapping[str, Any]) -> None:
    """A aba Tarefas do projeto."""
    projeto_id = str(projeto["id"])
    hoje = date.today()
    pendente = st.session_state.pop("_tarefa_em_edicao", None)
    if pendente and pendente[0] == projeto_id:
        dialogo_tarefa(projeto_id, pendente[1])
    tarefas = pl.tarefas_do_projeto(projeto)
    with st.container(horizontal=True, vertical_alignment="center"):
        modo = st.segmented_control(
            "Visualização das tarefas",
            MODOS_TAREFAS,
            default=MODOS_TAREFAS[0],
            required=True,
            key=f"tarefas_modo_{projeto_id}",
            label_visibility="collapsed",
        )
        st.button(
            "Nova tarefa",
            icon=":material/add_task:",
            key=f"tarefa_nova_{projeto_id}",
            on_click=_abrir_dialogo,
            args=(projeto_id, None),
        )
    if not tarefas:
        estado_vazio(
            "Nenhuma tarefa planejada",
            "Cadastre as atividades com responsável, prazo, horas e peso: o progresso físico, o "
            "consumo de horas, o cronograma e a agenda da Visão geral passam a usar esses dados.",
        )
        return
    atrasadas = [t for t in tarefas if pl.tarefa_atrasada(t, hoje=hoje)]
    if atrasadas:
        st.warning(
            f"{len(atrasadas)} tarefa(s) com prazo vencido: "
            + ", ".join(t["titulo"] for t in atrasadas[:5])
            + ("…" if len(atrasadas) > 5 else "")
            + ".",
            icon=":material/schedule:",
        )
    if modo == "Kanban":
        _kanban(projeto_id, tarefas, hoje)
    elif modo == "Cronograma":
        _cronograma(tarefas, hoje)
    elif modo == "Equipe":
        _equipe(tarefas, hoje)
    else:
        _lista(projeto_id, tarefas, hoje)
