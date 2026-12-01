"""O menu da barra lateral: busca global, áreas, favoritos, recentes e o projeto ativo.

Ordem (Especificação de redesign, rev. 01): busca; **Workspace** (Visão geral, Gestão de projetos,
Painel industrial); favoritos e recentes; **Cálculos técnicos** (um grupo recolhível por
disciplina); **Documentos**; **Biblioteca técnica**; o cartão do **projeto ativo** (código, revisão,
nome e troca de projeto) e **Configurações**.

Os dados vêm de :mod:`core.navegacao`. O ``st.navigation`` fica escondido e continua cuidando das
rotas (as URLs não mudam): o menu nativo é uma lista fixa, sem busca e sem grupos recolhíveis.
"""

from __future__ import annotations

from typing import Any

import streamlit as st

from core import elementos_catalogo as cat
from core import navegacao as nv
from core import preferencias_menu as pm
from core.project_store import ProjetoPersistenciaErro, definir_projeto_ativo, listar_projetos

_BUSCA = "menu_busca"
_DESTINO = "menu_destino"
_RECENTES = 4
_PREFIXO_PROJETO = "projeto:"
_TROCA_PROJETO = "menu_troca_projeto"

_ESTILO = """
<style>
/* Valor longo quebra a linha em vez de sair cortado com reticências. */
[data-testid="stMetricValue"] div,
[data-testid="stMetricValue"] p {
  white-space: normal;
  overflow: visible;
  overflow-wrap: anywhere;
  line-height: 1.2;
}
[data-testid="stSidebar"] [data-testid="stExpander"] details {
  border: 0;
  background: transparent;
}
[data-testid="stSidebar"] [data-testid="stExpander"] summary {
  padding: 0.3rem 0.45rem;
  border-radius: 8px;
  font-weight: 600;
}
[data-testid="stSidebar"] [data-testid="stExpander"] summary:hover {
  background: rgba(96, 165, 250, 0.12);
}
[data-testid="stSidebar"] [data-testid="stExpanderDetails"] {
  padding: 0 0 0.3rem 0.5rem;
  gap: 0;
}
[data-testid="stSidebar"] [data-testid="stVerticalBlock"] {
  gap: 0.2rem;
}
[data-testid="stSidebar"] [data-testid="stPageLink"] a {
  padding: 0.12rem 0.45rem;
  border-radius: 8px;
}
/* Rótulo de área (WORKSPACE, CÁLCULOS TÉCNICOS…). */
.menu-area {
  font-size: 0.7rem;
  font-weight: 700;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  opacity: 0.6;
  margin: 0.75rem 0 0.15rem 0.45rem;
}
/* Submenu dentro do grupo: um rótulo pequeno, e os itens dele com um recuo. */
.menu-secao {
  font-size: 0.68rem;
  font-weight: 700;
  letter-spacing: 0.06em;
  text-transform: uppercase;
  opacity: 0.6;
  margin: 0.45rem 0 0.1rem 0.45rem;
}
</style>
"""


def _projetos() -> list[dict[str, Any]]:
    try:
        return listar_projetos()
    except ProjetoPersistenciaErro:
        return []


def _opcoes_de_busca(
    projetos: list[dict[str, Any]] | None = None,
) -> dict[str, tuple[str, str | None]]:
    """Texto da opção → (página, caso do Cálculo de peças ou ``projeto:<id>``).

    O texto traz o nome, a tarefa e, no fim, a categoria (o grupo do menu ou "Projeto") — que é o
    destino. A busca filtra pelo texto inteiro, nomes antigos incluídos.
    """
    opcoes: dict[str, tuple[str, str | None]] = {}
    for grupo in nv.MENU:
        for item in grupo.itens:
            antes = f" (também: {', '.join(item.outros_nomes)})" if item.outros_nomes else ""
            opcoes[f"{item.titulo} · {item.tarefa}{antes} — {grupo.nome}"] = (item.pagina, None)
    for caso in cat.CASOS.values():
        opcoes[f"{caso.titulo} · Cálculo de peças, {caso.grupo}"] = (
            "app_pages/assistente_cargas.py",
            caso.id,
        )
    for projeto in projetos if projetos is not None else _projetos():
        rotulo = (
            f"{projeto['codigo']} · {projeto['nome']} — Projeto ({projeto['status']}, "
            f"rev. {int(projeto['revisao'] or 0):02d})"
        )
        opcoes[rotulo] = ("app_pages/gestao_projetos.py", f"{_PREFIXO_PROJETO}{projeto['id']}")
    return opcoes


