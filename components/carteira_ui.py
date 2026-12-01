"""A carteira de projetos da Gestão de projetos: indicadores, filtros e quatro modos de ver.

Lista, Kanban, Cronograma e Minha equipe partem das **mesmas linhas filtradas**
(``planejamento.filtrar_carteira``): o filtro escolhido vale para todos os modos, e criar ou editar
um projeto em qualquer lugar muda todos eles, porque todos leem o banco (via
``workspace_ui.dados_da_carteira``).

Os filtros ficam ligados à URL (``bind="query-params"``): um atalho da Visão geral abre a lista já
filtrada, e o endereço copiado reabre a mesma visão.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import date
from typing import Any

import altair as alt
import pandas as pd
import streamlit as st

from components.projeto_dialogos import dialogo_arquivar
from components.workspace_ui import (
    SITUACAO_PROJETO,
    abrir_projeto,
    dados_da_carteira,
    data_curta,
    estado_vazio,
    selo,
    selo_situacao,
    texto_progresso,
)
from core import planejamento as pl
from core.project_portfolio import vencimentos_da_carteira
from core.project_store import ProjetoPersistenciaErro, arquivar_projeto
from core.project_workflow import ARQUIVADO, SITUACOES

MODOS = ("Lista", "Kanban", "Cronograma", "Minha equipe")
_FILTROS = ("busca", "disciplina", "responsavel", "situacao", "prioridade", "recorte")
SEM_PRIORIDADE = "Sem prioridade"


def _limpar_filtros() -> None:
    for chave in _FILTROS:
        st.session_state.pop(chave, None)
    st.session_state["busca"] = ""
    for chave in ("disciplina", "responsavel", "situacao", "prioridade"):
        st.session_state[chave] = []
    st.session_state["recorte"] = pl.RECORTE_TODOS


def _opcoes(linhas: Sequence[Mapping[str, Any]], campo: str) -> list[str]:
    return sorted({str(linha[campo]) for linha in linhas if linha.get(campo)})


def _indicadores(linhas: Sequence[Mapping[str, Any]], total_banco: int) -> None:
    kpi = pl.indicadores_da_carteira(linhas)
    with st.container(horizontal=True):
        st.metric(
            ":material/folder_copy: Total de projetos",
            kpi["total"],
            border=True,
            help=f"Projetos do filtro atual ({total_banco} na carteira). Arquivados só entram "
            "com a opção ligada. Tarefas não entram na contagem.",
        )
        st.metric(
            ":blue[:material/play_circle:] Em execução",
            kpi["em_execucao"],
            border=True,
            help="Em elaboração ou em verificação.",
        )
        st.metric(
            ":red[:material/schedule:] Atrasados",
            kpi["atrasados"],
            border=True,
            help="Prazo do planejamento anterior a hoje, com o projeto ainda aberto (nem emitido, "
            "nem arquivado). Sem prazo informado o projeto não conta como atrasado.",
        )
        st.metric(
            ":green[:material/task_alt:] Concluídos",
            kpi["concluidos"],
            border=True,
            help="Situação Emitido (memorial liberado na revisão atual).",
        )


def _filtros(linhas: Sequence[Mapping[str, Any]], linha1: Any, linha2: Any) -> dict[str, Any]:
    with linha1:
        busca = st.text_input(
            "Buscar projeto",
            key="busca",
            bind="query-params",
            placeholder="Código, nome, cliente, área, TAG, responsável…",
            width=320,
        )
        disciplinas = st.multiselect(
            "Disciplina",
            _opcoes(linhas, "disciplina"),
            key="disciplina",
            bind="query-params",
            placeholder="Todas",
        )
        responsaveis = st.multiselect(
            "Responsável",
            _opcoes(linhas, "responsavel"),
            key="responsavel",
            bind="query-params",
            placeholder="Todos",
        )
        situacoes = st.multiselect(
            "Situação",
            [
                s
                for s in SITUACOES
                if s != ARQUIVADO or any(l["status"] == ARQUIVADO for l in linhas)
            ],
            key="situacao",
            bind="query-params",
            placeholder="Todas",
        )
    with linha2:
        prioridades = st.multiselect(
            "Prioridade",
            [*pl.PRIORIDADES, SEM_PRIORIDADE],
            key="prioridade",
            bind="query-params",
            placeholder="Todas",
        )
        recorte = st.selectbox(
            "Período e pendências",
            pl.RECORTES,
            key="recorte",
            bind="query-params",
            help="Atrasados e prazos vêm do planejamento de cada projeto; pendência crítica = "
            "cálculo não atendido ou desatualizado, prazo vencido no checklist ou tarefa atrasada.",
        )
    filtros: dict[str, Any] = {
        "busca": busca or "",
        "disciplinas": disciplinas,
        "responsaveis": responsaveis,
        "situacoes": situacoes,
        "prioridades": prioridades,
        "recorte": recorte or pl.RECORTE_TODOS,
    }
    ativos = [
        rotulo
        for rotulo, ligado in (
            (f'busca "{filtros["busca"]}"', bool(filtros["busca"].strip())),
            ("disciplina: " + ", ".join(disciplinas), bool(disciplinas)),
            ("responsável: " + ", ".join(responsaveis), bool(responsaveis)),
            ("situação: " + ", ".join(situacoes), bool(situacoes)),
            ("prioridade: " + ", ".join(prioridades), bool(prioridades)),
            (f"recorte: {filtros['recorte']}", filtros["recorte"] != pl.RECORTE_TODOS),
        )
        if ligado
    ]
    if ativos:
        with st.container(horizontal=True, vertical_alignment="center"):
            st.caption(":material/filter_alt: Filtros ativos — " + " · ".join(ativos))
            st.button(
                "Limpar filtros",
                icon=":material/filter_alt_off:",
                type="tertiary",
                on_click=_limpar_filtros,
                key="gp_limpar_filtros",
            )
    return filtros


def _aplicar(linhas: Sequence[Mapping[str, Any]], filtros: Mapping[str, Any]) -> list[dict]:
    return pl.ordenar_por_prioridade_e_prazo(
        pl.filtrar_carteira(
            linhas,
            busca=filtros["busca"],
            disciplinas=filtros["disciplinas"],
            responsaveis=filtros["responsaveis"],
            situacoes=filtros["situacoes"],
            prioridades=filtros["prioridades"],
            recorte=filtros["recorte"],
        )
    )


def _tabela(linhas: Sequence[Mapping[str, Any]], ativo_id: str) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "id": linha["id"],
                "Ativo": linha["id"] == ativo_id,
                "Código": linha["codigo"],
                "Projeto": linha["nome"],
                "Cliente / área": " · ".join(p for p in (linha["cliente"], linha["area"]) if p)
                or "—",
                "Disciplina": linha["disciplina"] or "—",
                "Responsável": linha["responsavel"] or "—",
                "Situação": linha["status"],
                "Prioridade": linha["prioridade"] or "—",
                "Prazo": linha["prazo_data"],
                "Atrasado": bool(linha["atrasado"]),
                "Progresso": (linha["progresso"] / 100) if linha["progresso"] is not None else None,
                "Método": linha["progresso_metodo"],
                "Rev.": f"{linha['revisao']:02d}",
                "Pendências críticas": linha["pendencias_criticas"],
                "Bloqueios": linha["bloqueios"],
                "Tarefas abertas": linha["tarefas_abertas"],
            }
            for linha in linhas
        ]
    )


def _lista(linhas: Sequence[Mapping[str, Any]], ativo_id: str, hoje: date) -> None:
    tabela = _tabela(linhas, ativo_id)
    evento = st.dataframe(
        tabela,
        hide_index=True,
        width="stretch",
        key="gp_tabela",
        on_select="rerun",
        selection_mode="single-row",
        column_config={
            "id": None,
            "Ativo": st.column_config.CheckboxColumn("Ativo", width="small"),
            "Projeto": st.column_config.TextColumn(width="large"),
            "Prazo": st.column_config.DateColumn(format="DD/MM/YYYY"),
            "Atrasado": st.column_config.CheckboxColumn(
                "Atrasado", help="Prazo vencido com o projeto aberto."
            ),
            "Progresso": st.column_config.ProgressColumn(
                "Progresso físico",
                min_value=0.0,
                max_value=1.0,
                format="percent",
                help="Pelo método da coluna Método; vazio = não definido.",
            ),
        },
    )
    selecionadas = list(getattr(getattr(evento, "selection", None), "rows", []) or [])
    if selecionadas:
        linha = linhas[selecionadas[0]]
        with st.container(border=True, horizontal=True, vertical_alignment="center"):
            st.markdown(f"**{linha['codigo']} · {linha['nome']}**")
            selo_situacao(linha["status"])
            st.button(
                "Abrir projeto",
                icon=":material/folder_open:",
                key="gp_abrir_selecionado",
                on_click=abrir_projeto,
                args=(linha["id"],),
            )
            if linha["status"] == ARQUIVADO:
                if st.button("Reabrir", icon=":material/unarchive:", key="gp_reabrir"):
                    try:
                        arquivar_projeto(linha["id"], arquivado=False)
                    except ProjetoPersistenciaErro as erro:
                        st.error(f"Nada foi gravado: {erro}")
                    else:
                        st.rerun()
            elif st.button("Arquivar", icon=":material/inventory_2:", key="gp_arquivar"):
                dialogo_arquivar(linha["id"], f"{linha['codigo']} · {linha['nome']}")
    else:
        st.caption("Selecione uma linha para abrir, arquivar ou reabrir o projeto.")
    st.download_button(
        "Exportar a lista (CSV)",
        data=tabela.drop(columns=["id"]).to_csv(index=False).encode("utf-8-sig"),
        file_name=f"carteira_{hoje.isoformat()}.csv",
        mime="text/csv",
        icon=":material/download:",
        key="gp_exportar_csv",
    )
    _atencao(linhas)


def _atencao(linhas: Sequence[Mapping[str, Any]]) -> None:
    urgentes = [
        linha
        for linha in linhas
        if linha["bloqueios"]
        or linha["checklist_vencidos"]
        or linha["registros_desatualizados"]
        or linha["registros_nao_atendem"]
        or linha["atrasado"]
        or linha["tarefas_atrasadas"]
    ]
    if not urgentes:
        return
    with st.container(border=True):
        st.markdown(":material/priority_high: **Atenção imediata**")
        for linha in urgentes:
            motivos = []
            if linha["registros_nao_atendem"]:
                motivos.append(f"{linha['registros_nao_atendem']} resultado(s) não atende(m)")
            if linha["registros_desatualizados"]:
                motivos.append(f"{linha['registros_desatualizados']} cálculo(s) desatualizado(s)")
            if linha["atrasado"]:
                motivos.append("prazo do projeto vencido")
            if linha["tarefas_atrasadas"]:
                motivos.append(f"{linha['tarefas_atrasadas']} tarefa(s) atrasada(s)")
            if linha["checklist_vencidos"]:
                motivos.append(f"{linha['checklist_vencidos']} prazo(s) vencido(s) no checklist")
            if linha["bloqueios"]:
                motivos.append(f"{linha['bloqueios']} bloqueio(s) na validação")
            st.markdown(
                f"- **{linha['codigo']} · {linha['nome']}** ({linha['status']}): "
                + "; ".join(motivos)
                + "."
            )
        vencimentos = vencimentos_da_carteira(urgentes)
        if vencimentos:
            st.caption("Checklist: itens vencidos e da semana")
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "Projeto": v["projeto"],
                            "Item": v["item"],
                            "Responsável": v["responsavel"] or "—",
                            "Prazo": v["prazo_texto"],
                            "Dias": v["dias"],
                            "Situação": v["situacao"],
                            "Crítico": v["critico"],
                        }
                        for v in vencimentos
                    ]
                ),
                hide_index=True,
                width="stretch",
            )


def _kanban(linhas: Sequence[Mapping[str, Any]]) -> None:
    situacoes = [s for s in SITUACOES if s != ARQUIVADO or any(l["status"] == s for l in linhas)]
    st.caption(
        "Projetos por situação. A situação muda pelo fluxo com portões (aba Revisões do projeto), "
        "que confere bloqueios, verificador e aprovador antes de deixar avançar."
    )
    colunas = st.columns(len(situacoes))
    for coluna, situacao in zip(colunas, situacoes, strict=True):
        cor, icone = SITUACAO_PROJETO.get(situacao, ("gray", ":material/help:"))
        cartoes = [linha for linha in linhas if linha["status"] == situacao]
        with coluna:
            selo(f"{situacao} · {len(cartoes)}", cor, icone)
            if not cartoes:
                st.caption("Nenhum projeto.")
            for linha in cartoes:
                with st.container(border=True, gap="small"):
                    st.markdown(f"**{linha['codigo']}**  \n:small[{linha['nome']}]")
                    detalhes = []
                    if linha["responsavel"]:
                        detalhes.append(linha["responsavel"])
                    if linha["prazo_data"]:
                        prazo = data_curta(linha["prazo_data"])
                        detalhes.append(f":red[{prazo} · atrasado]" if linha["atrasado"] else prazo)
                    if detalhes:
                        st.caption(" · ".join(detalhes))
                    if linha["progresso"] is not None:
                        st.progress(
                            min(1.0, linha["progresso"] / 100),
                            text=texto_progresso(linha["progresso"], linha["progresso_metodo"]),
                        )
                    st.button(
                        "Abrir",
                        icon=":material/arrow_forward:",
                        type="tertiary",
                        key=f"gp_kanban_abrir_{linha['id']}",
                        on_click=abrir_projeto,
                        args=(linha["id"],),
                    )


def grafico_cronograma(
    dados: pd.DataFrame, *, titulo_y: str | None, hoje: date, altura_linha: int = 28
) -> alt.LayerChart:
    """Barras início → fim; vermelho = vencido, azul = no prazo, verde = encerrado; linha de hoje.

    ``dados`` precisa das colunas Item, Início, Fim, Situação e Marco.
    """
    cores = alt.Scale(
        domain=["Vencido", "No prazo", "Encerrado"],
        range=["#DC2626", "#2563EB", "#16A34A"],
    )
    base = alt.Chart(dados)
    eixo_y = alt.Y(
        "Item:N",
        title=titulo_y,
        sort=None,
        scale=alt.Scale(paddingInner=0.35),
        axis=alt.Axis(labelLimit=280),
    )
    barras = base.mark_bar(cornerRadius=3).encode(
        x=alt.X("Início:T", title=None, axis=alt.Axis(format="%d/%m/%y")),
        x2="Fim:T",
        y=eixo_y,
        color=alt.Color("Situação:N", scale=cores, legend=alt.Legend(orient="top", title=None)),
        tooltip=[
            alt.Tooltip("Item:N"),
            alt.Tooltip("Início:T", format="%d/%m/%Y"),
            alt.Tooltip("Fim:T", title="Prazo", format="%d/%m/%Y"),
            alt.Tooltip("Situação:N"),
        ],
    )
    marcos = (
        base.transform_filter(alt.datum.Marco)
        .mark_point(shape="diamond", size=140, filled=True, color="#0F172A")
        .encode(x="Fim:T", y=eixo_y)
    )
    regua = (
        alt.Chart(pd.DataFrame({"Hoje": [pd.Timestamp(hoje)]}))
        .mark_rule(color="#D97706", strokeDash=[4, 3])
        .encode(x="Hoje:T")
    )
    # Altura por linha (e não do gráfico inteiro): cada item ganha a sua faixa, sem sobrepor.
    return (barras + marcos + regua).properties(height=alt.Step(altura_linha))


def _cronograma(linhas: Sequence[Mapping[str, Any]], hoje: date) -> None:
    com_datas = [linha for linha in linhas if linha["inicio_data"] and linha["prazo_data"]]
    sem_datas = [linha for linha in linhas if not (linha["inicio_data"] and linha["prazo_data"])]
    if com_datas:
        dados = pd.DataFrame(
            [
                {
                    "Item": f"{linha['codigo']} · {linha['nome']}"[:60],
                    "Início": pd.Timestamp(linha["inicio_data"]),
                    "Fim": pd.Timestamp(linha["prazo_data"]),
                    "Situação": (
                        "Vencido"
                        if linha["atrasado"]
                        else (
                            "Encerrado"
                            if linha["status"] not in pl.SITUACOES_ABERTAS
                            else "No prazo"
                        )
                    ),
                    "Marco": False,
                }
                for linha in com_datas
            ]
        )
        st.altair_chart(grafico_cronograma(dados, titulo_y=None, hoje=hoje), width="stretch")
        st.caption("Linha tracejada: hoje. Barras do início ao prazo informados no planejamento.")
    else:
        st.info(
            "Nenhum projeto do filtro tem início e prazo no planejamento. Abra o projeto e use "
            "**Editar planejamento** para informar as datas.",
            icon=":material/event_busy:",
        )
    if sem_datas:
        st.caption(
            f"Sem planejamento de datas ({len(sem_datas)}), fora do cronograma: "
            + ", ".join(linha["codigo"] for linha in sem_datas)
            + ". O programa não inventa datas."
        )


def _equipe(linhas: Sequence[Mapping[str, Any]], tarefas: Sequence[Mapping[str, Any]]) -> None:
    visiveis = {linha["id"] for linha in linhas}
    tarefas_visiveis = [t for t in tarefas if t["projeto_id"] in visiveis]
    pessoas = pl.distribuicao_da_equipe(tarefas_visiveis)
    tecnicos: dict[str, int] = {}
    for linha in linhas:
        nome = linha["responsavel"] or "Sem responsável técnico"
        tecnicos[nome] = tecnicos.get(nome, 0) + 1
    col_tarefas, col_projetos = st.columns([3, 2])
    with col_tarefas, st.container(border=True):
        st.markdown("**Tarefas e horas por pessoa**")
        if pessoas:
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "Responsável": p["responsavel"],
                            "Projetos": p["projetos"],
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
            if sem:
                st.warning(
                    f"{sem['abertas']} tarefa(s) aberta(s) sem responsável.",
                    icon=":material/person_off:",
                )
        else:
            st.caption("Nenhuma tarefa cadastrada nos projetos do filtro.")
        st.caption(
            "A capacidade de cada pessoa não é cadastrada no programa, então a sobrecarga não é "
            "avaliada: compare as horas previstas com a disponibilidade da equipe."
        )
    with col_projetos, st.container(border=True):
        st.markdown("**Projetos por responsável técnico**")
        st.dataframe(
            pd.DataFrame(
                [{"Responsável técnico": nome, "Projetos": n} for nome, n in tecnicos.items()]
            ),
            hide_index=True,
            width="stretch",
        )


def renderizar_carteira(*, ativo_id: str) -> None:
    """A carteira inteira: indicadores, filtros, modo de visualização e a visão escolhida."""
    hoje = date.today()
    linha1 = st.container(horizontal=True, vertical_alignment="bottom")
    linha2 = st.container(horizontal=True, vertical_alignment="bottom")
    with linha2:
        # Antes dos outros filtros: a lista de opções deles depende de incluir os arquivados.
        incluir_arquivados = st.toggle(
            "Incluir arquivados",
            key="arquivados",
            bind="query-params",
            help="Projetos arquivados ficam fora da carteira de trabalho, mas continuam no banco.",
        )
    dados = dados_da_carteira(incluir_arquivados=bool(incluir_arquivados))
    linhas = list(dados["linhas"])
    if not linhas:
        estado_vazio(
            "Nenhum projeto na carteira",
            "Crie o primeiro projeto com **Novo projeto** (no alto da página) ou restaure uma "
            "carteira exportada em Configurações → Dados e backup.",
            pagina="app_pages/configuracoes.py",
            rotulo="Dados e backup",
            icone=":material/database:",
        )
        return
    filtros = _filtros(linhas, linha1, linha2)
    visiveis = _aplicar(linhas, filtros)
    _indicadores(visiveis, len(linhas))
    modo = st.segmented_control(
        "Modo de visualização",
        MODOS,
        default=MODOS[0],
        required=True,
        key="modo",
        bind="query-params",
        label_visibility="collapsed",
    )
    if not visiveis:
        estado_vazio(
            "Nenhum projeto corresponde aos filtros",
            "Ajuste ou limpe os filtros acima para ver a carteira.",
        )
        return
    if modo == "Kanban":
        _kanban(visiveis)
    elif modo == "Cronograma":
        _cronograma(visiveis, hoje)
    elif modo == "Minha equipe":
        _equipe(visiveis, dados["tarefas"])
    else:
        _lista(visiveis, ativo_id, hoje)
