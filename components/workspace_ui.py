"""Camada comum das telas do workspace: leitura da carteira, cabeçalho, notificações e estados.

A Visão geral, a Gestão de projetos e o Painel industrial usam estas peças para parecerem partes
de um só produto: o mesmo cabeçalho (caminho, título, descrição, notificações, perfil e um único
botão de ação principal), os mesmos selos de estado (cor + texto + ícone) e as mesmas mensagens de
"sem registros".

A leitura da carteira fica em memória (``st.cache_data``) com uma chave que muda a cada gravação
(``assinatura_da_carteira``: id, data e contador de gravações de cada projeto) e com o caminho do
banco: trocar de banco, gravar um projeto ou virar o dia refaz a leitura, e um projeto nunca
aparece com dados de outro.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from datetime import date
from typing import Any

import streamlit as st

from core import navegacao as nv
from core import planejamento as pl
from core import preferencias_menu as pm
from core.integridade_tecnica import integridade_do_projeto
from core.notificacoes import GRAVE, INFORMACAO, notificacoes_da_carteira
from core.project_portfolio import resumir_projeto
from core.project_store import (
    assinatura_da_carteira,
    caminho_banco_atual,
    carregar_projetos,
    definir_projeto_ativo,
)
from core.project_validation import validar_projeto
from core.project_workflow import ARQUIVADO, EM_ELABORACAO, EM_VERIFICACAO, EMITIDO, SUSPENSO

PAGINA_GESTAO = "app_pages/gestao_projetos.py"
PAGINA_PAINEL = "app_pages/painel_industrial.py"
PAGINA_INICIO = "app_pages/inicio.py"
PAGINA_CONFIGURACOES = "app_pages/configuracoes.py"
#: As duas visões da Gestão de projetos; o rótulo é o valor do parâmetro ``vista`` da URL.
VISTA_CARTEIRA = "Carteira"
VISTA_PROJETO = "Projeto"
#: Destino pedido por um botão (o menu lateral faz a troca de página no começo da execução).
CHAVE_DESTINO = "menu_destino"

#: Cor e ícone da situação do projeto (fluxo de ``core.project_workflow``).
SITUACAO_PROJETO: dict[str, tuple[str, str]] = {
    EM_ELABORACAO: ("blue", ":material/edit_note:"),
    EM_VERIFICACAO: ("orange", ":material/rate_review:"),
    EMITIDO: ("green", ":material/task_alt:"),
    SUSPENSO: ("gray", ":material/pause_circle:"),
    ARQUIVADO: ("gray", ":material/inventory_2:"),
}
SITUACAO_TAREFA: dict[str, tuple[str, str]] = {
    pl.A_FAZER: ("gray", ":material/radio_button_unchecked:"),
    pl.EM_EXECUCAO: ("blue", ":material/play_circle:"),
    pl.EM_REVISAO: ("orange", ":material/rate_review:"),
    pl.BLOQUEADA: ("red", ":material/block:"),
    pl.CONCLUIDA: ("green", ":material/check_circle:"),
}
PRIORIDADE: dict[str, tuple[str, str]] = {
    pl.PRIORIDADE_ALTA: ("red", ":material/keyboard_double_arrow_up:"),
    pl.PRIORIDADE_MEDIA: ("orange", ":material/drag_handle:"),
    pl.PRIORIDADE_BAIXA: ("gray", ":material/keyboard_double_arrow_down:"),
}
_GRAVIDADE_NOTIFICACAO = {
    GRAVE: ":material/error:",
    "atencao": ":material/warning:",
    INFORMACAO: ":material/info:",
}


# --------------------------------------------------------------------------- dados da carteira
@st.cache_data(ttl=300, max_entries=8, show_spinner=False)
def _ler_carteira(
    banco: str, assinatura: tuple[Any, ...], hoje: str, incluir_arquivados: bool
) -> dict[str, Any]:
    del banco, assinatura  # só compõem a chave: banco em uso e gravações de cada projeto
    referencia = date.fromisoformat(hoje)
    projetos = carregar_projetos(incluir_arquivados=incluir_arquivados)
    linhas = []
    for projeto in projetos:
        validacao = validar_projeto(projeto)
        resumo = resumir_projeto(projeto, hoje=referencia, validacao=validacao)
        contagem = integridade_do_projeto(projeto)["contagem"]
        linhas.append(pl.linha_da_carteira(projeto, resumo, hoje=referencia, integridade=contagem))
    return {
        "linhas": linhas,
        "tarefas": pl.tarefas_da_carteira(projetos, hoje=referencia),
        "notificacoes": notificacoes_da_carteira(linhas),
    }


def dados_da_carteira(*, incluir_arquivados: bool = False) -> dict[str, Any]:
    """Linhas da carteira (``planejamento.linha_da_carteira``), tarefas e notificações."""
    return _ler_carteira(
        str(caminho_banco_atual()),
        assinatura_da_carteira(),
        date.today().isoformat(),
        incluir_arquivados,
    )


# --------------------------------------------------------------------------- navegação
def ir_para(pagina: str, query: Mapping[str, str] | None = None) -> None:
    """Pede a troca de página (vale dentro de callbacks; o menu lateral faz a troca)."""
    st.session_state[CHAVE_DESTINO] = (pagina, None, dict(query or {}))


def abrir_projeto(projeto_id: str, *, vista: str = "Projeto", aba: str = "") -> None:
    """Torna o projeto ativo e abre o detalhe dele na Gestão de projetos (uso em callback)."""
    definir_projeto_ativo(projeto_id)
    ir_para(PAGINA_GESTAO, {"vista": vista, **({"aba": aba} if aba else {})})


# --------------------------------------------------------------------------- selos e estados
def selo(texto: str, cor: str, icone: str, *, ajuda: str | None = None) -> None:
    st.badge(texto, color=cor, icon=icone, help=ajuda)  # type: ignore[arg-type]


def selo_situacao(situacao: str) -> None:
    cor, icone = SITUACAO_PROJETO.get(situacao, ("gray", ":material/help:"))
    selo(situacao or "Sem situação", cor, icone)


def selo_integridade(estado: str, *, atencao: bool = False) -> None:
    from core.integridade_tecnica import APARENCIA

    cor, icone = APARENCIA.get(estado, ("gray", ":material/help:"))
    if atencao:
        selo(f"{estado} · atenção", "orange", ":material/warning:", ajuda="Utilização ≥ 85 %.")
    else:
        selo(estado, cor, icone)


def estado_vazio(
    titulo: str,
    texto: str,
    *,
    pagina: str | None = None,
    rotulo: str = "",
    icone: str = ":material/arrow_forward:",
    query: Mapping[str, str] | None = None,
) -> None:
    """Sem registros: diz o que falta e onde resolver (nunca um quadro vazio mudo)."""
    with st.container(border=True):
        st.markdown(f"**{titulo}**")
        st.caption(texto)
        if pagina:
            st.page_link(pagina, label=rotulo or "Abrir", icon=icone, query_params=query)


def texto_progresso(valor: float | None, metodo: str) -> str:
    if valor is None:
        return "Não definido"
    sufixo = " (manual)" if metodo == pl.METODO_MANUAL else ""
    return f"{valor:.0f}%{sufixo}"


def data_curta(valor: Any) -> str:
    if isinstance(valor, date):
        return valor.strftime("%d/%m/%Y")
    data = pl.data_ou_none(valor)
    return data.strftime("%d/%m/%Y") if data else ""


# --------------------------------------------------------------------------- cabeçalho
def _iniciais(nome: str) -> str:
    partes = [p for p in nome.replace(".", " ").split() if p]
    if not partes:
        return ""
    if len(partes) == 1:
        return partes[0][:2].upper()
    return (partes[0][0] + partes[-1][0]).upper()


def _abrir_notificacao(projeto_id: str, pagina: str, vista: str, aba: str) -> None:
    if projeto_id:
        definir_projeto_ativo(projeto_id)
    consulta = {"vista": vista} if vista else {}
    if aba:
        consulta["aba"] = aba
    ir_para(pagina, consulta or None)


def _notificacoes(notificacoes: Sequence[Mapping[str, Any]], chave: str) -> None:
    rotulo = f"{len(notificacoes)}" if notificacoes else ""
    with st.popover(
        rotulo,
        icon=":material/notifications:",
        help="Atrasos, cálculos invalidados, verificações não atendidas e revisões pendentes.",
        key=f"{chave}_notificacoes",
    ):
        st.markdown("**Notificações**")
        if not notificacoes:
            st.caption("Nenhum evento pedindo ação nos projetos em andamento.")
            return
        for indice, item in enumerate(notificacoes[:12]):
            with st.container(horizontal=True, vertical_alignment="center"):
                st.markdown(
                    f"{_GRAVIDADE_NOTIFICACAO.get(item['gravidade'], ':material/info:')} "
                    f"**{item['origem']}** · {item['tipo']}  \n"
                    f":gray[{item['mensagem']}]"
                )
                st.button(
                    "Abrir",
                    key=f"{chave}_notificacao_{indice}",
                    type="tertiary",
                    on_click=_abrir_notificacao,
                    args=(
                        item["projeto_id"],
                        item["pagina"],
                        item.get("vista", ""),
                        item.get("aba", ""),
                    ),
                )
        if len(notificacoes) > 12:
            st.caption(f"E mais {len(notificacoes) - 12} na Gestão de projetos.")


def _salvar_nome(chave: str) -> None:
    pm.definir_nome_do_usuario(str(st.session_state.get(chave) or ""))


def _perfil(chave: str) -> None:
    from core import acesso

    nome = pm.nome_do_usuario()
    with st.popover(
        _iniciais(nome) or "Perfil",
        icon=None if nome else ":material/person:",
        help="Nome usado na agenda e situação do acesso.",
        key=f"{chave}_perfil",
    ):
        st.text_input(
            "Seu nome na equipe",
            value=nome,
            key=f"{chave}_nome",
            on_change=_salvar_nome,
            args=(f"{chave}_nome",),
            help="A agenda mostra as tarefas em que você é o responsável (o mesmo nome escrito "
            "no campo Responsável da tarefa).",
            placeholder="Ex.: Eng. Ana",
        )
        protegido = acesso.acesso_exigido()
        st.caption(
            ":material/lock: Acesso protegido por senha."
            if protegido
            else ":material/lock_open: Acesso sem senha (uso local)."
        )
        st.page_link(PAGINA_CONFIGURACOES, label="Configurações", icon=":material/settings:")


def cabecalho_workspace(
    titulo: str,
    subtitulo: str,
    *,
    chave: str,
    acao: tuple[str, str, Callable[[], None]] | None = None,
    notificacoes: Sequence[Mapping[str, Any]] = (),
    ajuda_modulo: str | None = None,
) -> bool:
    """Caminho, título, descrição, notificações, perfil e o botão de ação principal.

    ``acao`` é (rótulo, ícone, função chamada no clique). Devolve se o botão foi clicado.
    """
    pagina = str(st.session_state.get("_pagina_atual") or "")
    caminho = nv.caminho_da_pagina(pagina) or (nv.AREA_WORKSPACE, titulo)
    clicado = False
    with st.container(horizontal=True, vertical_alignment="center"):
        st.caption(" / ".join(caminho))
        with st.container(horizontal=True, horizontal_alignment="right", gap="small"):
            if ajuda_modulo:
                st.page_link(
                    "app_pages/guia_geral.py",
                    label="Guia",
                    icon=":material/help:",
                    query_params={"modulo": ajuda_modulo},
                )
            _notificacoes(notificacoes, chave)
            _perfil(chave)
    with st.container(horizontal=True, vertical_alignment="bottom"):
        with st.container(gap=None):
            st.title(titulo)
            st.caption(subtitulo)
        if acao is not None:
            rotulo, icone, funcao = acao
            clicado = st.button(
                rotulo, icon=icone, type="primary", key=f"{chave}_acao_principal", width="content"
            )
            if clicado:
                funcao()
    return clicado


def faixa_projeto_ativo(projeto: Mapping[str, Any] | None, *, chave: str) -> None:
    """Projeto ativo em destaque: código, revisão, nome, situação e o atalho para trocar."""
    if not projeto:
        with st.container(border=True, horizontal=True, vertical_alignment="center"):
            st.markdown(
                ":material/folder_off: **Nenhum projeto ativo.**  \n"
                ":gray[As ferramentas calculam normalmente; para registrar o resultado e "
                "levá-lo ao memorial, abra ou crie um projeto.]"
            )
            st.page_link(PAGINA_GESTAO, label="Abrir um projeto", icon=":material/folder_open:")
        return
    with st.container(border=True, horizontal=True, vertical_alignment="center"):
        st.markdown(
            f":material/folder_open: **Projeto ativo: {projeto.get('codigo', '')} · Revisão "
            f"{int(projeto.get('revisao', 0) or 0):02d}**  \n"
            f":gray[{projeto.get('nome', '')} · Unidades SI]"
        )
        selo_situacao(str(projeto.get("status") or ""))
        st.page_link(
            PAGINA_GESTAO,
            label="Detalhe do projeto",
            icon=":material/arrow_forward:",
            query_params={"vista": "Projeto"},
        )
