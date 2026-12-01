"""Montagem modular de memoriais Word e PDF."""

from __future__ import annotations

import re
from datetime import date, datetime

import pandas as pd
import streamlit as st

from components.memorial_previa_ui import mostrar_previa
from components.project_tools import (
    obter_projeto_ativo_para_edicao,
    registrar_gravacao_vista,
    sincronizar_projeto_ativo,
)
from components.robustez import registrar_falha
from components.ui import cabecalho_pagina
from core import memorial_do_projeto as mdp
from core import memorial_padrao as mpad
from core.memorial_anglo import (
    CAPITULOS,
    FINALIDADES,
    LAYOUTS_ANGLO,
    MODELO_PREENCHIDO,
    OPCIONAIS,
    PERFIL_ANGLO,
    gerar_word_anglo,
    montar_modelo_anglo,
)
from core.memorial_blocos import contar_imagens
from core.project_report import (
    MODULOS_FORA_DO_MEMORIAL,
    SECOES_RELATORIO,
    avaliar_integridade_registro,
    gerar_relatorio_industrial_pdf,
    gerar_relatorio_industrial_word,
    montar_modelo_relatorio,
)
from core.project_store import CAMPO_GRAVACAO, EVENTO_EMISSAO, ProjetoConflitoErro, salvar_projeto
from core.technical_records import rotulo_componente

PERFIS = {
    PERFIL_ANGLO: list(SECOES_RELATORIO),
    "Memorial industrial completo": [
        chave for chave in SECOES_RELATORIO if chave != "contexto_estrutural"
    ],
    "Memorial estrutural detalhado": list(SECOES_RELATORIO),
    "Memorial de cálculos": [
        "escopo",
        "base",
        "plano_calculo",
        "registros",
        "vigas_eixos",
        "sensibilidade",
        "conclusao",
    ],
    "Resumo executivo": [
        "escopo",
        "componentes",
        "materiais",
        "plano_calculo",
        "conclusao",
    ],
    # Só os capítulos de cálculo, para entrar num documento maior: sem capa, resumo executivo,
    # controle de revisões nem aprovações, e com a numeração começando em 1.
    "Para incluir em outro documento": [
        "plano_calculo",
        "registros",
        "vigas_eixos",
        "sensibilidade",
        "conclusao",
    ],
}
PERFIS_SOMENTE_CAPITULOS = frozenset({"Para incluir em outro documento"})
PERFIL_PADRAO = "Memorial industrial completo"
SUBTITULO_PADRAO = "Base de projeto e memória de cálculo"


def _entra_no_memorial(registro: dict) -> bool:
    """Registros de Círculo de Mohr e de casos de carga ficam fora do memorial."""
    return str(registro.get("modulo_id") or "").strip().casefold() not in MODULOS_FORA_DO_MEMORIAL


def _data_salva(valor: str) -> date:
    try:
        return datetime.strptime(valor, "%d/%m/%Y").date()
    except (TypeError, ValueError):
        return date.today()


st.set_page_config(
    page_title="Memorial de cálculo",
    page_icon=":material/description:",
    layout="wide",
)

cabecalho_pagina(
    "Memorial de cálculo",
    "Monte um memorial por seções, selecione registros técnicos e emita Word editável ou PDF controlado.",
    categoria="DOCUMENTAÇÃO INDUSTRIAL",
    icone=":material/description:",
    cor="blue",
    ajuda_modulo="Memorial de cálculo",
    acoes=(
        (
            "app_pages/gestao_projetos.py",
            "Projeto",
            ":material/folder_managed:",
            {"vista": "Projeto"},
        ),
    ),
)

sincronizar_projeto_ativo()
projeto = obter_projeto_ativo_para_edicao()
if projeto is None:
    st.warning("Abra um projeto permanente para montar o memorial.")
    st.page_link(
        "app_pages/gestao_projetos.py",
        label="Abrir Gestão de projetos",
        icon=":material/folder_managed:",
    )
    st.stop()

_chave_base_edicao = f"base_edicao_memorial_{projeto['id']}"
_chave_conflito_edicao = f"conflito_edicao_memorial_{projeto['id']}"
st.session_state.setdefault(_chave_base_edicao, int(projeto.get(CAMPO_GRAVACAO, 0)))
if st.session_state.get(_chave_conflito_edicao):
    st.error(
        "O projeto foi alterado em outra sessão enquanto este memorial estava sendo editado. "
        "Recarregue os dados antes de tentar salvar ou gerar novamente."
    )
    if st.button("Descartar edição local e recarregar", key=f"recarregar_memorial_{projeto['id']}"):
        _prefixos_edicao = (
            "perfil_documental_",
            "perfil_relatorio_anterior_",
            "secoes_relatorio_",
            "composicao_relatorio_",
            "contexto_",
            "titulo_memorial_",
            "subtitulo_memorial_",
            "codigo_memorial_",
            "revisao_memorial_",
            "responsavel_memorial_",
            "verificador_memorial_",
            "aprovador_memorial_",
            "situacao_memorial_",
            "emissao_memorial_",
            "capitulo_previa_",
            "anglo_",
            "superar_",
        )
        for _chave in list(st.session_state):
            if projeto["id"] in _chave and _chave.startswith(_prefixos_edicao):
                del st.session_state[_chave]
        st.session_state.pop(_chave_base_edicao, None)
        st.session_state.pop(_chave_conflito_edicao, None)
        st.rerun()
    st.stop()


def _salvar_memorial(documento: dict, **opcoes: object) -> dict:
    """Compara com a versão efetivamente vista, inclusive após reruns dos widgets."""
    documento[CAMPO_GRAVACAO] = st.session_state[_chave_base_edicao]
    try:
        salvo = salvar_projeto(documento, **opcoes)
    except ProjetoConflitoErro:
        st.session_state[_chave_conflito_edicao] = True
        st.rerun()
    st.session_state[_chave_base_edicao] = int(salvo[CAMPO_GRAVACAO])
    registrar_gravacao_vista(salvo)
    return salvo


