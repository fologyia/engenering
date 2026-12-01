"""Importação de remessas do Robot e verificações do modelo ativo."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import replace
from typing import Any

import pandas as pd
import streamlit as st

from components.base_tecnica_ui import gravar_campos_do_projeto
from components.project_tools import botao_registrar_calculo
from components.verification_table import mostrar_tabela_verificacoes
from core import apoios_do_modelo as am
from core import cantoneiras as ct
from core import criterio_anglo as ca
from core import esforcos_modelo as em
from core import load_combinations as comb
from core import plano_de_cargas as pc
from core import reacoes_nas_bases as rb
from core import robot
from core import robot_deslocamentos as rdl
from core import robot_entrada as re_
from core import robot_integracao as ri
from core import section_catalog as sc
from core import verificacao_barras as vb
from core.column_buckling import NORMAS
from core.project_store import CAMPO_GRAVACAO, obter_projeto_ativo
from core.technical_records import criar_registro_tecnico


@st.cache_data(ttl=600, max_entries=12, show_spinner=False)
def _ler_tabelas(nome: str, conteudo: bytes) -> list[robot.Tabela]:
    return robot.ler_tabelas(nome, conteudo)


def _gravar(
    projeto: Mapping[str, Any],
    campos: Mapping[str, Any],
    motivo: str,
    *,
    criar_revisao: bool = False,
) -> None:
    atual = obter_projeto_ativo()
    if atual is None or atual["id"] != projeto["id"]:
        st.error("O projeto ativo mudou. Abra novamente a importação no projeto de destino.")
        return
    if gravar_campos_do_projeto(
        campos, motivo, gravacao_esperada=projeto.get(CAMPO_GRAVACAO), criar_revisao=criar_revisao
    ):
        st.rerun()


def _cabecalho(tabela: robot.Tabela, linha: int) -> list[str]:
    return [str(c or "").strip().casefold() for c in tabela.linhas[linha - 1]]


def _selecionar_tabelas(
    tabelas: Sequence[robot.Tabela],
    chave: str,
    anterior: Mapping[str, Any],
) -> dict[str, robot.Selecao]:
    selecionadas = {}
    for tipo, esquema in robot.ESQUEMAS.items():
        notas = [robot.sugerir_cabecalho(tipo, tabela) for tabela in tabelas]
        perfil = anterior.get(tipo, {})
        candidatas = [
            i for i, nota in enumerate(notas) if nota[0] == len(robot.campos_obrigatorios(tipo))
        ]
        if tipo in ("Esforços", "Reações"):
            # A aba Envoltória/Extremos (>> e <<) não serve; o relatório completo traz as duas.
            candidatas = [i for i in candidatas if not robot.de_extremos(tabelas[i])]
        if tipo == "Casos":
            candidatas = [
                i
                for i in candidatas
                if not {"definicao", "definition", "tipodecombinacao", "combinationtype"}
                & {robot._cabecalho(c) for c in tabelas[i].linhas[-notas[i][1] - 1]}
            ]
        if tipo == "Combinações":
            candidatas = [
                i
                for i in candidatas
                if "combin" in tabelas[i].nome.casefold()
                or {
                    "Definição",
                    "Estado-limite",
                    "Fator",
                }
                & robot.colunas_sugeridas(tipo, tabelas[i].linhas[-notas[i][1] - 1]).keys()
            ]
        # O relatório completo traz a tabela de combinações manuais vazia; a colada tem dados.
        com_dados = [i for i in candidatas if len(tabelas[i].linhas) > -notas[i][1]]
        candidatas = com_dados or candidatas
        correspondentes = (
            {
                i: next(
                    (
                        n
                        for n in range(1, min(len(t.linhas), 30) + 1)
                        if _cabecalho(t, n) == perfil.get("cabecalho")
                    ),
                    None,
                )
                for i, t in enumerate(tabelas)
            }
            if perfil
            else {}
        )
        candidatas = list(
            dict.fromkeys([*candidatas, *(i for i, n in correspondentes.items() if n)])
        )
        variacoes = {}
        for i in candidatas:
            inicio = correspondentes.get(i) or -notas[i][1]
            linhas = tuple(
                tuple(str(c or "").strip() for c in r)
                for r in tabelas[i].linhas[inicio - 1 :]
                if any(r)
            )
            variacoes.setdefault(linhas, i)
        conflito = len(variacoes) > 1
        sugestao = candidatas[0] if candidatas and not conflito else None
        if conflito:
            st.warning(
                f"Há tabelas de {tipo.lower()} com conteúdo ou colunas diferentes. Escolha a fonte."
            )
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "Tabela": tabelas[i].nome,
                            "Linhas": len(linhas) - 1,
                            "Primeira diferença": " / ".join(proxima),
                        }
                        for linhas, i in variacoes.items()
                        for proxima in (
                            next(
                                (
                                    r
                                    for j, r in enumerate(linhas)
                                    if any(j >= len(outra) or outra[j] != r for outra in variacoes)
                                ),
                                (),
                            ),
                        )
                    ]
                ),
                hide_index=True,
            )
        indice = st.selectbox(
            f"Tabela de {tipo.lower()}",
            [None, *range(len(tabelas))],
            index=0 if sugestao is None else sugestao + 1,
            format_func=lambda i: "Selecione" if i is None else tabelas[i].nome,
            key=f"{chave}_{tipo}",
        )
        if indice is None:
            continue
        tabela = tabelas[indice]
        if not tabela.linhas:
            st.warning(f"{tabela.nome} está vazia.")
            continue
        with st.expander(f"Colunas de {tipo.lower()}"):
            id_tabela = f"{chave}_{tipo}_{indice}"
            cabecalho = st.number_input(
                "Linha dos cabeçalhos",
                min_value=1,
                max_value=len(tabela.linhas),
                value=correspondentes.get(indice) or -notas[indice][1],
                key=f"{id_tabela}_cabecalho",
            )
            linha = tabela.linhas[cabecalho - 1]
            colunas = (
                dict(perfil["colunas"])
                if _cabecalho(tabela, cabecalho) == perfil.get("cabecalho")
                else robot.colunas_sugeridas(tipo, linha)
            )
            for coluna in esquema:
                indice_coluna = st.selectbox(
                    coluna.nome,
                    [None, *range(len(linha))],
                    index=colunas[coluna.nome] + 1 if coluna.nome in colunas else 0,
                    format_func=lambda i, linha=linha: (
                        "Sem coluna" if i is None else f"{i + 1} · {linha[i] or 'Sem título'}"
                    ),
                    key=f"{id_tabela}_{cabecalho}_{coluna.nome}",
                )
                if indice_coluna is None:
                    colunas.pop(coluna.nome, None)
                else:
                    colunas[coluna.nome] = indice_coluna
        selecionadas[tipo] = robot.Selecao(tabela, cabecalho, colunas)
    return selecionadas


def _prever(modelo: Mapping[str, Any]) -> None:
    dados = robot.dados_do_modelo(modelo)
    reacoes = rb.montar_do_robot(modelo)
    st.dataframe(
        pd.DataFrame(
            [{"Tipo": tipo, "Tabela usada": a["tabela"]} for tipo, a in modelo["arquivos"].items()]
        ),
        hide_index=True,
    )
    comprimentos = modelo.get("comprimentos_do_robot") or []
    if comprimentos:
        st.caption(
            f"Comprimentos de flambagem de {len(comprimentos)} barra(s) lidos da tabela Membros do "
            "Robot (Ly do Robot = L_x no eixo forte; Lz = L_y). Confira em Perfis e parâmetros."
        )
    superpostas = modelo.get("combinacoes_por_superposicao") or []
    if superpostas:
        st.caption(
            f"{len(superpostas)} combinação(ões) do Robot montada(s) pela definição: soma dos "
            "casos simples multiplicados pelos fatores (análise linear)."
        )
    ignoradas = modelo.get("envoltorias_ignoradas") or []
    if ignoradas:
        st.caption(
            f"Envoltórias do Robot ignoradas ({', '.join(ignoradas)}): a verificação usa cada "
            "combinação, não o máximo e o mínimo."
        )
    st.write(
        f"{len(modelo['nos'])} nós · {len(modelo['barras'])} barras · {len(modelo['casos'])} casos e "
        f"combinações · {sum(len(p) for c in dados.casos.values() for p in c.membros.values())} pontos "
        f"de esforço · {len(reacoes.pes)} nós de apoio"
    )
    amostra = []
    for caso in dados.casos.values():
        for barra, pontos in caso.membros.items():
            amostra.extend(
                [[barra, caso.codigo, p.elemento, p.fim, *p.vetor()] for p in pontos[:8]]
            )
            if len(amostra) >= 8:
                break
        if len(amostra) >= 8:
            break
    st.dataframe(
        pd.DataFrame(
            amostra[:8],
            columns=[
                "Barra",
                "Caso",
                "x/L",
                "Lado",
                "N (kN)",
                "Vy (kN)",
                "Vz (kN)",
                "My (kN·m)",
                "Mz (kN·m)",
                "T (kN·m)",
            ],
        ),
        hide_index=True,
    )
    apoios = am.de_dicionario(modelo["reacoes"])
    reacoes_brutas = [
        [n.no, codigo, *(v / 1000 for v in (*n.forca_N, *n.momento_Nm))]
        for codigo, caso in apoios.casos.items()
        for n in caso.nos[:8]
    ][:8]
    st.dataframe(
        pd.DataFrame(
            reacoes_brutas,
            columns=[
                "Nó",
                "Caso",
                "FX global (kN)",
                "FY global (kN)",
                "FZ global (kN)",
                "MX global (kN·m)",
                "MY global (kN·m)",
                "MZ global (kN·m)",
            ],
        ),
        hide_index=True,
    )
    pendentes = sum(
        not c.perfil or not c.eixo_forte or c.aco not in vb.ACOS for c in dados.membros.values()
    )
    if pendentes:
        st.warning(
            f"{pendentes} barra(s) precisam de confirmação de perfil, material ou eixo forte."
        )
    for aviso in reacoes.faltam:
        st.warning(aviso)


_ICONES_CONFERENCIA = {
    re_.OK: "✅",
    re_.FALTA: "❌",
    re_.RECUSADA: "⛔",
    re_.ATENCAO: "⚠️",
    re_.OPCIONAL: "⚪",
}


def _unidades(anterior: Mapping[str, Any], decimal_virgula: bool, chave: str) -> robot.Unidades:
    """Unidades das colunas sem unidade no cabeçalho (os cabeçalhos do Robot quase sempre dizem)."""
    usadas = anterior.get("unidades", {})

    def escolha(rotulo: str, campo: str, opcoes: Sequence[str], coluna: Any) -> str:
        atual = usadas.get(campo)
        return coluna.selectbox(
            rotulo,
            list(opcoes),
            index=list(opcoes).index(atual) if atual in opcoes else 0,
            key=f"{chave}_u_{campo}",
            help="Vale só para a coluna cujo cabeçalho não traz a unidade.",
        )

    col = st.columns(3)
    return robot.Unidades(
        comprimento=escolha("Coordenadas dos nós", "comprimento", list(robot.COMPRIMENTOS), col[0]),
        posicao=escolha("Posição nas barras", "posicao", robot.POSICOES, col[1]),
        decimal_virgula=col[2].selectbox(
            "Separador decimal",
            [",", "."],
            index=0 if decimal_virgula else 1,
            key=f"{chave}_u_decimal_{int(decimal_virgula)}",
            help="Descoberto pelos números das tabelas; troque só se a prévia sair errada.",
        )
        == ",",
        forca_esforco=escolha("Forças nas barras", "forca_esforco", list(robot.FORCAS), col[0]),
        momento_esforco=escolha(
            "Momentos nas barras", "momento_esforco", list(robot.MOMENTOS), col[1]
        ),
        forca_reacao=escolha("Forças de reação", "forca_reacao", list(robot.FORCAS), col[0]),
        momento_reacao=escolha(
            "Momentos de reação", "momento_reacao", list(robot.MOMENTOS), col[1]
        ),
    )


def _importacao(projeto: Mapping[str, Any], anterior: Mapping[str, Any], chave: str) -> None:
    """Um campo para tudo: o relatório arrastado e as tabelas coladas, reconhecidas pelo
    cabeçalho (``core.robot_entrada``). A pessoa só age quando falta alguma tabela."""
    with st.expander("Enviar a remessa do Robot", expanded=not anterior):
        st.markdown(
            "Arraste o **relatório do Robot** (RTF, HTML, TXT ou XLSX) e **cole as tabelas** que "
            "copiou do Robot (na tabela, Ctrl+A e Ctrl+C). Pode colar várias, uma de cada vez: o "
            "programa reconhece cada uma pelo cabeçalho, não importa a ordem."
        )
        arquivos = st.file_uploader(
            "Relatório e tabelas do Robot",
            type=["rtf", "html", "htm", "txt", "tsv", "csv", "xlsx", "xml"],
            accept_multiple_files=True,
            key=f"{chave}_arquivos",
            help="O relatório completo (Arquivo → Composição de impressão → Salvar) traz quase tudo.",
        )
        chave_lista = f"{chave}_coladas"
        chave_campo = f"{chave}_colar"
        coladas: list[str] = st.session_state.setdefault(chave_lista, [])

        def guardar_colagem() -> None:
            texto = st.session_state.get(chave_campo, "")
            if texto.strip():
                st.session_state[chave_lista] = [*st.session_state.get(chave_lista, []), texto]
            st.session_state[chave_campo] = ""

        st.text_area(
            "Colar tabela do Robot",
            key=chave_campo,
            height=110,
            on_change=guardar_colagem,
            placeholder="Cole aqui (Ctrl+V) e clique fora do campo. Repita para cada tabela.",
            help="Forças da aba Valores, a definição das combinações, reações… qualquer tabela "
            "copiada do Robot. Também vale colar várias de uma vez.",
        )
        tabelas: list[robot.Tabela] = []
        for arquivo in arquivos:
            try:
                tabelas.extend(_ler_tabelas(arquivo.name, arquivo.getvalue()))
            except robot.ImportacaoRobotInvalida as erro:
                st.error(str(erro))
        tabelas_coladas = re_.tabelas_coladas(coladas)
        if coladas:
            for n, texto in enumerate(coladas):
                reconhecidas = [
                    r.tipo for t in re_.tabelas_coladas([texto]) for r in re_.reconhecer(t)
                ]
                col = st.columns([6, 1])
                col[0].caption(
                    f"Colagem {n + 1}: "
                    + (
                        ", ".join(re_.TIPOS[t] for t in reconhecidas)
                        if reconhecidas
                        else "não reconhecida (confira se o cabeçalho foi copiado)"
                    )
                )
                if col[1].button("Remover", key=f"{chave}_remover_{n}", icon=":material/close:"):
                    st.session_state[chave_lista] = [c for k, c in enumerate(coladas) if k != n]
                    st.rerun()
        tabelas.extend(tabelas_coladas)
        if not tabelas:
            return
        forcar: dict[str, str] = st.session_state.setdefault(f"{chave}_forcar", {})
        remessa = re_.analisar(tabelas, forcar)
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "": _ICONES_CONFERENCIA[i.estado],
                        "Tabela": i.rotulo,
                        "Veio de": i.fonte or "—",
                        "Linhas": str(i.linhas) if i.linhas else "—",
                        "O que fazer": i.mensagem or ("" if i.estado == re_.OK else "Opcional."),
                    }
                    for i in remessa.conferencia
                ]
            ),
            hide_index=True,
            column_config={"O que fazer": st.column_config.TextColumn(width="large")},
        )
        for aviso in remessa.avisos:
            st.warning(aviso)
        if remessa.ignoradas:
            st.caption(
                f"{len(remessa.ignoradas)} tabela(s) do relatório que a importação não usa "
                "(seções, materiais, tensões…) ficaram de fora."
            )

        selecoes = remessa.selecoes()
        with st.expander("Ajustes avançados"):
            st.caption("Só se a escolha automática não servir.")
            for tipo, escolhida in remessa.escolhidas.items():
                opcoes = [escolhida, *remessa.alternativas.get(tipo, ())]
                if len(opcoes) < 2:
                    continue
                nomes = [o.tabela.nome for o in opcoes]
                pedida = st.selectbox(
                    f"Fonte de {re_.TIPOS[tipo].lower()}",
                    nomes,
                    key=f"{chave}_fonte_{tipo}",
                    help="Fica a mais completa; troque aqui para usar outra.",
                )
                if pedida != escolhida.tabela.nome:
                    forcar[tipo] = pedida
                    st.rerun()
            unidades = _unidades(anterior, remessa.decimal_virgula, chave)
            if st.toggle(
                "Escolher tabelas e colunas à mão",
                key=f"{chave}_manual",
                help="Mostra a escolha tabela a tabela e coluna a coluna.",
            ):
                selecoes = _selecionar_tabelas(
                    tabelas, f"{chave}_manual_sel", anterior.get("mapeamento", {})
                )
        col = st.columns(2)
        nome = col[0].text_input(
            "Nome do modelo",
            value=anterior.get("nome") or "Modelo do Robot",
            key=f"{chave}_nome",
            help="O mesmo nome a cada revisão: o programa reaproveita os perfis e travamentos.",
        )
        revisao = col[1].text_input(
            "Revisão",
            value=re_.proxima_revisao(anterior.get("revisao", "")) if anterior else "A",
            key=f"{chave}_revisao",
            help="Sugerida a seguinte à gravada.",
        )
        st.caption(
            "Forças, reações e deslocamentos da aba Valores; reações nos eixos globais, com Z "
            "para cima. A aba de extremos (>> e <<) o programa recusa sozinho."
        )
        if st.button(
            "Conferir e salvar",
            type="primary",
            disabled=not remessa.completa,
            icon=":material/save:",
            key=f"{chave}_salvar",
            help="Lê as tabelas, monta as combinações e grava a remessa no projeto.",
        ):
            try:
                modelo = robot.importar(selecoes, unidades, nome, revisao, anterior=anterior)
            except robot.ImportacaoRobotInvalida as erro:
                st.error(str(erro))
                return
            modelo["mapeamento"] = {
                tipo: {"cabecalho": _cabecalho(s.tabela, s.cabecalho), "colunas": dict(s.colunas)}
                for tipo, s in selecoes.items()
            }
            if (
                robot.ativo(projeto)
                and modelo["assinatura"] == anterior.get("assinatura")
                and all(modelo.get(k) == anterior.get(k) for k in ("cargas", "apoios_robot"))
            ):
                st.info("Esta remessa já está gravada neste projeto.")
                return
            st.session_state[chave_lista] = []
            _gravar(
                projeto,
                {robot.CAMPO: modelo, robot.CAMPO_ORIGEM: robot.ROBOT},
                f"Modelo Robot · {modelo['nome']} · revisão {modelo['revisao']}",
                criar_revisao=True,
            )


def _casos(
    projeto: Mapping[str, Any], modelo: Mapping[str, Any], plano: pc.PlanoDeCargas, chave: str
) -> None:
    with st.expander("Casos e combinações", expanded=True):
        st.caption(
            "As barras são verificadas com as combinações já calculadas no Robot. Confira o "
            "estado-limite de cada combinação (ELU, ELS…) e o tipo de análise."
        )
        avancado = st.toggle(
            "Avançado: combinar os casos simples no Toolkit, pelo Plano de cargas",
            value=modelo["origem_combinacoes"] == robot.TOOLKIT,
            key=f"{chave}_avancado",
            help="Só quando as combinações do Robot não servirem. Cada caso simples linear do "
            "Robot precisa ser ligado à ação correspondente do Plano de cargas.",
        )
        origem = robot.TOOLKIT if avancado else robot.ROBOT
        tabela = pd.DataFrame(
            [
                {
                    "ID Robot": codigo,
                    "Tipo": c["tipo"],
                    "Nome": c["nome"],
                    "Análise no Robot": c.get("analise_robot", ""),
                    "Análise": c["analise"],
                    "Estado-limite": c["estado"],
                    "Ação no plano": c["codigo_plano"],
                }
                for codigo, c in modelo["casos"].items()
                if "/" not in codigo or codigo.split("/")[0] not in modelo["casos"]
            ]
        )
        sem_estado = sorted(
            c["nome"]
            for k, c in modelo["casos"].items()
            if c["tipo"] == "Combinações" and not c["estado"] and "/" not in k
        )
        if sem_estado:
            st.warning(
                f"Defina o estado-limite de {', '.join(sem_estado)} na tabela abaixo. As "
                "componentes de uma combinação automática (ELU/1, ELU/2…) seguem a linha dela."
            )
        if not avancado:
            tabela = tabela.drop(columns=["Ação no plano"])
        editada = st.data_editor(
            tabela,
            hide_index=True,
            disabled=["ID Robot", "Tipo", "Nome", "Análise no Robot"],
            key=f"{chave}_casos_{int(avancado)}",
            column_config={
                "Análise": st.column_config.SelectboxColumn(options=list(robot.ANALISES)),
                "Estado-limite": st.column_config.SelectboxColumn(
                    options=["", *comb.TODOS_OS_ESTADOS]
                ),
                "Ação no plano": st.column_config.SelectboxColumn(options=["", *plano.codigos]),
            },
        )
        if st.button(
            "Salvar classificação dos casos", icon=":material/save:", key=f"{chave}_casos_salvar"
        ):
            ajustes = {
                r["ID Robot"]: {
                    "analise": r["Análise"] or "",
                    "estado": r["Estado-limite"] or "",
                    "codigo_plano": (
                        r["Ação no plano"]
                        if avancado
                        else modelo["casos"][r["ID Robot"]]["codigo_plano"]
                    )
                    or "",
                }
                for r in editada.to_dict("records")
            }
            try:
                novo = robot.atualizar_casos(modelo, ajustes, origem)
            except robot.ImportacaoRobotInvalida as erro:
                st.error(str(erro))
            else:
                if novo != modelo:
                    _gravar(
                        projeto,
                        {robot.CAMPO: novo},
                        "Robot: classificação dos casos e origem das combinações",
                    )


def _barras(
    projeto: Mapping[str, Any], modelo: Mapping[str, Any], dados: em.EsforcosDoModelo, chave: str
) -> None:
    with st.expander("Perfis e parâmetros de verificação"):
        linhas = []
        for barra, ficha in modelo["barras"].items():
            cfg = dados.membros[barra]
            n1, n2 = ficha["nos"]
            linhas.append(
                {
                    "Barra": barra,
                    "Seção no Robot": ficha["secao"],
                    "Material no Robot": ficha["material"],
                    "L (m)": math.dist(modelo["nos"][str(n1)], modelo["nos"][str(n2)]),
                    "Perfil": cfg.perfil,
                    "Aço": cfg.aco if cfg.aco in vb.ACOS else "",
                    "Tipo": cfg.tipo,
                    "Eixo forte": cfg.eixo_forte,
                    "Lx (m)": cfg.lx_m,
                    "Ly (m)": cfg.ly_m,
                    "Lb (m)": cfg.lb_m,
                }
            )
        st.caption(
            "Confirme o eixo forte nos eixos locais do Robot. Momento 1 corresponde a MY e Momento 2 a MZ."
        )
        comprimentos = ("Lx (m)", "Ly (m)", "Lb (m)")
        editadas = st.data_editor(
            pd.DataFrame(linhas).astype(dict.fromkeys(comprimentos, "Float64")),
            hide_index=True,
            disabled=["Barra", "Seção no Robot", "Material no Robot", "L (m)"],
            key=f"{chave}_barras",
            column_config={
                "Perfil": st.column_config.SelectboxColumn(
                    options=["", *sc.listar_perfis(), *ct.CATALOGO_CANTONEIRAS]
                ),
                "Aço": st.column_config.SelectboxColumn(options=["", *vb.ACOS]),
                "Tipo": st.column_config.SelectboxColumn(options=list(em.TIPOS_DE_BARRA)),
                "Eixo forte": st.column_config.SelectboxColumn(
                    options=["", em.EIXO_M1, em.EIXO_M2]
                ),
                **{
                    c: st.column_config.NumberColumn(min_value=0.001, format="%.3f")
                    for c in comprimentos
                },
            },
        )
        norma = st.selectbox(
            "Norma", list(NORMAS), index=list(NORMAS).index(dados.norma), key=f"{chave}_norma"
        )
        st.caption(
            "Parâmetros por tipo aplicados quando o comprimento correspondente da barra fica vazio."
        )
        parametros = st.data_editor(
            pd.DataFrame(
                [
                    {
                        "Tipo": t,
                        "Lx (m)": p.lx_m,
                        "Ly (m)": p.ly_m,
                        "Lb (m)": p.lb_m,
                        "Cb": p.cb,
                        "B₂": p.b2,
                    }
                    for t in em.TIPOS_DE_BARRA
                    for p in (dados.parametros_do_tipo(t),)
                ]
            ).astype(dict.fromkeys(comprimentos, "Float64")),
            hide_index=True,
            disabled=["Tipo"],
            key=f"{chave}_params",
            column_config={
                c: st.column_config.NumberColumn(min_value=0.001, format="%.3f")
                for c in ("Lx (m)", "Ly (m)", "Lb (m)", "Cb", "B₂")
            },
        )

        def comprimento(valor: Any) -> float | None:
            return None if pd.isna(valor) else float(valor)

        if st.button(
            "Salvar parâmetros das barras", icon=":material/save:", key=f"{chave}_barras_salvar"
        ):
            membros = {
                r["Barra"]: em.ConfiguracaoDoMembro(
                    perfil=r["Perfil"] or "",
                    tipo=r["Tipo"] or "—",
                    eixo_forte=r["Eixo forte"] or "",
                    aco=r["Aço"] or robot.aco_do_robot(modelo["barras"][r["Barra"]]["material"]),
                    lx_m=comprimento(r["Lx (m)"]),
                    ly_m=comprimento(r["Ly (m)"]),
                    lb_m=comprimento(r["Lb (m)"]),
                )
                for r in editadas.to_dict("records")
            }
            novos = {
                r["Tipo"]: replace(
                    dados.parametros_do_tipo(r["Tipo"]),
                    lx_m=comprimento(r["Lx (m)"]),
                    ly_m=comprimento(r["Ly (m)"]),
                    lb_m=comprimento(r["Lb (m)"]),
                    cb=comprimento(r["Cb"]) or 1.0,
                    b2=comprimento(r["B₂"]) or 1.0,
                )
                for r in parametros.to_dict("records")
            }
            novo = robot.com_configuracao(
                modelo, replace(dados, membros=membros, parametros=novos, norma=norma)
            )
            if novo != modelo:
                _gravar(projeto, {robot.CAMPO: novo}, "Robot: parâmetros das barras")


def _relatorio(projeto: Mapping[str, Any], modelo: Mapping[str, Any], chave: str) -> None:
    with st.expander("Relatório do Robot no memorial"):
        atual = modelo.get("relatorio", {})
        documentos = [
            {c: str(doc[c]) for c in ("codigo", "titulo", "revisao")}
            for doc in projeto.get("anexos", [])
            if all(doc.get(c) for c in ("codigo", "titulo", "revisao"))
        ]
        opcoes = [{}] + documentos
        if atual and atual not in documentos:
            opcoes.append(atual)
        i = st.selectbox(
            "Documento de entrada da revisão",
            list(range(len(opcoes))),
            index=opcoes.index(atual),
            format_func=lambda i: (
                f"{opcoes[i]['codigo']} · {opcoes[i]['titulo']} · revisão {opcoes[i]['revisao']}"
                if i
                else "Selecione um documento"
            ),
            key=f"{chave}_relatorio",
        )
        st.page_link(
            "app_pages/gestao_projetos.py",
            label="Cadastrar documento de entrada",
            icon=":material/description:",
            query_params={"vista": "Projeto", "aba": "documentos"},
        )
        if st.button("Salvar referência", disabled=opcoes[i] == atual, icon=":material/link:"):
            _gravar(
                projeto,
                {robot.CAMPO: {**modelo, "relatorio": opcoes[i]}},
                "Robot: referência do relatório",
            )


def _verificacoes(
    projeto: Mapping[str, Any],
    modelo: Mapping[str, Any],
    dados: em.EsforcosDoModelo,
    plano: pc.PlanoDeCargas,
    chave: str,
) -> None:
    st.subheader("Envoltória e verificação das barras")
    st.caption(f"Origem das combinações gravada no projeto · {modelo['origem_combinacoes']}")
    estados = st.multiselect(
        "Estados-limite",
        list(comb.TODOS_OS_ESTADOS),
        default=[comb.ELU_NORMAL],
        key=f"{chave}_estados",
    )
    ultimos = [e for e in estados if e in comb.COMBINACOES_ULTIMAS]
    try:
        preparo = robot.preparar_combinacoes(modelo, dados, plano, estados)
    except robot.ImportacaoRobotInvalida as erro:
        st.warning(str(erro))
        return
    resultado = em.envoltoria(dados, plano, estados, preparo=preparo)
    st.dataframe(
        pd.DataFrame(em.linhas_da_envoltoria(dados, resultado), columns=em.COLUNAS_ENVOLTORIA),
        hide_index=True,
    )
    st.download_button(
        "Baixar envoltória (CSV)", em.csv_da_envoltoria(dados, resultado), "envoltoria_robot.csv"
    )
    if not ultimos:
        st.info("Selecione um ELU para verificar a resistência das barras.")
        return
    preparo_elu = (
        preparo if ultimos == estados else robot.preparar_combinacoes(modelo, dados, plano, ultimos)
    )
    barras, avisos = vb.verificar_barras(dados, plano, ultimos, preparo=preparo_elu)
    for aviso in avisos:
        st.warning(aviso)
    st.dataframe(pd.DataFrame(vb.linhas_da_tabela(barras), columns=vb.COLUNAS), hide_index=True)
    from components.figuras_do_modelo_ui import mostrar_aproveitamento

    mostrar_aproveitamento(
        modelo, {r.membro: r.aproveitamento for r in barras if r.aproveitamento is not None}
    )
    st.download_button(
        "Baixar verificação das barras (CSV)", vb.csv_das_barras(barras), "barras_robot.csv"
    )
    verificadas = {r.membro: r for r in barras if r.linhas}
    if verificadas:
        barra = st.selectbox("Ver o cálculo da barra", list(verificadas), key=f"{chave}_detalhe")
        mostrar_tabela_verificacoes(list(verificadas[barra].linhas))
    origem = ri.fonte(projeto)
    governantes = []
    for barra in barras:
        for nome, ponto, vetor in (preparo_elu.resultados or {}).get(barra.membro, ()):
            if (nome, ponto) == (barra.combinacao, barra.ponto):
                b2 = (
                    1.0
                    if nome in preparo_elu.segunda_ordem
                    else dados.parametros_do_tipo(
                        dados.membros[barra.membro].tipo,
                    ).b2
                )
                governantes.append(
                    {
                        "combinacao": nome,
                        "posicao": f"Barra {barra.membro} · {ponto}",
                        "b2": b2,
                        "vetor": [b2 * v for v in vetor],
                    }
                )
                break
    origem["esforcos"] = governantes
    botao_registrar_calculo(
        ri.registrar(vb.registro_das_barras(barras, dados, ultimos, preparo=preparo_elu), origem),
        key=f"{chave}_registrar",
        identificar_peca=False,
    )


def cabecalho_do_modelo(modelo: Mapping[str, Any]) -> None:
    st.subheader(f"{modelo['nome']} · revisão {modelo['revisao']}")


def mostrar_envio(projeto: Mapping[str, Any]) -> None:
    """Enviar do Robot: tabelas ou nota de cálculo, casos, barras e relatório."""
    chave = f"robot_{projeto['id']}"
    modelo = robot.modelo_do_projeto(projeto)
    _importacao(projeto, modelo, chave)
    if not modelo:
        return
    if not robot.ativo(projeto):
        st.info("Há uma remessa do Robot gravada, mas o projeto está usando o SolidWorks.")
        if st.button("Usar o Robot neste projeto", icon=":material/swap_horiz:"):
            _gravar(projeto, {robot.CAMPO_ORIGEM: robot.ROBOT}, "Modelo ativo: Autodesk Robot")
        return
    cabecalho_do_modelo(modelo)
    with st.expander("Resumo da remessa gravada"):
        _prever(modelo)
    dados = robot.dados_do_modelo(modelo)
    plano = pc.plano_do_projeto(projeto)
    chave = f"{chave}_{projeto.get(CAMPO_GRAVACAO)}"
    _casos(projeto, modelo, plano, chave)
    _barras(projeto, modelo, dados, chave)
    _relatorio(projeto, modelo, chave)
    from components.figuras_do_modelo_ui import mostrar_figuras_do_modelo

    mostrar_figuras_do_modelo(modelo)
    st.page_link(
        "app_pages/esforcos_modelo.py",
        label="Verificar as barras",
        icon=":material/fact_check:",
    )
    st.page_link(
        "app_pages/reacoes_nas_bases.py",
        label="Reações nas bases",
        icon=":material/foundation:",
    )


def mostrar_esforcos(projeto: Mapping[str, Any]) -> None:
    """Esforços do modelo com o Robot ativo: envoltória e verificação das barras."""
    modelo = robot.modelo_do_projeto(projeto)
    cabecalho_do_modelo(modelo)
    st.page_link(
        "app_pages/enviar_do_robot.py",
        label="Enviar nova revisão, casos e perfis das barras",
        icon=":material/publish:",
    )
    dados = robot.dados_do_modelo(modelo)
    plano = pc.plano_do_projeto(projeto)
    chave = f"robot_{projeto['id']}_{projeto.get(CAMPO_GRAVACAO)}"
    _verificacoes(projeto, modelo, dados, plano, chave)
    _deslocamentos(projeto, modelo, dados, chave)


def _limite(nome: str, opcoes: Sequence[ca.LimiteDeDeslocamento], padrao: str, chave: str):
    return st.selectbox(
        nome,
        list(opcoes),
        index=next((i for i, o in enumerate(opcoes) if o.descricao == padrao), 0),
        format_func=lambda o: (
            f"{o.descricao} · {o.texto}" + (f" ({o.condicao})" if o.condicao else "")
        ),
        key=chave,
        help="Limites de deslocamento do critério Anglo (Tabelas 3 e 4).",
    )


def _deslocamentos(
    projeto: Mapping[str, Any], modelo: Mapping[str, Any], dados: em.EsforcosDoModelo, chave: str
) -> None:
    st.subheader("Deslocamentos em serviço (ELS)")
    familias = rdl.familias_de_servico(modelo)
    if not familias:
        st.info(
            "Envie a tabela de Deslocamentos dos nós (aba Valores) e, para a flecha das vigas, a "
            "de Deflexões das barras, com os casos simples e a definição das combinações."
        )
        return
    padrao = next((f for f, n in familias.items() if n.casefold().startswith(("els", "sls"))), None)
    familia = st.selectbox(
        "Combinações de serviço",
        list(familias),
        index=list(familias).index(padrao) if padrao else 0,
        format_func=lambda f: f"{familias[f]} (todas as componentes)",
        key=f"{chave}_els_familia",
        help="Família de combinações do Robot usada para os deslocamentos (em geral a ELS).",
    )
    col = st.columns(2)
    with col[0]:
        lim_h = _limite(
            "Limite horizontal dos pilares",
            ca.DESLOCAMENTOS_HORIZONTAIS,
            "Colunas ao nível das plataformas de equipamentos",
            f"{chave}_els_h",
        )
    with col[1]:
        lim_v = _limite(
            "Limite vertical das vigas",
            ca.DESLOCAMENTOS_VERTICAIS,
            "Vigas de piso principais",
            f"{chave}_els_v",
        )
    horizontais = rdl.horizontais(modelo, familia, lim_h)
    vigas = [b for b, c in dados.membros.items() if c.tipo == "Viga"]
    verticais = rdl.flechas(modelo, familia, lim_v, vigas)
    tabelas = []
    if horizontais:
        st.markdown(f"**Deslocamento horizontal dos nós** · {lim_h.texto}, H acima da base")
        st.dataframe(
            pd.DataFrame(rdl.linhas_da_tabela(horizontais[:30]), columns=rdl.CABECALHOS),
            hide_index=True,
        )
        tabelas.append(
            {
                "legenda": f"Deslocamento horizontal dos nós ({familias[familia]}), limite "
                f"{lim_h.texto} — {lim_h.descricao}.",
                "cabecalhos": rdl.CABECALHOS,
                "linhas": rdl.linhas_da_tabela(horizontais[:15]),
            }
        )
    if verticais:
        st.markdown(f"**Flecha das vigas** · {lim_v.texto}, relativa à corda da barra")
        st.dataframe(
            pd.DataFrame(rdl.linhas_da_tabela(verticais[:30]), columns=rdl.CABECALHOS),
            hide_index=True,
        )
        tabelas.append(
            {
                "legenda": f"Flecha das vigas ({familias[familia]}), limite {lim_v.texto} — "
                f"{lim_v.descricao}. L é o comprimento da barra no modelo.",
                "cabecalhos": rdl.CABECALHOS,
                "linhas": rdl.linhas_da_tabela(verticais[:15]),
            }
        )
    elif vigas:
        st.caption(
            "Para a flecha das vigas, envie a tabela Deflexões do Robot (Resultados → Deflexões, aba "
            "Valores, com as envoltórias ELS+ e ELS−): os deslocamentos dos nós não mostram o meio "
            "do vão."
        )
    if not tabelas:
        return
    todas = [*horizontais, *verticais]
    reprovadas = [r for r in todas if r.status != rdl.OK]
    registro = criar_registro_tecnico(
        modulo="Deslocamentos em serviço",
        modulo_id="deslocamentos_robot",
        titulo="Deslocamentos em serviço do modelo do Robot",
        status="Não atende" if reprovadas else "Atende",
        resumo=f"{len(todas)} elemento(s) verificados, {len(reprovadas)} acima do limite.",
        entradas={
            "combinacoes_servico": familias[familia],
            "limite_horizontal": f"{lim_h.descricao} · {lim_h.texto}",
            "limite_vertical": f"{lim_v.descricao} · {lim_v.texto}",
        },
        resultados={"tabelas_memorial": tabelas},
        metodo="Maior deslocamento entre as combinações de serviço do Robot; flecha relativa à "
        "corda da barra; limites do critério Anglo (Tabelas 3 e 4).",
    )
    botao_registrar_calculo(
        ri.registrar(registro, ri.fonte(projeto, finalidade="deslocamentos")),
        key=f"{chave}_registrar_els",
        identificar_peca=False,
    )


def mostrar_fundacoes(projeto: Mapping[str, Any]) -> None:
    """Reações nas bases com o Robot ativo: o mesmo roteiro da página do SolidWorks — o que vai
    para o engenheiro civil, o padrão de eixos, as reações (ação e reação), a planta de cada caso,
    o modelo 3D com os pés, o Excel com a aba Desenhos e o registro no projeto."""
    from components.figuras import mostrar_figura
    from components.figuras_do_modelo_ui import _bases, _chave
    from components.reacoes_nas_bases_help import AJUDA, AJUDA_ROBOT
    from core import cena_3d as c3
    from core import desenho_eixos_fundacao as de
    from core.desenho_reacoes import figura_das_reacoes

    modelo = robot.modelo_do_projeto(projeto)
    plano = pc.plano_do_projeto(projeto)
    reacoes = rb.montar_do_robot(modelo)
    eixos = rb.EIXOS_FUNDACAO
    casos_robot = modelo.get("casos") or {}

    def nome_do_caso(codigo: str) -> str:
        caso = casos_robot.get(codigo) or {}
        partes = [str(caso.get("legenda") or "").strip(), str(caso.get("nome") or "").strip()]
        nome = " – ".join(dict.fromkeys(p for p in partes if p))
        return f"{codigo} · {nome}" if nome else str(codigo)

    # ======================================================== o que vai
    with st.container(border=True):
        st.subheader("O que vai para o engenheiro civil", help=AJUDA["sec_resumo"])
        st.caption(f"Modelo do Autodesk Robot: **{modelo['nome']}** · revisão {modelo['revisao']}")
        sem_analise = sum(1 for t in reacoes.faltam if "tipo de análise" in t)
        colunas = st.columns(4)
        colunas[0].metric("Pés", len(reacoes.pes), help=AJUDA_ROBOT["res_pes"])
        colunas[1].metric("Casos", len(reacoes.casos), help=AJUDA_ROBOT["res_casos"])
        colunas[2].metric(
            "Valores (pé × caso)", len(reacoes.acoes), help=AJUDA_ROBOT["res_valores"]
        )
        colunas[3].metric(
            "Casos sem análise confirmada", sem_analise, help=AJUDA_ROBOT["res_sem_analise"]
        )
        st.caption(rb.NOTA_COMBINACOES)
        if reacoes.faltam:
            st.error(
                "**Antes de mandar ao engenheiro civil, corrija** — estes problemas mudam as "
                "reações (o Excel sai marcado como PRELIMINAR):\n\n"
                + "\n".join(f"- {t}" for t in reacoes.faltam)
                + "\n\nO tipo de análise de cada caso e a tabela Reações ficam em Enviar do Robot.",
                icon=":material/error:",
            )
            st.page_link(
                "app_pages/enviar_do_robot.py",
                label="Enviar do Robot",
                icon=":material/publish:",
            )
        elif reacoes.acoes:
            st.success(
                "Nada pendente que mude as reações: todos os casos simples têm a análise "
                "confirmada e a reação de todos os nós de apoio.",
                icon=":material/verified:",
            )
        for texto in reacoes.avisos:
            st.info(texto, icon=":material/info:")
    if not reacoes.acoes:
        st.info(
            "Importe as reações e confirme o tipo de análise dos casos simples em Enviar do Robot.",
            icon=":material/upload_file:",
        )
        st.page_link(
            "app_pages/enviar_do_robot.py", label="Enviar do Robot", icon=":material/publish:"
        )
        return

    # ======================================================== eixos e projeto
    figura_eixos = de.figura_dos_eixos("Z", programa="Autodesk Robot")
    try:
        figura_projeto = de.figura_do_projeto_robot(modelo, reacoes)
    except (ArithmeticError, ValueError, KeyError, TypeError):
        figura_projeto = None

    def _figuras_do_excel() -> list[tuple[str, bytes]]:
        figuras = [("Padrão de eixos", de.png_para_o_excel(figura_eixos))]
        if figura_projeto is not None:
            figuras.append(("O projeto e os pés", de.png_para_o_excel(figura_projeto)))
        for png, legenda in _bases(_chave(modelo), modelo):
            figuras.append((legenda.split(":")[0] or "Plano de bases", png))
        for caso in reacoes.casos:
            planta = figura_das_reacoes(reacoes, caso, nome_do_caso(caso))
            if planta is not None and planta.png:
                figuras.append(
                    (
                        f"Ação da estrutura na fundação — {nome_do_caso(caso)}",
                        de.png_para_o_excel(planta),
                    )
                )
        return [(titulo, png) for titulo, png in figuras if png]

    with st.container(border=True):
        st.subheader("Padrão de eixos", help=AJUDA_ROBOT["sec_eixos"])
        st.caption(
            "A referência para ler tudo nesta página: a tabela, a planta de cada caso, o modelo "
            "3D e o Excel usam estes mesmos eixos — os globais do Robot, sem troca (vai junto no "
            "Excel, aba Desenhos)."
        )
        mostrar_figura(figura_eixos)
        st.download_button(
            "Baixar o padrão de eixos (PNG)",
            data=figura_eixos.png,
            file_name="padrao_de_eixos.png",
            mime="image/png",
            icon=":material/download:",
            key="rb_robot_png_eixos",
            help=AJUDA["btn_png_eixos"],
            disabled=not figura_eixos.png,
        )

    # ======================================================== as reações
    with st.container(border=True):
        st.subheader("Reações de cada pé, caso a caso", help=AJUDA["sec_reacoes"])
        st.caption(rb.convencao(reacoes, eixos) + " Os sentidos estão na figura Padrão de eixos.")
        tabela = rb.linhas(reacoes, plano, eixos)
        titulo_reacao, texto_reacao = rb.descricao_da_reacao(reacoes)
        aba_acao, aba_reacao = st.tabs(
            [":material/south: Ação na fundação", ":material/north: Reação no apoio"]
        )
        with aba_acao:
            st.markdown(f"**{rb.GRUPO_ACAO}**", help=AJUDA["tab_acao"])
            st.caption(rb.EXPLICA_ACAO)
            cabecalho = rb.colunas(reacoes, eixos)
            st.dataframe(
                pd.DataFrame(tabela, columns=cabecalho),
                hide_index=True,
                width="stretch",
                column_config={
                    c: st.column_config.NumberColumn(format="%.3f") for c in cabecalho if "(kN" in c
                },
            )
        with aba_reacao:
            st.markdown(f"**{titulo_reacao}**", help=AJUDA_ROBOT["tab_reacao"])
            st.caption(texto_reacao)
            cabecalho_r = rb.colunas_da_reacao(reacoes, eixos)
            st.dataframe(
                pd.DataFrame(rb.linhas_da_reacao(reacoes, plano, eixos), columns=cabecalho_r),
                hide_index=True,
                width="stretch",
                column_config={
                    c: st.column_config.NumberColumn(format="%.3f")
                    for c in cabecalho_r
                    if "(kN" in c
                },
            )
        st.markdown("**O maior de cada pé** (ação na fundação, característica, entre os casos)")
        st.dataframe(
            pd.DataFrame(rb.linhas_do_resumo(reacoes), columns=rb.COLUNAS_RESUMO).replace(
                "—", None
            ),
            hide_index=True,
            width="stretch",
        )
        if reacoes.casos and any(pe.ponto is not None for pe in reacoes.pes):
            caso_desenho = st.selectbox(
                "Caso no desenho",
                list(reacoes.casos),
                format_func=nome_do_caso,
                key=f"rb_robot_caso_desenho_{projeto['id']}",
                help=AJUDA["caso_desenho"],
            )
            desenho = figura_das_reacoes(reacoes, caso_desenho, nome_do_caso(caso_desenho))
            if desenho is not None:
                mostrar_figura(desenho)
        with st.expander("Onde fica cada pé (modelo 3D)"):
            if figura_projeto is None:
                st.info(
                    "Sem os nós e as barras do modelo (ou sem a posição dos pés) não há desenho "
                    "do projeto: envie as tabelas Nós e Barras em Enviar do Robot.",
                    icon=":material/account_tree:",
                )
            else:
                mostrar_figura(figura_projeto)
                st.download_button(
                    "Baixar o desenho do projeto (PNG)",
                    data=figura_projeto.png,
                    file_name="projeto_e_os_pes.png",
                    mime="image/png",
                    icon=":material/download:",
                    key="rb_robot_png_projeto",
                    help=AJUDA["btn_png_projeto"],
                    disabled=not figura_projeto.png,
                )
        with st.expander("Plano de bases e força vertical em cada pé (as do memorial)"):
            bases = _bases(_chave(modelo), modelo)
            if not bases:
                st.caption("Sem figura: o modelo não trouxe nós e barras.")
            for png, legenda in bases:
                mostrar_figura(png, legenda or None)
        with st.expander("Locação dos pés e natureza de cada caso"):
            st.dataframe(
                pd.DataFrame(rb.linhas_da_locacao(reacoes, eixos), columns=rb.COLUNAS_LOCACAO),
                hide_index=True,
                width="stretch",
            )
            st.dataframe(
                pd.DataFrame(rb.linhas_dos_casos(reacoes, plano), columns=rb.COLUNAS_CASOS),
                hide_index=True,
                width="stretch",
            )

        def _excel() -> bytes:
            return rb.xlsx(
                reacoes,
                plano,
                eixos=eixos,
                projeto=str(projeto.get("nome") or ""),
                responsavel=str(projeto.get("responsavel") or ""),
                figuras=_figuras_do_excel(),
            )

        st.download_button(
            "Baixar o Excel para o engenheiro civil" + (" (PRELIMINAR)" if reacoes.faltam else ""),
            data=_excel,
            file_name=rb.nome_do_arquivo(str(projeto.get("nome") or projeto.get("codigo") or "")),
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            icon=":material/table_view:",
            type="primary",
            key="rb_robot_excel",
            help=AJUDA["btn_excel"],
            disabled=not tabela,
        )
        st.markdown("**Registrar no projeto**", help=AJUDA["reg_reacoes"])
        try:
            cena = de.cena_do_projeto_robot(modelo, reacoes)
        except (ArithmeticError, ValueError, KeyError, TypeError):
            cena = None
        botao_registrar_calculo(
            ri.registrar(
                rb.registro_das_reacoes(
                    reacoes,
                    plano,
                    eixos=eixos,
                    cena=c3.cena_para_dicionario(cena) if cena is not None else None,
                    legenda_da_cena=de.legenda_do_projeto(reacoes),
                ),
                ri.fonte(
                    projeto,
                    finalidade="apoios",
                    origem="Casos simples do Robot",
                    tipos=("Reações",),
                ),
            ),
            key=f"robot_registrar_fundacoes_{projeto['id']}",
            rotulo="Registrar as reações nas bases no projeto ativo",
            identificar_peca=False,
        )
