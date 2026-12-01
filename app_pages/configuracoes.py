"""Configurações: dados e backup da carteira, preferências da pessoa e situação do acesso.

O bloco de dados e backup é o mesmo que ficava no antigo Painel dos projetos (backup íntegro do
banco, exportação e restauração da carteira inteira); veio para cá quando o Painel industrial
virou a central técnica. Precisa existir mesmo sem nenhum projeto: restaurar uma carteira
exportada é justamente o que se faz num banco vazio.
"""

from __future__ import annotations

from datetime import date, datetime
from pathlib import Path
from typing import Any

import streamlit as st

from components.armazenamento_ui import painel_de_armazenamento
from components.robustez import secao_protegida
from components.ui import cabecalho_pagina
from core import acesso
from core import navegacao as nv
from core import preferencias_menu as pm
from core.armazenamento import NIVEL_PROTEGIDO
from core.armazenamento import situacao as situacao_do_armazenamento
from core.project_store import (
    VARIAVEL_BANCO,
    ProjetoPersistenciaErro,
    caminho_banco_atual,
    exportar_carteira,
    fazer_backup,
    importar_carteira,
    listar_backups,
    pasta_backups,
)

st.set_page_config(
    page_title="Configurações",
    page_icon=":material/settings:",
    layout="wide",
)

cabecalho_pagina(
    "Configurações",
    "Dados e backup da carteira, preferências e acesso.",
    categoria="Configurações",
    icone=":material/settings:",
    mostrar_ferramentas=False,
)


def _data_hora(valor: Any) -> str:
    texto = str(valor or "").strip()
    try:
        return datetime.fromisoformat(texto).astimezone().strftime("%d/%m/%Y %H:%M")
    except ValueError:
        return texto


def _tamanho(bytes_: int) -> str:
    if bytes_ >= 1_048_576:
        return f"{bytes_ / 1_048_576:.1f} MB"
    return f"{max(1, bytes_ // 1024)} KB"


# ------------------------------------------------------------ Dados e backup
with st.container(border=True), secao_protegida("dados e backup"):
    st.subheader("Dados e backup", anchor="dados-e-backup")
    banco = caminho_banco_atual()
    estado = situacao_do_armazenamento()
    painel_de_armazenamento()
    tamanho = _tamanho(banco.stat().st_size) if banco.exists() else "ainda não criado"
    if not estado.disco_descartavel:
        disco = ""
    elif estado.nivel == NIVEL_PROTEGIDO:
        disco = " — disco da hospedagem, com cópia no GitHub"
    else:
        disco = " — disco temporário da hospedagem"
    st.caption(
        f"Banco de projetos: `{banco}` ({tamanho}{disco}). Para usar outro arquivo, defina a "
        f"variável de ambiente `{VARIAVEL_BANCO}` antes de abrir o programa."
    )
    with st.container(horizontal=True):
        if st.button(
            "Gerar backup do banco",
            icon=":material/backup:",
            help=(
                "Grava uma cópia íntegra e compactada (VACUUM INTO) na pasta backups/, ao lado do "
                "banco. Nunca sobrescreve um backup anterior."
            ),
        ):
            try:
                st.session_state["painel_ultimo_backup"] = str(fazer_backup())
            except ProjetoPersistenciaErro as erro:
                st.error(f"O backup não foi gravado: {erro}")
        st.download_button(
            "Exportar carteira (JSON)",
            data=exportar_carteira,
            file_name=f"carteira_{date.today().isoformat()}.json",
            mime="application/json",
            icon=":material/download:",
            help=(
                "Todos os projetos, com revisões e linha do tempo, num arquivo legível. É o pacote "
                "que a restauração abaixo aceita."
            ),
        )
    ultimo = st.session_state.get("painel_ultimo_backup")
    if ultimo and Path(ultimo).exists():
        st.success(f"Backup gravado em `{ultimo}`.", icon=":material/check_circle:")
        st.download_button(
            "Baixar este backup",
            data=lambda: Path(str(ultimo)).read_bytes(),
            file_name=Path(ultimo).name,
            mime="application/vnd.sqlite3",
            icon=":material/download:",
            key="painel_baixar_backup",
        )
    backups = listar_backups()
    if backups:
        st.caption(
            f"Backups em `{pasta_backups()}` — "
            + " · ".join(
                f"{item['nome']} ({_data_hora(item['modificado_em'])}, "
                f"{_tamanho(item['tamanho_bytes'])})"
                for item in backups[:5]
            )
            + (f" · e mais {len(backups) - 5}" if len(backups) > 5 else "")
            + "."
        )
    arquivo = st.file_uploader(
        "Restaurar uma carteira exportada",
        type=["json"],
        key="painel_importar_carteira",
        help=(
            "Projetos que já existem no banco (mesmo id) são ignorados: a restauração nunca "
            "sobrescreve o que está gravado."
        ),
    )
    if arquivo and st.button("Restaurar projetos do arquivo", icon=":material/upload:"):
        try:
            resultado = importar_carteira(arquivo.getvalue())
        except ProjetoPersistenciaErro as erro:
            st.error(f"Nada foi restaurado: {erro}")
        else:
            st.toast(
                f"{len(resultado['importados'])} projeto(s) restaurado(s); "
                f"{len(resultado['ignorados'])} já existia(m) e foi/foram ignorado(s).",
                icon=":material/check_circle:",
            )
            st.rerun()


# ------------------------------------------------------------ Preferências
def _salvar_nome() -> None:
    pm.definir_nome_do_usuario(str(st.session_state.get("config_nome") or ""))
    st.toast("Nome gravado nas preferências.", icon=":material/check_circle:")


def _salvar_favoritos() -> None:
    pm.definir_fixados(list(st.session_state.get("config_favoritos") or []))
    st.toast("Favoritos gravados.", icon=":material/check_circle:")


with st.container(border=True), secao_protegida("preferências"):
    st.subheader("Preferências")
    st.caption(
        f"Gravadas em `{caminho_banco_atual().parent / 'preferencias_menu.json'}`, ao lado do "
        "banco. Se o arquivo não puder ser gravado, o programa segue sem elas."
    )
    st.text_input(
        "Seu nome na equipe",
        value=pm.nome_do_usuario(),
        key="config_nome",
        on_change=_salvar_nome,
        placeholder="Ex.: Eng. Ana",
        help="A agenda da Visão geral mostra as tarefas em que este nome é o responsável.",
    )
    paginas = {item.pagina: item for item in nv.todos_os_itens() if item is not nv.VISAO_GERAL}
    st.multiselect(
        "Ferramentas favoritas",
        list(paginas),
        default=[p for p in pm.fixados() if p in paginas],
        format_func=lambda pagina: paginas[pagina].titulo,
        key="config_favoritos",
        on_change=_salvar_favoritos,
        help="Aparecem no alto do menu lateral e na Visão geral.",
    )

# ------------------------------------------------------------ Acesso
with st.container(border=True), secao_protegida("acesso"):
    st.subheader("Acesso")
    if acesso.acesso_exigido():
        st.markdown(
            ":material/lock: O programa pede senha para abrir (variável de ambiente "
            f"`{acesso.VARIAVEL_SENHA}`)."
        )
    else:
        st.markdown(
            ":material/lock_open: Acesso sem senha. Para exigir senha, defina a variável de "
            f"ambiente `{acesso.VARIAVEL_SENHA}` antes de abrir o programa."
        )
    st.caption(
        "O programa não tem contas de usuário: favoritos, recentes e o nome valem para quem usa "
        "este banco de projetos."
    )