def _registrar_emissao(
    documento: dict,
    *,
    perfil: str,
    secoes: list,
    registros_ids: list,
    metadata: dict,
    snapshot: str,
) -> None:
    """Anota a emissão no projeto: histórico próprio e evento na linha do tempo.

    Antes só o último snapshot ficava guardado; a pergunta "qual memorial foi
    emitido em março, com quais registros?" não tinha resposta no programa.
    """
    configuracao = dict(documento.get("configuracao_relatorio", {}))
    emissoes = [item for item in configuracao.get("emissoes", []) if isinstance(item, dict)]
    emissoes.append(
        {
            "quando": datetime.now().astimezone().isoformat(timespec="seconds"),
            "codigo": metadata["codigo"],
            "revisao": metadata["revisao"],
            "situacao": metadata["situacao"],
            "perfil": perfil,
            "secoes": len(secoes),
            "registros": len(registros_ids),
            "snapshot_hash": snapshot,
            "emissao": metadata["emissao"],
            **(
                {k: metadata["anglo"].get(k) for k in ("finalidade", "descricao_revisao", "layout")}
                | {"responsavel": metadata["responsavel"]}
                if perfil == PERFIL_ANGLO
                else {}
            ),
        }
    )
    configuracao["emissoes"] = emissoes[-50:]
    configuracao["ultimo_snapshot_hash"] = snapshot
    configuracao["ultima_emissao"] = metadata["emissao"]
    documento["configuracao_relatorio"] = configuracao
    _salvar_memorial(
        documento,
        motivo=f"Memorial gerado: {metadata['codigo']} R{metadata['revisao']} ({metadata['situacao']}, perfil {perfil})",
        tipo_evento=EVENTO_EMISSAO,
    )


st.subheader(f"{projeto['codigo']} · {projeto['nome']}")
st.caption(
    "O Word é o molde para completar e assinar: os cálculos já entram prontos e os campos "
    "em aberto ficam marcados com “[a preencher]”. O PDF preserva o layout para distribuição. "
    "Ambos são gerados a partir do mesmo conjunto de dados."
)

# ---------------------------------------------------------------------------
# Emissão direta
# ---------------------------------------------------------------------------
# O caso mais comum é "quero o memorial padrão agora". Antes ele exigia
# descer a página inteira — perfil, seções, composição, identificação — só
# para chegar ao botão. Este bloco usa a configuração já salva do projeto e
# não depende de nenhum widget abaixo, o que é o que torna possível colocá-lo
# no topo: o Streamlit executa de cima para baixo.

_config_projeto = projeto.get("configuracao_relatorio", {})
_ident_projeto = _config_projeto.get("identificacao", {})
_perfil_rapido = _config_projeto.get("perfil", PERFIL_PADRAO)
if _perfil_rapido not in PERFIS:
    _perfil_rapido = PERFIL_PADRAO
# Seções gravadas por versões antigas do programa (validação, checklist,
# normas, cargas) já não existem; o que sobrar vazio cai no perfil.
_secoes_armazenadas = _config_projeto.get("secoes")
if _secoes_armazenadas is None:
    _secoes_rapidas = PERFIS[_perfil_rapido]
else:
    _secoes_rapidas = [chave for chave in _secoes_armazenadas if chave in SECOES_RELATORIO]
    if _secoes_armazenadas and not _secoes_rapidas:
        _secoes_rapidas = PERFIS[_perfil_rapido]
_so_capitulos_rapido = _perfil_rapido in PERFIS_SOMENTE_CAPITULOS
# Registros superados não entram por padrão: o cálculo que os substituiu é
# o que responde pela peça. Quem quiser anexá-los marca na composição abaixo.
# Do mesmo cálculo registrado várias vezes, só o mais novo; na ordem do projeto.
_ids_vigentes = mdp.ordem_do_projeto(
    projeto.get("registros_tecnicos", []), fora=sorted(MODULOS_FORA_DO_MEMORIAL), desduplicar=False
)
_ids_configurados = _config_projeto.get("registros_incluidos")
_ids_existentes = {
    str(item.get("id"))
    for item in projeto.get("registros_tecnicos", [])
    if isinstance(item, dict) and _entra_no_memorial(item) and item.get("id")
}
_registros_rapidos = [
    valor
    for valor in (_ids_vigentes if _ids_configurados is None else _ids_configurados)
    if str(valor) in _ids_existentes
]
_metadata_rapida = {
    "titulo": _ident_projeto.get("titulo") or "Memorial de cálculo do projeto industrial",
    "subtitulo": _ident_projeto.get("subtitulo") or SUBTITULO_PADRAO,
    "codigo": _ident_projeto.get("codigo") or projeto["codigo"],
    "revisao": _ident_projeto.get("revisao") or f"{int(projeto.get('revisao', 0)):02d}",
    "responsavel": _ident_projeto.get("responsavel", projeto.get("responsavel", "")),
    "verificador": _ident_projeto.get("verificador", projeto.get("verificador", "")),
    "aprovador": _ident_projeto.get("aprovador", projeto.get("aprovador", "")),
    "situacao": _ident_projeto.get("situacao") or "Para revisão",
    "emissao": _ident_projeto.get("emissao") or date.today().strftime("%d/%m/%Y"),
}

_rapido_anglo = _perfil_rapido == PERFIL_ANGLO
if _rapido_anglo:
    # O que estiver vazio na configuração salva sai com o preenchimento padrão do memorial Anglo.
    _metadata_rapida.update(
        {
            chave: valor
            for chave, valor in mpad.completar("identificacao", _ident_projeto).items()
            if chave in _metadata_rapida and mpad.vazio(_ident_projeto.get(chave))
        }
    )
    _metadata_rapida["anglo"] = mpad.completar("anglo", _config_projeto.get("anglo"))
    _metadata_rapida["contexto_estrutural"] = mpad.completar(
        "contexto_estrutural", _config_projeto.get("contexto_estrutural")
    )
    _metadata_rapida["titulo"] = (
        _metadata_rapida["titulo"]
        if not mpad.vazio(_ident_projeto.get("titulo"))
        else (mpad.padrao("identificacao").get("titulo") or projeto["nome"])
    )
    _metadata_rapida["codigo"] = (
        _metadata_rapida["anglo"].get("numero_anglo") or _metadata_rapida["codigo"]
    )

