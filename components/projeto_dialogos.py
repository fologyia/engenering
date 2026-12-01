"""Diálogos de cadastro e edição do workspace: projeto novo, planejamento, tarefa e arquivamento.

Cada gravação lê o projeto do banco na hora (``obter_projeto``), muda só a parte do diálogo e
salva; a confirmação aparece depois que o banco aceitou a gravação, nunca antes. Um conflito
(outra aba gravou no meio) vira aviso, sem sobrescrever.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date
from typing import Any

import streamlit as st

from components.project_tools import contexto_sessao_projeto, registrar_gravacao_vista
from components.workspace_ui import PAGINA_GESTAO, ir_para
from core import planejamento as pl
from core.armazenamento import texto_de_confirmacao
from core.checklist_templates import (
    ModeloChecklist,
    ModeloChecklistErro,
    aplicar_modelo,
    listar_modelos,
    tipos_de_projeto,
)
from core.project_store import (
    ProjetoConflitoErro,
    ProjetoPersistenciaErro,
    arquivar_projeto,
    criar_projeto,
    obter_projeto,
    salvar_projeto,
)

_AVISO_GRAVADO = "_workspace_aviso_gravado"


def modelos_disponiveis() -> tuple[list[ModeloChecklist], str]:
    """Catálogo de modelos de checklist e, se o arquivo do usuário estiver quebrado, o erro."""
    try:
        return listar_modelos(), ""
    except ModeloChecklistErro as erro:
        return [], str(erro)


def tipos_com_atual(tipo_atual: str) -> list[str]:
    """Tipos do catálogo, mantendo o tipo já gravado mesmo que não tenha modelo."""
    try:
        tipos = tipos_de_projeto()
    except ModeloChecklistErro:
        tipos = ["Projeto industrial"]
    if tipo_atual and tipo_atual not in tipos:
        tipos.append(tipo_atual)
    return tipos


def avisar_gravacao(texto: str) -> None:
    """Guarda a confirmação para depois do ``rerun`` (só chamar com a gravação já aceita)."""
    st.session_state[_AVISO_GRAVADO] = texto


def mostrar_aviso_de_gravacao() -> None:
    texto = st.session_state.pop(_AVISO_GRAVADO, None)
    if texto:
        st.toast(texto, icon=":material/check_circle:")


def _gravar(documento: Mapping[str, Any], motivo: str) -> dict[str, Any] | None:
    """Salva e devolve o documento gravado; em falha, mostra o motivo e devolve ``None``."""
    try:
        salvo = salvar_projeto(documento, motivo=motivo)
    except ProjetoConflitoErro as erro:
        st.error(str(erro), icon=":material/sync_problem:")
        return None
    except ProjetoPersistenciaErro as erro:
        st.error(f"Nada foi gravado: {erro}", icon=":material/error:")
        return None
    registrar_gravacao_vista(salvo)
    return salvo


def gravar_alteracao(
    projeto_id: str, alterar: Any, motivo: str, *, confirmacao: str
) -> dict[str, Any] | None:
    """Lê o projeto agora, aplica ``alterar(documento) -> documento`` e grava.

    Para callbacks (Kanban, botões): devolve o gravado ou ``None`` com o erro já mostrado.
    """
    documento = obter_projeto(projeto_id)
    if documento is None:
        st.error("O projeto não existe mais no banco.", icon=":material/error:")
        return None
    try:
        documento = alterar(documento)
    except pl.PlanejamentoErro as erro:
        st.error(str(erro), icon=":material/error:")
        return None
    salvo = _gravar(documento, motivo)
    if salvo is not None:
        avisar_gravacao(f"{confirmacao} {texto_de_confirmacao()}")
    return salvo


# --------------------------------------------------------------------------- novo projeto
@st.dialog("Novo projeto", width="medium")
def dialogo_novo_projeto() -> None:
    st.caption(
        "Comece com nome, código e objetivo: são necessários para a liberação do projeto. "
        "Planejamento (prazo, prioridade, disciplina), tarefas e o restante do cadastro ficam "
        "no detalhe do projeto."
    )
    modelos, erro_modelos = modelos_disponiveis()
    tipo = st.selectbox(
        "Tipo de projeto",
        tipos_com_atual(""),
        help="Define o modelo de checklist semeado no projeto. Pode ser trocado depois.",
        key="novo_projeto_tipo",
    )
    modelo = next((m for m in modelos if m.tipo_projeto.casefold() == tipo.casefold()), None)
    if modelo is None:
        modelo = next((m for m in modelos if m.id == "generico"), None)
    if erro_modelos:
        st.error(erro_modelos)
    semear = False
    if modelo is not None:
        semear = st.checkbox(
            f"Criar checklist com o modelo **{modelo.nome}** ({len(modelo.itens)} itens)",
            value=True,
            help=modelo.descricao or None,
            key="novo_projeto_semear",
        )
    with st.form("form_novo_projeto", border=False):
        nome = st.text_input("Nome do projeto *", placeholder="Adequação do transportador CV-204")
        codigo = st.text_input("Código *", placeholder="PRJ-2026-014")
        objetivo = st.text_area(
            "Objetivo e resultado esperado *",
            placeholder="Verificar a estrutura de suporte para a nova carga de 12 t e emitir o "
            "memorial para aprovação.",
            height=90,
        )
        enviar = st.form_submit_button(
            "Criar e abrir", type="primary", icon=":material/create_new_folder:"
        )
    if not enviar:
        return
    faltando = [
        rotulo
        for rotulo, valor in (("nome", nome), ("código", codigo), ("objetivo", objetivo))
        if not str(valor).strip()
    ]
    if faltando:
        st.error(
            "Preencha " + ", ".join(faltando) + " para o projeto não nascer bloqueado.",
            icon=":material/error:",
        )
        return
    try:
        projeto = criar_projeto(nome, codigo=codigo, objetivo=objetivo, tipo_projeto=tipo)
        if semear and modelo is not None:
            documento, novos, _ = aplicar_modelo(projeto, modelo)
            projeto = salvar_projeto(
                documento,
                motivo=f"Checklist semeado do modelo {modelo.nome} ({len(novos)} item(ns))",
            )
    except ProjetoPersistenciaErro as erro:
        st.error(f"O projeto não foi criado: {erro}", icon=":material/error:")
        return
    st.session_state["projeto_ativo"] = contexto_sessao_projeto(projeto)
    avisar_gravacao(f"Projeto {projeto['codigo']} criado. {texto_de_confirmacao()}")
    # A troca de página fica para o começo da próxima execução (o menu lateral faz a troca).
    ir_para(PAGINA_GESTAO, {"vista": "Projeto"})
    st.rerun()


# --------------------------------------------------------------------------- planejamento
def _data_do_campo(valor: Any) -> date | None:
    return pl.data_ou_none(valor)


@st.dialog("Planejamento do projeto", width="medium")
def dialogo_planejamento(projeto_id: str) -> None:
    projeto = obter_projeto(projeto_id)
    if projeto is None:
        st.error("O projeto não existe mais no banco.")
        return
    plano = pl.planejamento_do_projeto(projeto)
    st.caption(
        f"{projeto['codigo']} · {projeto['nome']}. Identificação, responsáveis técnicos e o "
        "restante do cadastro ficam na aba **Cadastro**."
    )
    with st.form(f"form_planejamento_{projeto_id}", border=False):
        c1, c2 = st.columns(2)
        disciplina = c1.text_input(
            "Disciplina",
            value=plano["disciplina"],
            placeholder="Estruturas metálicas, Mecânica, Tubulação…",
        )
        prioridade = c2.selectbox(
            "Prioridade",
            ["", *pl.PRIORIDADES],
            index=(["", *pl.PRIORIDADES]).index(plano["prioridade"]),
            format_func=lambda v: v or "Sem prioridade",
        )
        c3, c4 = st.columns(2)
        inicio = c3.date_input("Início", value=_data_do_campo(plano["inicio"]), format="DD/MM/YYYY")
        prazo = c4.date_input("Prazo", value=_data_do_campo(plano["prazo"]), format="DD/MM/YYYY")
        c5, c6 = st.columns(2)
        horas = c5.number_input(
            "Horas previstas (h)",
            min_value=0.0,
            value=plano["horas_previstas"],
            step=1.0,
            help="Vazio: as horas previstas passam a ser a soma das tarefas.",
        )
        manual = c6.number_input(
            "Progresso manual (%)",
            min_value=0.0,
            max_value=100.0,
            value=plano["progresso_manual"],
            step=5.0,
            help="Só vale quando nenhuma tarefa tem peso. O progresso pelos pesos das tarefas "
            "tem prioridade e o método aparece junto do número.",
        )
        projetistas = st.text_input(
            "Projetistas", value=plano["projetistas"], placeholder="Nomes separados por vírgula"
        )
        enviar = st.form_submit_button("Salvar planejamento", type="primary")
    if not enviar:
        return
    campos = {
        "disciplina": disciplina,
        "prioridade": prioridade,
        "inicio": inicio.isoformat() if isinstance(inicio, date) else "",
        "prazo": prazo.isoformat() if isinstance(prazo, date) else "",
        "horas_previstas": horas,
        "progresso_manual": manual,
        "projetistas": projetistas,
    }
    salvo = gravar_alteracao(
        projeto_id,
        lambda doc: pl.aplicar_planejamento(doc, campos),
        "Planejamento do projeto atualizado",
        confirmacao="Planejamento salvo.",
    )
    if salvo is not None:
        st.rerun()


# --------------------------------------------------------------------------- tarefa
def _opcoes_entregavel(projeto: Mapping[str, Any]) -> dict[str, str]:
    opcoes = {"": "Sem vínculo"}
    for item in projeto.get("anexos", []) or []:
        if isinstance(item, Mapping) and str(item.get("id") or "").strip():
            rotulo = " · ".join(
                parte
                for parte in (
                    str(item.get("codigo") or "").strip(),
                    str(item.get("titulo") or "").strip(),
                    str(item.get("tipo") or "").strip(),
                )
                if parte
            )
            opcoes[str(item["id"])] = f"Documento: {rotulo or 'sem título'}"
    opcoes["memorial"] = "Memorial de cálculo do projeto"
    return opcoes


@st.dialog("Tarefa", width="medium")
def dialogo_tarefa(projeto_id: str, tarefa_id: str | None = None) -> None:
    projeto = obter_projeto(projeto_id)
    if projeto is None:
        st.error("O projeto não existe mais no banco.")
        return
    tarefas = {t["id"]: t for t in pl.tarefas_do_projeto(projeto)}
    atual = tarefas.get(tarefa_id or "")
    if tarefa_id and atual is None:
        st.error("A tarefa não existe mais neste projeto.")
        return
    base = atual or pl.normalizar_tarefa({"titulo": "", "id": "nova"})
    entregaveis = _opcoes_entregavel(projeto)
    if base["entregavel_id"] and base["entregavel_id"] not in entregaveis:
        entregaveis[base["entregavel_id"]] = "Entregável removido do cadastro"
    st.caption(f"{projeto['codigo']} · {projeto['nome']}")
    with st.form(f"form_tarefa_{projeto_id}_{tarefa_id or 'nova'}", border=False):
        titulo = st.text_input(
            "Título *", value="" if atual is None else base["titulo"], max_chars=160
        )
        descricao = st.text_area("Descrição", value=base["descricao"], height=70)
        c1, c2, c3 = st.columns(3)
        responsavel = c1.text_input("Responsável", value=base["responsavel"])
        prioridade = c2.selectbox(
            "Prioridade",
            ["", *pl.PRIORIDADES],
            index=(["", *pl.PRIORIDADES]).index(base["prioridade"]),
            format_func=lambda v: v or "Sem prioridade",
        )
        status = c3.selectbox(
            "Situação", pl.STATUS_TAREFA, index=pl.STATUS_TAREFA.index(base["status"])
        )
        c4, c5 = st.columns(2)
        inicio = c4.date_input("Início", value=_data_do_campo(base["inicio"]), format="DD/MM/YYYY")
        prazo = c5.date_input("Prazo", value=_data_do_campo(base["prazo"]), format="DD/MM/YYYY")
        c6, c7, c8 = st.columns(3)
        horas_previstas = c6.number_input(
            "Horas previstas (h)", min_value=0.0, value=base["horas_previstas"], step=1.0
        )
        horas_realizadas = c7.number_input(
            "Horas realizadas (h)",
            min_value=0.0,
            value=base["horas_realizadas"],
            step=0.5,
            help="Apontamento de horas desta tarefa.",
        )
        peso = c8.number_input(
            "Peso",
            min_value=0.0,
            value=base["peso"],
            step=1.0,
            help="Entra no progresso físico do projeto: pesos concluídos / pesos planejados.",
        )
        ids_entregavel = list(entregaveis)
        entregavel = st.selectbox(
            "Entregável ligado",
            ids_entregavel,
            index=ids_entregavel.index(base["entregavel_id"]) if base["entregavel_id"] else 0,
            format_func=lambda v: entregaveis[v],
        )
        marco = st.checkbox("Marco do cronograma", value=base["marco"])
        enviar = st.form_submit_button("Salvar tarefa" if atual else "Criar tarefa", type="primary")
    if not enviar:
        return
    campos = {
        "titulo": titulo,
        "descricao": descricao,
        "responsavel": responsavel,
        "prioridade": prioridade,
        "status": status,
        "inicio": inicio.isoformat() if isinstance(inicio, date) else "",
        "prazo": prazo.isoformat() if isinstance(prazo, date) else "",
        "horas_previstas": horas_previstas,
        "horas_realizadas": horas_realizadas,
        "peso": peso,
        "entregavel_id": entregavel,
        "marco": marco,
    }
    if atual is None:

        def alterar(doc: dict[str, Any]) -> dict[str, Any]:
            return pl.adicionar_tarefa(doc, pl.nova_tarefa(**campos))

        motivo, confirmacao = f"Tarefa criada: {titulo.strip()}", "Tarefa criada."
    else:
        esperado = atual["atualizado_em"]

        def alterar(doc: dict[str, Any]) -> dict[str, Any]:
            return pl.atualizar_tarefa(doc, atual["id"], campos, esperado_atualizado_em=esperado)

        motivo, confirmacao = f"Tarefa alterada: {titulo.strip()}", "Tarefa salva."
    salvo = gravar_alteracao(projeto_id, alterar, motivo, confirmacao=confirmacao)
    if salvo is not None:
        st.rerun()


@st.dialog("Excluir tarefa")
def dialogo_excluir_tarefa(projeto_id: str, tarefa_id: str, titulo: str) -> None:
    st.warning(
        f"A tarefa **{titulo}** sai do projeto. A linha do tempo guarda o registro da exclusão, "
        "mas a tarefa não volta.",
        icon=":material/warning:",
    )
    with st.container(horizontal=True):
        if st.button("Excluir tarefa", type="primary", icon=":material/delete:"):
            salvo = gravar_alteracao(
                projeto_id,
                lambda doc: pl.remover_tarefa(doc, tarefa_id),
                f"Tarefa excluída: {titulo}",
                confirmacao="Tarefa excluída.",
            )
            if salvo is not None:
                st.rerun()
        if st.button("Cancelar"):
            st.rerun()


@st.dialog("Arquivar projeto")
def dialogo_arquivar(projeto_id: str, rotulo: str) -> None:
    st.warning(
        f"**{rotulo}** sai da carteira de trabalho. Dados, revisões, cálculos e histórico ficam "
        "guardados, e o projeto pode ser reaberto depois (ligue *Incluir arquivados*).",
        icon=":material/inventory_2:",
    )
    with st.container(horizontal=True):
        if st.button("Arquivar", type="primary", icon=":material/inventory_2:"):
            try:
                arquivar_projeto(projeto_id)
            except ProjetoPersistenciaErro as erro:
                st.error(f"Nada foi gravado: {erro}", icon=":material/error:")
                return
            avisar_gravacao(f"Projeto arquivado. {texto_de_confirmacao()}")
            ir_para(PAGINA_GESTAO)
            st.rerun()
        if st.button("Cancelar"):
            st.rerun()