def _ao_buscar() -> None:
    escolha = st.session_state.get(_BUSCA)
    if escolha:
        st.session_state[_DESTINO] = _opcoes_de_busca().get(escolha)
        st.session_state[_BUSCA] = None


def _alternar_fixado(pagina: str) -> None:
    pm.alternar_fixado(pagina)


def _anotar_recente(pagina: str) -> None:
    if pagina == nv.VISAO_GERAL.pagina:
        return  # ela já tem lugar fixo no alto do menu
    if pagina and pagina != st.session_state.get("menu_ultima"):
        st.session_state["menu_ultima"] = pagina
        pm.anotar_recente(pagina)


def _ligacao(item: nv.ItemMenu) -> None:
    st.page_link(item.pagina, label=item.titulo, icon=item.icone, help=item.tarefa, width="stretch")


def _itens(caminhos: list[str]) -> list[nv.ItemMenu]:
    return [item for caminho in caminhos if (item := nv.item_da_pagina(caminho)) is not None]


def _area(nome: str) -> None:
    st.html(f'<div class="menu-area">{nome}</div>')


def _grupo(grupo: nv.GrupoMenu, *, aberto: bool, atual: str) -> None:
    # A chave leva a página aberta: cada troca de página volta a abrir só o grupo dela.
    with st.expander(
        grupo.nome, expanded=aberto, icon=grupo.icone, key=f"menu_{grupo.nome}_{atual}"
    ):
        for secao, itens in grupo.secoes():
            if secao:
                st.html(f'<div class="menu-secao">{secao}</div>')
            for item in itens:
                _ligacao(item)


def _trocar_projeto() -> None:
    escolhido = st.session_state.get(_TROCA_PROJETO)
    if escolhido:
        try:
            definir_projeto_ativo(escolhido)
        except ProjetoPersistenciaErro:
            pass
    st.session_state[_TROCA_PROJETO] = None


def _cartao_projeto(projetos: list[dict[str, Any]]) -> None:
    """Código, revisão e nome do projeto ativo, com a troca de projeto ali mesmo."""
    ativo = st.session_state.get("projeto_ativo") or {}
    with st.container(border=True, gap="small"):
        if ativo:
            st.markdown(
                f"**{ativo.get('codigo') or 'Sem código'} · Rev. "
                f"{int(ativo.get('revisao') or 0):02d}**  \n"
                f":small[{ativo.get('nome') or ''}]"
            )
        else:
            st.markdown("**Nenhum projeto ativo**  \n:small[Abra ou crie um projeto.]")
        outros = {
            p["id"]: f"{p['codigo']} · {p['nome']}" for p in projetos if p["id"] != ativo.get("id")
        }
        with st.popover(
            "Alterar projeto",
            icon=":material/swap_horiz:",
            width="stretch",
            key="menu_popover_projeto",
        ):
            if outros:
                st.selectbox(
                    "Abrir outro projeto",
                    list(outros),
                    index=None,
                    format_func=lambda valor: outros.get(valor, valor),
                    placeholder="Escolha o projeto",
                    key=_TROCA_PROJETO,
                    on_change=_trocar_projeto,
                    help="Todas as páginas passam a mostrar o projeto escolhido.",
                )
            else:
                st.caption("Não há outro projeto na carteira.")
            st.page_link(
                "app_pages/gestao_projetos.py",
                label="Ver a carteira",
                icon=":material/folder_managed:",
            )