# ---------------------------------------------------------------------------
# Juntar o projeto
# ---------------------------------------------------------------------------
_quadro_do_projeto = mdp.quadro(projeto, fora=sorted(MODULOS_FORA_DO_MEMORIAL))
_registros_reuniao = {
    str(item.get("id")): item
    for item in projeto.get("registros_tecnicos", [])
    if isinstance(item, dict) and _entra_no_memorial(item) and item.get("id")
}
_pares_repetidos = {
    antigo: novo
    for antigo, novo in mdp.repetidos(list(_registros_reuniao.values())).items()
    if antigo in _registros_reuniao and novo in _registros_reuniao
}
_repetidos = len(_pares_repetidos)
with st.container(border=True):
    st.markdown(
        "##### Juntar o projeto num documento",
        help=(
            "O memorial reúne o que cada página registrou neste projeto, na ordem do projeto — "
            "cargas, vento, barras, pilares, vigas, escadas, ligações, placas de base, fundações "
            "e o modelo em 3D."
        ),
    )
    if _quadro_do_projeto:
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Etapa": linha.etapa,
                        "Grupos identificados": (
                            f"{linha.calculos} grupo(s) · {linha.repetidos} possível(is) repetido(s)"
                            if linha.repetidos
                            else f"{linha.calculos} grupo(s)"
                        ),
                        "Cálculos": " · ".join(linha.titulos) or "—",
                        "Registrado em": linha.ultimo or "—",
                    }
                    for linha in _quadro_do_projeto
                ]
            ),
            hide_index=True,
            width="stretch",
        )
        _faltam = [linha for linha in _quadro_do_projeto if not linha.calculos and linha.pagina]
        if _faltam:
            st.caption(
                ":material/info: Para entrar no memorial, registre em cada página (botão "
                "“Registrar … no projeto ativo”):"
            )
            with st.container(horizontal=True):
                for _linha in _faltam:
                    st.page_link(_linha.pagina, label=_linha.etapa, icon=":material/arrow_outward:")
    else:
        st.caption("Nenhum cálculo registrado ainda neste projeto.")
    _ids_para_superar = []
    if _pares_repetidos:
        st.markdown("**Confira as possíveis duplicatas**")
        st.caption(
            "Marque apenas os registros que o mais novo substitui. Os demais permanecem "
            "vigentes e entram na composição."
        )
        for _antigo, _novo in _pares_repetidos.items():
            _registro_antigo = _registros_reuniao[_antigo]
            _registro_novo = _registros_reuniao[_novo]
            _descricao_antigo = (
                f"{_registro_antigo.get('titulo', 'Cálculo')} · "
                f"{_registro_antigo.get('peca') or 'sem peça'} · "
                f"{str(_registro_antigo.get('criado_em') or '')[:16].replace('T', ' ')}"
            )
            _descricao_novo = (
                f"{_registro_novo.get('titulo', 'Cálculo')} · "
                f"{_registro_novo.get('peca') or 'sem peça'} · "
                f"{str(_registro_novo.get('criado_em') or '')[:16].replace('T', ' ')}"
            )
            if st.checkbox(
                f"Superar {_descricao_antigo}",
                key=f"superar_{projeto['id']}_{_antigo}",
                help=f"O substituto sugerido é {_descricao_novo}.",
            ):
                _ids_para_superar.append(_antigo)
            st.caption(f"Substituto sugerido: {_descricao_novo}")
    if st.button(
        "Juntar cálculos na ordem do projeto"
        + (f" ({_repetidos} possível(is) repetido(s))" if _repetidos else ""),
        icon=":material/merge:",
        key="juntar_projeto",
        disabled=not _quadro_do_projeto,
        help=(
            "Somente as duplicatas marcadas serão superadas. Os registros restantes serão "
            "incluídos na ordem do projeto."
        ),
    ):
        _juntado, _superados, _ordem = mdp.juntar(
            projeto, fora=sorted(MODULOS_FORA_DO_MEMORIAL), ids_a_superar=_ids_para_superar
        )
        _salvar_memorial(
            _juntado,
            motivo=(
                f"Memorial: projeto juntado ({len(_ordem)} cálculo(s), {_superados} "
                "repetido(s) superado(s))"
            ),
        )
        st.session_state.pop(f"composicao_relatorio_{projeto['id']}", None)
        st.toast(
            f"Projeto juntado: {len(_ordem)} cálculo(s) no memorial"
            + (f", {_superados} repetido(s) superado(s)." if _superados else "."),
            icon=":material/merge:",
        )
        st.rerun()

_chave_rapida = f"relatorio_rapido_{projeto['id']}"
with st.container(border=True):
    st.markdown("##### Emitir agora")
    _descricao_config = (
        f"perfil **{_perfil_rapido}**, {len(_secoes_rapidas)} seção(ões) e "
        f"{len(_registros_rapidos)} registro(s)"
    )
    st.caption(
        (
            "Usando a configuração salva deste projeto: "
            if _config_projeto.get("secoes")
            else "Usando o padrão: "
        )
        + _descricao_config
        + ". Para escolher outras seções, registros ou identificação, ajuste "
        "abaixo e use o botão do fim da página."
    )
    if _ids_configurados is not None:
        _ids_omitidos = [item for item in _ids_vigentes if item not in _registros_rapidos]
        if _ids_omitidos:
            _titulos_omitidos = [
                str(_registros_reuniao[item].get("titulo") or "Cálculo")
                for item in _ids_omitidos
                if item in _registros_reuniao
            ]
            st.info(
                f"{len(_ids_omitidos)} cálculo(s) vigente(s) não estão na seleção salva: "
                + "; ".join(_titulos_omitidos[:5])
                + ("; …" if len(_titulos_omitidos) > 5 else "")
                + ". Revise a composição abaixo se desejar incluí-los."
            )
    if st.button(
        "Gerar Word Anglo" if _rapido_anglo else "Gerar Word e PDF com esta configuração",
        type="primary",
        icon=":material/bolt:",
        width="stretch",
        key="gerar_rapido",
        disabled=not bool(_secoes_rapidas),
    ):
        with st.spinner("Montando o memorial…"):
            try:
                if _rapido_anglo:
                    _modelo_rapido = montar_modelo_anglo(
                        projeto, registros_ids=_registros_rapidos, metadata_extra=_metadata_rapida
                    )
                    _word_rapido, _pdf_rapido = gerar_word_anglo(_modelo_rapido), None
                else:
                    _modelo_rapido = montar_modelo_relatorio(
                        projeto,
                        secoes_incluidas=_secoes_rapidas,
                        registros_ids=_registros_rapidos,
                        metadata_extra=_metadata_rapida,
                        somente_capitulos=_so_capitulos_rapido,
                    )
                    _word_rapido = gerar_relatorio_industrial_word(
                        projeto,
                        secoes_incluidas=_secoes_rapidas,
                        registros_ids=_registros_rapidos,
                        metadata_extra=_metadata_rapida,
                        somente_capitulos=_so_capitulos_rapido,
                    )
                    _pdf_rapido = gerar_relatorio_industrial_pdf(
                        projeto,
                        secoes_incluidas=_secoes_rapidas,
                        registros_ids=_registros_rapidos,
                        metadata_extra=_metadata_rapida,
                        somente_capitulos=_so_capitulos_rapido,
                    )
            except Exception as erro:  # noqa: BLE001 - a falha precisa aparecer
                st.exception(erro)
            else:
                _registrar_emissao(
                    projeto,
                    perfil=_perfil_rapido,
                    secoes=(
                        list(_modelo_rapido["capitulos_anglo"])
                        if _rapido_anglo
                        else list(_secoes_rapidas)
                    ),
                    registros_ids=[str(item["id"]) for item in _modelo_rapido["registros"]],
                    metadata=(
                        _metadata_rapida | {"anglo": _modelo_rapido["anglo"]}
                        if _rapido_anglo
                        else _metadata_rapida
                    ),
                    snapshot=_modelo_rapido["snapshot_hash"],
                )
                st.session_state[_chave_rapida] = {
                    "word": _word_rapido,
                    "pdf": _pdf_rapido,
                    "codigo": _metadata_rapida["codigo"],
                    "revisao": _metadata_rapida["revisao"],
                    "snapshot_hash": _modelo_rapido["snapshot_hash"],
                }

    _gerado_rapido = st.session_state.get(_chave_rapida)
    if _gerado_rapido:
        if _rapido_anglo:
            _snapshot_atual_rapido = montar_modelo_anglo(
                projeto, registros_ids=_registros_rapidos, metadata_extra=_metadata_rapida
            )["snapshot_hash"]
        else:
            _snapshot_atual_rapido = montar_modelo_relatorio(
                projeto,
                secoes_incluidas=_secoes_rapidas,
                registros_ids=_registros_rapidos,
                metadata_extra=_metadata_rapida,
                somente_capitulos=_so_capitulos_rapido,
            )["snapshot_hash"]
        if _gerado_rapido.get("snapshot_hash") != _snapshot_atual_rapido:
            st.warning(
                "Os dados ou a configuração salva mudaram desde esta geração rápida. "
                "Gere novamente para obter arquivos atualizados."
            )
        _nome = (
            re.sub(r"[^A-Za-z0-9._-]+", "_", str(_gerado_rapido["codigo"])).strip("_")
            or "memorial_industrial"
        )
        _c1, _c2 = st.columns(2)
        _c1.download_button(
            "Baixar Word editável",
            data=_gerado_rapido["word"],
            file_name=f"{_nome}_R{_gerado_rapido['revisao']}.docx",
            mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            icon=":material/download:",
            type="primary",
            width="stretch",
            key="baixar_rapido_word",
        )
        if _gerado_rapido.get("pdf") and not _rapido_anglo:
            _c2.download_button(
                "Baixar PDF para distribuição",
                data=_gerado_rapido["pdf"],
                file_name=f"{_nome}_R{_gerado_rapido['revisao']}.pdf",
                mime="application/pdf",
                icon=":material/picture_as_pdf:",
                width="stretch",
                key="baixar_rapido_pdf",
            )

st.divider()
st.markdown("### Ajustar a composição")
st.caption(
    "Só é preciso mexer aqui quando o memorial desta emissão for diferente do padrão do projeto."
)

perfil_padrao = projeto.get("configuracao_relatorio", {}).get("perfil", PERFIL_PADRAO)
if perfil_padrao not in PERFIS:
    perfil_padrao = PERFIL_PADRAO
perfil = (
    st.segmented_control(
        "Perfil documental",
        list(PERFIS),
        default=perfil_padrao,
        selection_mode="single",
        key=f"perfil_documental_{projeto['id']}",
        help="O perfil sugere seções; você pode ajustar a seleção antes de gerar.",
    )
    or perfil_padrao
)

somente_capitulos = perfil in PERFIS_SOMENTE_CAPITULOS
perfil_anglo = perfil == PERFIL_ANGLO
if somente_capitulos:
    st.caption(
        ":material/content_paste: Este perfil gera só os capítulos numerados — sem capa, resumo "
        "executivo, controle de revisões nem aprovações —, em títulos e tabelas padrão do Word, "
        "para incluir em outro documento."
    )

chave_perfil = f"perfil_relatorio_anterior_{projeto['id']}"
chave_secoes = f"secoes_relatorio_{projeto['id']}"
if st.session_state.get(chave_perfil) != perfil:
    _secoes_salvas = projeto.get("configuracao_relatorio", {}).get("secoes")
    if (
        chave_perfil not in st.session_state
        and perfil == perfil_padrao
        and _secoes_salvas is not None
    ):
        st.session_state[chave_secoes] = [
            chave for chave in _secoes_salvas if chave in SECOES_RELATORIO
        ]
    else:
        st.session_state[chave_secoes] = PERFIS[perfil]
    st.session_state[chave_perfil] = perfil

if perfil_anglo:
    selecoes = PERFIS[PERFIL_ANGLO]
    st.caption(
        "A sequência de capítulos segue o modelo Anglo. Indique os capítulos não aplicáveis na identificação."
    )
    # Os campos vazios já saem com o padrão; o botão troca todos (inclusive os já escritos) pelo
    # preenchimento padrão do memorial Anglo, para revisar antes de gerar.
    if st.button(
        "Preencher com o padrão do memorial Anglo",
        icon=":material/auto_fix_high:",
        key=f"padrao_anglo_{projeto['id']}",
        help=(
            "Troca os textos da concepção, a identificação do documento e a identificação Anglo "
            "pelo preenchimento padrão (arquivo data/memorial_anglo_padrao.json). Confira e salve "
            "o rascunho ou gere o Word."
        ),
    ):
        _pid = projeto["id"]
        for _chave, _valor in mpad.padrao("contexto_estrutural").items():
            st.session_state[f"contexto_{_chave}_{_pid}"] = _valor
        _ident_padrao = mpad.padrao("identificacao")
        for _chave, _prefixo in (
            ("titulo", "titulo_memorial"),
            ("subtitulo", "subtitulo_memorial"),
            ("codigo", "codigo_memorial"),
            ("revisao", "revisao_memorial"),
            ("responsavel", "responsavel_memorial"),
            ("verificador", "verificador_memorial"),
            ("aprovador", "aprovador_memorial"),
            ("situacao", "situacao_memorial"),
        ):
            if _chave in _ident_padrao:
                st.session_state[f"{_prefixo}_{_pid}"] = _ident_padrao[_chave]
        if _ident_padrao.get("emissao"):
            st.session_state[f"emissao_memorial_{_pid}"] = _data_salva(_ident_padrao["emissao"])
        for _chave, _valor in mpad.padrao("anglo").items():
            if _chave == "finalidade" and _valor not in (*FINALIDADES, "IAP"):
                continue
            if _chave == "nao_aplicaveis":
                _valor = [c for c in _valor if c in OPCIONAIS]
            if _chave == "layout" and _valor not in LAYOUTS_ANGLO:
                continue
            st.session_state[f"anglo_{_chave}_{_pid}"] = _valor
        st.toast("Campos preenchidos com o padrão do memorial Anglo; confira antes de gerar.")