def menu_lateral(paginas: dict[str, st.Page], atual: str) -> None:
    """Desenha o menu. ``atual`` é o caminho da página aberta."""
    destino = st.session_state.pop(_DESTINO, None)
    if destino:
        pagina, caso_id, *resto = destino
        consulta = resto[0] if resto else None
        if caso_id and str(caso_id).startswith(_PREFIXO_PROJETO):
            try:
                definir_projeto_ativo(str(caso_id).removeprefix(_PREFIXO_PROJETO))
            except ProjetoPersistenciaErro:
                pass
            consulta = {"vista": "Projeto"}
        elif caso_id:
            st.session_state["assistente_geometria"] = caso_id
        st.switch_page(paginas[pagina], query_params=consulta or None)

    _anotar_recente(atual)
    grupo_atual = nv.grupo_da_pagina(atual) if atual else None
    fixados = pm.fixados()
    projetos = _projetos()
    workspace = nv.grupos_da_area(nv.AREA_WORKSPACE)
    # Workspace e Configurações têm lugar fixo no menu: não se repetem em Recentes.
    fixos_no_menu = [*workspace, *nv.grupos_da_area(nv.AREA_CONFIGURACOES)]
    with st.sidebar:
        st.html(_ESTILO)
        st.selectbox(
            "Buscar",
            list(_opcoes_de_busca(projetos)),
            index=None,
            placeholder="Buscar ferramenta, caso ou projeto…",
            key=_BUSCA,
            on_change=_ao_buscar,
            label_visibility="collapsed",
            help="Procura nas páginas, nos casos do Cálculo de peças e nos projetos (código ou "
            "nome). O fim de cada opção diz a categoria.",
        )

        _area(nv.AREA_WORKSPACE)
        _ligacao(nv.VISAO_GERAL)
        for grupo in workspace:
            for item in grupo.itens:
                _ligacao(item)

        lista_fixados = _itens(fixados)
        if lista_fixados:
            _area("Favoritos")
            for item in lista_fixados:
                _ligacao(item)
        recentes = [
            item
            for item in _itens(pm.recentes())
            if item.pagina not in {atual, nv.VISAO_GERAL.pagina, *fixados}
            and nv.grupo_da_pagina(item.pagina) not in fixos_no_menu
        ][:_RECENTES]
        if recentes:
            _area("Recentes")
            for item in recentes:
                _ligacao(item)

        _area(nv.AREA_CALCULOS)
        for grupo in nv.disciplinas():
            _grupo(grupo, aberto=grupo is grupo_atual, atual=atual)

        _area(nv.AREA_DOCUMENTOS)
        for grupo in nv.grupos_da_area(nv.AREA_DOCUMENTOS):
            for item in grupo.itens:
                _ligacao(item)

        _area(nv.AREA_BIBLIOTECA)
        for grupo in nv.grupos_da_area(nv.AREA_BIBLIOTECA):
            _grupo(grupo, aberto=grupo is grupo_atual, atual=atual)

        _area("Projeto ativo")
        _cartao_projeto(projetos)

        for grupo in nv.grupos_da_area(nv.AREA_CONFIGURACOES):
            for item in grupo.itens:
                _ligacao(item)

        if atual and nv.item_da_pagina(atual) is not None and atual != nv.VISAO_GERAL.pagina:
            fixada = atual in fixados
            st.button(
                "Tirar esta página dos favoritos" if fixada else "Favoritar esta página",
                icon=":material/keep_off:" if fixada else ":material/keep:",
                type="tertiary",
                key="menu_fixar",
                on_click=_alternar_fixado,
                args=(atual,),
                help="Favoritos ficam no alto do menu e na Visão geral, para abrir com um clique.",
            )