else:
    selecoes = st.multiselect(
        "Seções incluídas",
        options=list(SECOES_RELATORIO),
        format_func=lambda chave: SECOES_RELATORIO[chave],
        key=chave_secoes,
    )

registros = [item for item in projeto.get("registros_tecnicos", []) if _entra_no_memorial(item)]
_fora_do_memorial = len(projeto.get("registros_tecnicos", [])) - len(registros)
config_salva = projeto.get("configuracao_relatorio", {})
ordem_salva = {
    str(valor): indice for indice, valor in enumerate(config_salva.get("ordem_registros", []))
}
componentes_por_id = {
    str(item.get("id")): item
    for item in projeto.get("componentes", [])
    if isinstance(item, dict) and str(item.get("id") or "").strip()
}
linhas_composicao = []
for indice, item in enumerate(registros, start=1):
    integridade = avaliar_integridade_registro(item)
    pecas_vinculadas = [
        rotulo_componente(componentes_por_id[str(valor)])
        for valor in item.get("componentes_ids", []) or []
        if str(valor) in componentes_por_id
    ]
    linhas_composicao.append(
        {
            "id": item["id"],
            "Incluir": item["id"]
            in (_ids_vigentes if _ids_configurados is None else _ids_configurados),
            "Ordem": ordem_salva.get(item["id"], indice - 1) + 1,
            "Peça": item.get("peca") or ", ".join(pecas_vinculadas) or "—",
            "Módulo": item.get("modulo", "Módulo"),
            "Registro": item.get("titulo", "Registro"),
            "Situação": item.get("status", "Pendente"),
            "Integridade (%)": integridade["percentual"],
            "Lacunas": ", ".join(integridade["faltantes"]),
        }
    )
st.markdown("##### Composição e ordem dos capítulos")
st.page_link(
    "app_pages/calculos_manuais.py",
    label="Adicionar ou editar cálculo manual ou externo",
    icon=":material/edit_note:",
)
if _fora_do_memorial:
    st.caption(
        f":material/info: {_fora_do_memorial} registro(s) de Círculo de Mohr ou de casos de "
        "carga não entram no memorial e não aparecem aqui."
    )
if linhas_composicao:
    composicao = st.data_editor(
        pd.DataFrame(linhas_composicao),
        hide_index=True,
        width="stretch",
        disabled=[
            "id",
            "Peça",
            "Módulo",
            "Registro",
            "Situação",
            "Integridade (%)",
            "Lacunas",
        ],
        column_config={
            "id": None,
            "Incluir": st.column_config.CheckboxColumn("Incluir"),
            "Ordem": st.column_config.NumberColumn(
                "Ordem", min_value=1, max_value=max(1, len(registros)), step=1, required=True
            ),
            "Peça": st.column_config.TextColumn(
                width="small", help="Peça do escopo físico à qual o registro está vinculado."
            ),
            "Módulo": st.column_config.TextColumn(width="medium"),
            "Registro": st.column_config.TextColumn(width="large"),
            "Integridade (%)": st.column_config.ProgressColumn(
                min_value=0, max_value=100, format="%d%%"
            ),
            "Lacunas": st.column_config.TextColumn(
                width="large",
                help="Partes do registro que sairão como “[a preencher]” no memorial.",
            ),
        },
        key=f"composicao_relatorio_{projeto['id']}",
    )
    linhas_selecionadas = composicao[composicao["Incluir"]].sort_values(
        ["Ordem", "Peça", "Módulo", "Registro"]
    )
    ids_registros = linhas_selecionadas["id"].astype(str).tolist()
    ordem_todos_registros = (
        composicao.sort_values(["Ordem", "Peça", "Módulo", "Registro"])["id"].astype(str).tolist()
    )
else:
    ids_registros = []
    ordem_todos_registros = []
if not registros:
    st.info(
        "O projeto ainda não possui cálculos registrados. O memorial pode ser emitido como "
        "molde, com a memória de cálculo vazia."
    )

contexto_salvo = config_salva.get("contexto_estrutural") or {}
contexto_estrutural = dict(contexto_salvo)
_base_carregamentos = projeto.get("base_projeto", {}).get("base_carregamentos", "")
if _base_carregamentos:
    contexto_estrutural.setdefault("acoes", _base_carregamentos)
if perfil_anglo:
    contexto_estrutural = mpad.completar("contexto_estrutural", contexto_estrutural)
if "contexto_estrutural" in selecoes:
    with st.expander("Concepção e análise estrutural", expanded=True):
        st.caption(
            "Descreva as decisões do projeto em texto livre. Estes campos aparecem no Word e no "
            "PDF e são guardados ao salvar o rascunho ou gerar os documentos. Os cálculos selecionados fornecem "
            "suas próprias referências e memória; confirme que as combinações abaixo são as "
            "realmente processadas."
        )
        if st.button(
            "Sugerir texto a partir do projeto",
            icon=":material/auto_fix_high:",
            key=f"sugerir_contexto_{projeto['id']}",
            help="Preenche somente campos vazios usando informações registradas neste projeto e nos cálculos selecionados.",
        ):
            from core.rascunho_memorial import sugerir_contexto

            _selecionados_contexto = [
                item for item in registros if str(item.get("id")) in ids_registros
            ]
            _sugestoes = sugerir_contexto(projeto, _selecionados_contexto)
            _aplicadas = 0
            for _chave, _sugestao in _sugestoes.items():
                _chave_widget = f"contexto_{_chave}_{projeto['id']}"
                _atual = st.session_state.get(_chave_widget, contexto_estrutural.get(_chave, ""))
                if not str(_atual or "").strip() and str(_sugestao or "").strip():
                    st.session_state[_chave_widget] = _sugestao
                    _aplicadas += 1
            st.toast(
                f"{_aplicadas} campo(s) vazio(s) sugerido(s) com dados do projeto; revise antes de salvar."
            )
        st.caption(
            "Origem das sugestões: cadastro do projeto e cálculos selecionados. Edite e confira os textos antes da emissão."
        )
        for chave, rotulo, ajuda in (
            (
                "sistema",
                "Sistema estrutural e geometria",
                "Arranjo, dimensões relevantes e elementos resistentes.",
            ),
            (
                "vinculos",
                "Vínculos e condições de contorno",
                "Apoios, ligações, travamentos e hipóteses adotadas.",
            ),
            (
                "acoes",
                "Ações e origem dos carregamentos",
                "Ações consideradas e fonte dos valores, incluindo eventuais imperfeições.",
            ),
            (
                "combinacoes",
                "Combinações consideradas na análise",
                "Identifique as combinações efetivamente processadas e sua origem.",
            ),
            (
                "modelo",
                "Modelo, programa e método de análise",
                "Programa e versão, idealização, método e efeitos considerados.",
            ),
            (
                "servico",
                "Deslocamentos, vibrações e limites de serviço",
                "Critérios e resultados de serviço aplicáveis ao projeto.",
            ),
            (
                "validacao",
                "Conferência do modelo e suas limitações",
                "Equilíbrio, conferências independentes e restrições conhecidas.",
            ),
            (
                "conclusao_geral",
                "Conclusão geral",
                "Síntese técnica do escopo avaliado e das suas condições.",
            ),
            (
                "recomendacoes",
                "Recomendações e pendências",
                "Providências, exclusões e pontos que precisam de definição.",
            ),
        ):
            contexto_estrutural[chave] = st.text_area(
                rotulo,
                value=contexto_estrutural.get(chave, ""),
                help=ajuda,
                key=f"contexto_{chave}_{projeto['id']}",
            )
        faltantes_contexto = [
            rotulo
            for chave, rotulo in (
                ("sistema", "sistema"),
                ("vinculos", "vínculos"),
                ("acoes", "ações"),
                ("combinacoes", "combinações"),
                ("modelo", "modelo"),
                ("servico", "serviço"),
                ("validacao", "conferência"),
                ("conclusao_geral", "conclusão"),
                ("recomendacoes", "recomendações"),
            )
            if not str(contexto_estrutural.get(chave, "")).strip()
        ]
        if faltantes_contexto:
            st.info("A preencher no memorial: " + ", ".join(faltantes_contexto) + ".")

# O que foi usado na última emissão vira o padrão da próxima: redigitar
# título, subtítulo e situação a cada emissão era trabalho repetido que o
# projeto já tinha condições de lembrar.
_identificacao_salva = config_salva.get("identificacao", {})
if perfil_anglo:
    _identificacao_salva = mpad.completar("identificacao", _identificacao_salva)
_situacoes = ["Para revisão", "Para aprovação", "Emitido", "Preliminar"]
_situacao_salva = _identificacao_salva.get("situacao", _situacoes[0])

with st.expander("Identificação e controle do documento", expanded=True):
    if _identificacao_salva:
        st.caption("Campos preenchidos com o que foi usado na última emissão deste projeto.")
    c1, c2 = st.columns([2, 1])
    titulo = c1.text_input(
        "Título",
        value=_identificacao_salva.get("titulo")
        or (projeto["nome"] if perfil_anglo else "Memorial de cálculo do projeto industrial"),
        key=f"titulo_memorial_{projeto['id']}",
    )
    subtitulo = c1.text_input(
        "Subtítulo",
        value=_identificacao_salva.get("subtitulo") or SUBTITULO_PADRAO,
        key=f"subtitulo_memorial_{projeto['id']}",
    )
    codigo_documento = c2.text_input(
        "Código do documento",
        value=_identificacao_salva.get("codigo") or projeto["codigo"],
        key=f"codigo_memorial_{projeto['id']}",
    )
    revisao = c2.text_input(
        "Revisão",
        value=_identificacao_salva.get("revisao") or f"{int(projeto.get('revisao', 0)):02d}",
        key=f"revisao_memorial_{projeto['id']}",
    )
    d1, d2, d3 = st.columns(3)
    responsavel = d1.text_input(
        "Elaborado por",
        value=_identificacao_salva.get("responsavel", projeto.get("responsavel", "")),
        key=f"responsavel_memorial_{projeto['id']}",
    )
    verificador = d2.text_input(
        "Verificado por",
        value=_identificacao_salva.get("verificador", projeto.get("verificador", "")),
        key=f"verificador_memorial_{projeto['id']}",
    )
    aprovador = d3.text_input(
        "Aprovado por",
        value=_identificacao_salva.get("aprovador", projeto.get("aprovador", "")),
        key=f"aprovador_memorial_{projeto['id']}",
    )
    e1, e2 = st.columns(2)
    situacao = e1.selectbox(
        "Situação do documento",
        _situacoes,
        index=_situacoes.index(_situacao_salva) if _situacao_salva in _situacoes else 0,
        key=f"situacao_memorial_{projeto['id']}",
    )
    emissao = e2.date_input(
        "Data de emissão",
        value=_data_salva(_identificacao_salva.get("emissao", "")),
        format="DD/MM/YYYY",
        key=f"emissao_memorial_{projeto['id']}",
    )

    if not (responsavel and verificador and aprovador):
        st.caption(
            ":material/info: Elaborado, verificado e aprovado vêm do cadastro "
            "do projeto. Preencher lá evita redigitar a cada emissão."
        )

config_anglo = dict(config_salva.get("anglo") or {})
if perfil_anglo:
    config_anglo = mpad.completar("anglo", config_anglo)
    with st.expander("Identificação Anglo e finalidade da emissão", expanded=True):
        config_anglo["layout"] = st.selectbox(
            "Formato do memorial Anglo",
            list(LAYOUTS_ANGLO),
            index=int(config_anglo.get("layout") == "completo"),
            format_func=LAYOUTS_ANGLO.__getitem__,
            key=f"anglo_layout_{projeto['id']}",
        )
        st.caption(
            "O Word gerado usa os dados do projeto e apresenta os preenchimentos "
            "do modelo Anglo como referências onde couber. Confirme a aplicabilidade "
            "das referências antes da emissão."
        )
        st.download_button(
            "Baixar modelo de referência rev2",
            data=MODELO_PREENCHIDO.read_bytes(),
            file_name="MODELO - Memoria de Calculo Estruturas Metalicas - rev2.docx",
            mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        )
        for chave, rotulo in (
            ("numero_anglo", "Número do documento Anglo"),
            ("numero_contratada", "Número do documento da contratada"),
            ("fase", "Fase do projeto"),
            ("descricao_revisao", "Descrição da revisão"),
            ("criterio_cliente", "Código do critério do cliente"),
            ("cargo_responsavel", "Cargo de quem elaborou"),
            ("cargo_verificador", "Cargo de quem verificou"),
            ("cargo_aprovador", "Cargo de quem aprova"),
        ):
            config_anglo[chave] = st.text_input(
                rotulo, value=config_anglo.get(chave, ""), key=f"anglo_{chave}_{projeto['id']}"
            )
        finalidade_salva = config_anglo.get("finalidade")
        finalidades = (*FINALIDADES, "IAP") if config_anglo["layout"] == "emissao" else FINALIDADES
        config_anglo["finalidade"] = st.selectbox(
            "Finalidade da emissão",
            finalidades,
            index=finalidades.index(finalidade_salva) if finalidade_salva in finalidades else 0,
            format_func=lambda valor: valor or "A preencher",
            key=f"anglo_finalidade_{projeto['id']}",
        )
        config_anglo["nao_aplicaveis"] = st.multiselect(
            "Capítulos não aplicáveis",
            OPCIONAIS,
            default=[ch for ch in config_anglo.get("nao_aplicaveis", []) if ch in OPCIONAIS],
            format_func=CAPITULOS.__getitem__,
            key=f"anglo_nao_aplicaveis_{projeto['id']}",
        )

metadata = {
    "titulo": titulo,
    "subtitulo": subtitulo,
    "codigo": codigo_documento,
    "revisao": revisao,
    "responsavel": responsavel,
    "verificador": verificador,
    "aprovador": aprovador,
    "situacao": situacao,
    "emissao": emissao.strftime("%d/%m/%Y"),
    "contexto_estrutural": contexto_estrutural,
}
if perfil_anglo:
    metadata["anglo"] = config_anglo
    metadata["codigo"] = config_anglo.get("numero_anglo") or codigo_documento
configuracao_rascunho = dict(config_salva)
configuracao_rascunho.update(
    {
        "perfil": perfil,
        "anglo": config_anglo,
        "secoes": list(selecoes),
        "ordem_registros": ordem_todos_registros,
        "registros_incluidos": list(ids_registros),
        "contexto_estrutural": dict(contexto_estrutural),
        "identificacao": {
            chave: valor
            for chave, valor in metadata.items()
            if chave not in {"contexto_estrutural", "anglo"}
        }
        | {"codigo": codigo_documento},
    }
)
try:
    if perfil_anglo:
        modelo = montar_modelo_anglo(projeto, registros_ids=ids_registros, metadata_extra=metadata)
    else:
        modelo = montar_modelo_relatorio(
            projeto,
            secoes_incluidas=selecoes,
            registros_ids=ids_registros,
            metadata_extra=metadata,
            somente_capitulos=somente_capitulos,
        )
except Exception as _erro:  # noqa: BLE001 - o resto da página precisa continuar explicável
    from core import diagnostico as _dg

    if _dg.levantar_erros():
        raise
    registrar_falha("Memorial · montagem", _erro)
    st.error(
        "Não foi possível montar o memorial com os cálculos selecionados (ref. "
        f"{_dg.referencia_da_falha(_erro)}). Desmarque na composição o último cálculo "
        "registrado e tente de novo; se repetir, informe a referência.",
        icon=":material/error:",
    )
    if st.button("Salvar rascunho", icon=":material/save:", key=f"salvar_rascunho_{projeto['id']}"):
        projeto["configuracao_relatorio"] = configuracao_rascunho
        _salvar_memorial(projeto, motivo="Rascunho da composição do memorial salvo")
        st.toast("Rascunho do memorial salvo, sem gerar ou aprovar documentos.")
    st.stop()

st.subheader("Prévia da composição")
m1, m2, m3, m4 = st.columns(4)
m1.metric("Seções", len(modelo["capitulos_anglo"]) if perfil_anglo else len(selecoes))
m2.metric("Registros anexados", len(ids_registros))
m3.metric(
    "Preenchimento médio",
    f"{round(sum(avaliar_integridade_registro(item)['percentual'] for item in modelo['registros']) / max(len(modelo['registros']), 1))}%",
)
_sintese = modelo["sintese"]
m4.metric("Figuras", contar_imagens(modelo["secoes"]))
st.caption(
    f"Situação declarada pelos módulos: {_sintese['texto']}. "
    f"Snapshot desta composição: `{modelo['snapshot_hash']}`"
)
if modelo["maior_aproveitamento"]:
    st.caption(modelo["maior_aproveitamento"])
incompletos = [
    item for item in modelo["registros"] if avaliar_integridade_registro(item)["percentual"] < 100
]
if incompletos:
    st.info(
        f"{len(incompletos)} registro(s) selecionado(s) têm partes vazias (coluna 'Lacunas'); "
        "elas saem no memorial como “[a preencher]”, para completar no Word."
    )
    with st.expander("Ver lacunas por cálculo"):
        for _indice_incompleto, _incompleto in enumerate(incompletos, start=1):
            _faltantes_registro = avaliar_integridade_registro(_incompleto)["faltantes"]
            st.write(f"{_incompleto.get('titulo', 'Cálculo')}: {', '.join(_faltantes_registro)}.")
            _indice_etapa = mdp.indice_da_etapa(_incompleto)
            _pagina_calculo = (
                mdp.ETAPAS[_indice_etapa].pagina
                if _indice_etapa < len(mdp.ETAPAS)
                else "app_pages/calculos_manuais.py"
            )
            st.page_link(
                _pagina_calculo,
                label=f"Abrir origem do cálculo {_indice_incompleto}",
                icon=":material/arrow_outward:",
            )
with st.expander("Sumário planejado"):
    if perfil_anglo:
        for chave, nome in modelo["capitulos_anglo"].items():
            st.write(nome + (" · Não aplicável" if chave in modelo["omitidos_anglo"] else ""))
            for calculo in modelo["grupos_anglo"][chave]:
                st.caption(calculo["titulo"])
        faltas_capa = [
            chave.replace("_", " ") for chave, valor in modelo["campos_anglo"].items() if not valor
        ]
        if faltas_capa:
            st.caption("Campos a preencher na capa — " + ", ".join(faltas_capa))
    else:
        st.markdown("\n".join(f"- {secao['titulo']}" for secao in modelo["secoes"]))
        if not somente_capitulos:
            st.markdown(f"- {modelo['numero_aprovacoes']}. Aprovações")

if perfil_anglo and modelo.get("fora_do_memorial_anglo"):
    st.info(
        "Ficaram fora do memorial, para não repetir assunto:\n\n"
        + "\n".join(
            f"- **{titulo}**: {motivo}." for titulo, motivo in modelo["fora_do_memorial_anglo"]
        )
    )
if perfil_anglo and modelo["excluidos_anglo"]:
    st.warning(
        "Cálculos em capítulos marcados como não aplicáveis: "
        + ", ".join(modelo["excluidos_anglo"])
    )
if modelo["secoes"]:
    st.markdown("##### Conteúdo do capítulo")
    _indice_previa = st.selectbox(
        "Escolha um capítulo para conferir",
        list(range(len(modelo["secoes"]))),
        format_func=lambda indice: modelo["secoes"][indice]["titulo"],
        key=f"capitulo_previa_{projeto['id']}",
    )
    st.caption(
        "Prévia do conteúdo e da ordem; a paginação e a aparência final são definidas no Word e no PDF."
    )
    mostrar_previa(modelo["secoes"][_indice_previa])

if any(
    configuracao_rascunho.get(chave) != config_salva.get(chave)
    for chave in (
        "perfil",
        "anglo",
        "secoes",
        "ordem_registros",
        "registros_incluidos",
        "contexto_estrutural",
        "identificacao",
    )
):
    st.caption("Há alterações na composição que ainda não foram salvas como rascunho.")
if st.button("Salvar rascunho", icon=":material/save:", key=f"salvar_rascunho_{projeto['id']}"):
    projeto["configuracao_relatorio"] = configuracao_rascunho
    _salvar_memorial(projeto, motivo="Rascunho da composição do memorial salvo")
    st.toast("Rascunho do memorial salvo, sem gerar ou aprovar documentos.")
    st.rerun()

if not selecoes:
    st.warning("Selecione ao menos uma seção antes de gerar o documento.")

chave_arquivos = f"relatorio_gerado_{projeto['id']}"
if st.button(
    "Gerar Word Anglo" if perfil_anglo else "Gerar Word e PDF",
    type="primary",
    icon=":material/docs:",
    disabled=not bool(selecoes),
):
    with st.spinner("Montando o memorial e paginando os documentos..."):
        try:
            if perfil_anglo:
                word, pdf = gerar_word_anglo(modelo), None
            else:
                word = gerar_relatorio_industrial_word(
                    projeto,
                    secoes_incluidas=selecoes,
                    registros_ids=ids_registros,
                    metadata_extra=metadata,
                    somente_capitulos=somente_capitulos,
                )
                pdf = gerar_relatorio_industrial_pdf(
                    projeto,
                    secoes_incluidas=selecoes,
                    registros_ids=ids_registros,
                    metadata_extra=metadata,
                    somente_capitulos=somente_capitulos,
                )
        except Exception as erro:
            st.exception(erro)
        else:
            projeto["configuracao_relatorio"] = configuracao_rascunho
            _registrar_emissao(
                projeto,
                perfil=perfil,
                secoes=list(modelo["capitulos_anglo"]) if perfil_anglo else list(selecoes),
                registros_ids=[str(item["id"]) for item in modelo["registros"]],
                metadata=metadata,
                snapshot=modelo["snapshot_hash"],
            )
            st.session_state[chave_arquivos] = {
                "word": word,
                "pdf": pdf,
                "metadata": metadata,
                "perfil": perfil,
                "secoes": selecoes,
                "registros": ids_registros,
                "snapshot_hash": modelo["snapshot_hash"],
            }
            st.success(
                "Documentos gerados a partir da mesma composição. A geração não aprova o projeto."
            )

arquivos = st.session_state.get(chave_arquivos)
if arquivos:
    _metadata_gerada = arquivos["metadata"]
    if arquivos.get("snapshot_hash") != modelo["snapshot_hash"]:
        st.warning(
            "A composição ou os dados mudaram após a geração. Gere novamente para atualizar os arquivos."
        )
    nome_base = (
        re.sub(r"[^A-Za-z0-9._-]+", "_", str(_metadata_gerada["codigo"])).strip("_")
        or "memorial_industrial"
    )
    d1, d2 = st.columns(2)
    d1.download_button(
        "Baixar Word editável",
        data=arquivos["word"],
        file_name=f"{nome_base}_R{_metadata_gerada['revisao']}.docx",
        mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        icon=":material/download:",
        type="primary",
        width="stretch",
    )
    if arquivos.get("pdf") and not perfil_anglo:
        d2.download_button(
            "Baixar PDF para distribuição",
            data=arquivos["pdf"],
            file_name=f"{nome_base}_R{_metadata_gerada['revisao']}.pdf",
            mime="application/pdf",
            icon=":material/picture_as_pdf:",
            width="stretch",
        )
    st.caption(
        f"Arquivos do snapshot {arquivos.get('snapshot_hash', '')[:16]}… . "
        "Se alterar dados, seleção ou revisão, gere novamente antes de baixar."
    )

st.divider()
_emissoes = [
    item
    for item in projeto.get("configuracao_relatorio", {}).get("emissoes", [])
    if isinstance(item, dict)
]
with st.expander(f"Histórico de emissões ({len(_emissoes)})", expanded=False):
    st.caption(
        "O histórico guarda somente identificação e metadados. Arquivos anteriores não são armazenados para novo download."
    )
    if _emissoes:
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Gerado em": item.get("quando", "")[:16].replace("T", " "),
                        "Documento": f"{item.get('codigo')} R{item.get('revisao')}",
                        "Situação": item.get("situacao"),
                        "Perfil": item.get("perfil"),
                        "Seções": item.get("secoes"),
                        "Registros": item.get("registros"),
                        "Data no documento": item.get("emissao"),
                        "Snapshot": str(item.get("snapshot_hash", ""))[:16],
                    }
                    for item in reversed(_emissoes)
                ]
            ),
            hide_index=True,
            width="stretch",
        )
        st.caption(
            "Dois memoriais com o mesmo snapshot foram gerados a partir dos mesmos dados, seções e registros."
        )
    else:
        st.caption("Nenhum memorial foi gerado ainda para este projeto.")
st.caption(
    "O memorial reúne os cálculos registrados e os dados do projeto. Ele não substitui a "
    "conferência dos cálculos, das normas aplicáveis e dos documentos de entrada, nem a "
    "aprovação do responsável técnico."
)
