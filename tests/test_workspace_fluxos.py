"""Fluxos do workspace (matriz T01–T05 da Especificação de redesign, rev. 01).

T01 rotas e endereços diretos · T02 criar, editar, filtrar, abrir e arquivar · T03 troca de
projeto sem contaminação · T05 sem dados, resultado que falha, cálculo desatualizado e erro de
gravação. Tudo num banco temporário (``conftest.py``).
"""

from __future__ import annotations

import re
from datetime import date, timedelta
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from core import planejamento as pl
from core.project_store import (
    adicionar_registro_tecnico,
    criar_projeto,
    definir_projeto_ativo,
    listar_projetos,
    obter_projeto,
    obter_projeto_ativo,
    salvar_projeto,
)

APP = str(Path(__file__).resolve().parent.parent / "app.py")
GESTAO = "app_pages/gestao_projetos.py"
PAINEL = "app_pages/painel_industrial.py"
WORKSPACE = ("app_pages/inicio.py", GESTAO, PAINEL, "app_pages/configuracoes.py")


def _abrir(pagina: str | None = None, **estado) -> AppTest:
    teste = AppTest.from_file(APP, default_timeout=120)
    teste.run()
    if pagina:
        teste.switch_page(pagina)
        for chave, valor in estado.items():
            teste.session_state[chave] = valor
        teste.run()
    assert not teste.exception, [str(e.value) for e in teste.exception]
    return teste


def _metricas(teste: AppTest) -> dict[str, str]:
    return {
        re.sub(r":[a-z]+\[[^\]]*\]|:material/[a-z_]+:", "", m.label).strip(): str(m.value)
        for m in teste.metric
    }


def _campo(widgets, rotulo: str):
    return next(w for w in widgets if w.label == rotulo)


def _textos(teste: AppTest) -> str:
    return " ".join(str(e.value) for e in (*teste.markdown, *teste.caption))


# ------------------------------------------------------------------ T01
@pytest.mark.parametrize("pagina", WORKSPACE)
def test_t01_rotas_abrem_com_caminho_titulo_e_mesmo_menu(banco_com_projeto, pagina):
    teste = _abrir(pagina)
    caminho = teste.caption[0].value
    assert caminho.split(" / ")[-1] == teste.title[0].value
    assert caminho.startswith(("Workspace", "Configurações"))
    areas = " ".join(e.proto.body for e in teste.get("html"))
    for area in ("Workspace", "Cálculos técnicos", "Documentos", "Biblioteca técnica"):
        assert f'class="menu-area">{area}<' in areas
    # O cartão do projeto ativo fica na lateral de toda página.
    assert any("PRJ-2026-014 · Rev." in str(m.value) for m in teste.sidebar.markdown)


def test_t01_detalhe_do_projeto_abre_pelo_endereco(banco_com_projeto):
    teste = _abrir(GESTAO, vista="Projeto")
    assert "PRJ-2026-014 · Suporte do transportador CV-204" in _textos(teste)
    abas = [t.label for t in teste.tabs][:6]
    assert abas == ["Resumo", "Tarefas", "Cálculos", "Documentos", "Revisões", "Cadastro"]


def test_t01_a_busca_global_acha_projeto_e_abre_o_detalhe(banco_com_projeto):
    teste = _abrir("app_pages/inicio.py")
    busca = teste.sidebar.selectbox(key="menu_busca")
    opcao = next(o for o in busca.options if o.startswith("PRJ-2026-014 ·"))
    assert opcao.endswith(")") and "— Projeto (" in opcao
    busca.set_value(opcao).run()
    assert not teste.exception, [str(e.value) for e in teste.exception]
    assert teste.title[0].value == "Gestão de projetos"


# ------------------------------------------------------------------ T02
def _dialogo_novo_projeto() -> None:
    from components.projeto_dialogos import dialogo_novo_projeto

    dialogo_novo_projeto()


def _dialogo_planejamento(projeto_id: str) -> None:
    from components.projeto_dialogos import dialogo_planejamento

    dialogo_planejamento(projeto_id)


def _dialogo_tarefa(projeto_id: str) -> None:
    from components.projeto_dialogos import dialogo_tarefa

    dialogo_tarefa(projeto_id)


def _dialogo_arquivar(projeto_id: str) -> None:
    from components.projeto_dialogos import dialogo_arquivar

    dialogo_arquivar(projeto_id, "PRJ-SILO-01 · Escada do silo")


# Os diálogos são fragmentos: no navegador, o clique dentro deles reexecuta só o diálogo. O
# AppTest não reexecuta fragmentos, então cada diálogo roda aqui sozinho (``from_function``).
def test_t02_criar_pelo_dialogo_planejar_filtrar_e_arquivar(banco_isolado):
    vazio = _abrir(GESTAO)
    assert "Nenhum projeto na carteira" in _textos(vazio)

    dialogo = AppTest.from_function(_dialogo_novo_projeto, default_timeout=60).run()
    _campo(dialogo.text_input, "Código *").set_value("PRJ-SILO-01")
    next(b for b in dialogo.button if b.label == "Criar e abrir").click().run()
    assert "Preencha nome, objetivo" in " ".join(str(e.value) for e in dialogo.error)
    assert listar_projetos() == []  # nada é criado pela metade
    _campo(dialogo.text_input, "Nome do projeto *").set_value("Escada do silo")
    _campo(dialogo.text_area, "Objetivo e resultado esperado *").set_value("Verificar a escada.")
    next(b for b in dialogo.button if b.label == "Criar e abrir").click().run()
    [criado] = listar_projetos()
    assert criado["codigo"] == "PRJ-SILO-01"
    assert obter_projeto_ativo()["id"] == criado["id"]
    assert dialogo.session_state["menu_destino"] == (GESTAO, None, {"vista": "Projeto"})

    planejamento = AppTest.from_function(
        _dialogo_planejamento, default_timeout=60, args=(criado["id"],)
    ).run()
    ontem = date.today() - timedelta(days=1)
    _campo(planejamento.date_input, "Prazo").set_value(ontem)
    _campo(planejamento.selectbox, "Prioridade").set_value("Alta")
    _campo(planejamento.text_input, "Disciplina").set_value("Estruturas metálicas")
    next(b for b in planejamento.button if b.label == "Salvar planejamento").click().run()
    plano = pl.planejamento_do_projeto(obter_projeto(criado["id"]))
    assert (plano["prazo"], plano["prioridade"]) == (ontem.isoformat(), "Alta")

    tarefa = AppTest.from_function(_dialogo_tarefa, default_timeout=60, args=(criado["id"],)).run()
    _campo(tarefa.text_input, "Título *").set_value("Detalhar o guarda-corpo")
    _campo(tarefa.text_input, "Responsável").set_value("Eng. Ana")
    _campo(tarefa.number_input, "Peso").set_value(3.0)
    next(b for b in tarefa.button if b.label == "Criar tarefa").click().run()
    [gravada] = pl.tarefas_do_projeto(obter_projeto(criado["id"]))
    assert (gravada["titulo"], gravada["responsavel"], gravada["peso"]) == (
        "Detalhar o guarda-corpo",
        "Eng. Ana",
        3.0,
    )

    # A carteira lê o que foi gravado: atrasado pelo prazo real, filtros sobre os mesmos registros.
    carteira = _abrir(GESTAO)
    assert _metricas(carteira)["Atrasados"] == "1"
    carteira.text_input(key="busca").set_value("silo").run()
    assert carteira.dataframe[0].value["Código"].tolist() == ["PRJ-SILO-01"]
    carteira.segmented_control(key="modo").set_value("Kanban").run()
    assert any(b.key == f"gp_kanban_abrir_{criado['id']}" for b in carteira.button)
    carteira.text_input(key="busca").set_value("nada disso").run()
    assert "Nenhum projeto corresponde aos filtros" in _textos(carteira)

    arquivar = AppTest.from_function(
        _dialogo_arquivar, default_timeout=60, args=(criado["id"],)
    ).run()
    next(b for b in arquivar.button if b.label == "Arquivar").click().run()
    assert obter_projeto(criado["id"])["status"] == "Arquivado"
    carteira = _abrir(GESTAO)
    assert "Nenhum projeto na carteira" in _textos(carteira)
    carteira = _abrir(GESTAO, arquivados=True)
    assert carteira.dataframe[0].value["Situação"].tolist() == ["Arquivado"]


def test_t02_tarefa_no_kanban_grava_a_situacao(banco_com_projeto):
    projeto = obter_projeto_ativo()
    tarefa = pl.nova_tarefa("Conferir chumbadores", responsavel="Eng. Ana", peso=2)
    salvar_projeto(pl.adicionar_tarefa(projeto, tarefa))
    pid = projeto["id"]
    teste = _abrir(GESTAO, vista="Projeto", **{f"tarefas_modo_{pid}": "Kanban"})
    caixa = next(s for s in teste.selectbox if s.key and s.key.startswith(f"kanban_{pid}_"))
    assert caixa.value == pl.A_FAZER
    caixa.set_value(pl.CONCLUIDA).run()
    assert not teste.exception, [str(e.value) for e in teste.exception]
    [gravada] = pl.tarefas_do_projeto(obter_projeto(pid))
    assert gravada["status"] == pl.CONCLUIDA
    assert any("Tarefa movida para Concluído" in str(t.value) for t in teste.toast)
    # Progresso físico pelos pesos: 2 de 2.
    assert _metricas(teste)["Progresso físico"] == "100%"


# ------------------------------------------------------------------ T03
def test_t03_trocar_de_projeto_nao_mistura_tarefas_nem_resultados(banco_com_projeto):
    primeiro = obter_projeto_ativo()
    salvar_projeto(pl.adicionar_tarefa(primeiro, pl.nova_tarefa("Tarefa só do primeiro")))
    segundo = criar_projeto("Galpão novo", codigo="PRJ-GAL-02", objetivo="Verificar.")
    definir_projeto_ativo(primeiro["id"])

    teste = _abrir(GESTAO, vista="Projeto")
    assert "Tarefa só do primeiro" in str(teste.dataframe[0].value["Tarefa"].tolist())
    teste.sidebar.selectbox(key="menu_troca_projeto").set_value(segundo["id"]).run()
    assert not teste.exception, [str(e.value) for e in teste.exception]
    assert obter_projeto_ativo()["id"] == segundo["id"]
    textos = _textos(teste)
    assert "PRJ-GAL-02 · Galpão novo" in textos
    assert "Tarefa só do primeiro" not in textos
    assert "Nenhuma tarefa planejada" in textos
    # A carteira marca o novo ativo, e os indicadores contam os dois projetos.
    carteira = _abrir(GESTAO)
    tabela = carteira.dataframe[0].value
    assert dict(zip(tabela["Código"], tabela["Ativo"], strict=True)) == {
        "PRJ-2026-014": False,
        "PRJ-GAL-02": True,
    }


# ------------------------------------------------------------------ T05
def test_t05_resultado_de_112_porcento_e_desatualizado_aparecem_em_todo_lugar(banco_com_projeto):
    projeto = obter_projeto_ativo()
    adicionar_registro_tecnico(
        projeto["id"],
        {
            "modulo": "Placas de base",
            "modulo_id": "placa_de_base",
            "titulo": "Pilar A3 — chumbadores",
            "status": "Atende",
            "resultados": {"utilizacao": 1.12},
        },
    )
    painel = _abrir(PAINEL)
    textos = _textos(painel)
    assert "Placas de base" in textos and "Pilar A3 — chumbadores" in textos
    assert ":red[**112%**]" in textos
    selos = " ".join(str(m.value) for m in painel.markdown if "badge" in str(m.value))
    assert "Não atendido" in selos
    assert "Atendido · atenção" not in selos
    assert "Verificação mais crítica: **Placas de base**" in textos

    inicio = _abrir()
    assert _metricas(inicio)["Pendências críticas"] == "02"  # 112 % + checklist vencido
    notificacoes = " ".join(
        str(m.value) for m in inicio.markdown if "Verificação não atendida" in str(m.value)
    )
    assert "PRJ-2026-014" in notificacoes


def test_t05_sem_projeto_os_estados_vazios_explicam_o_que_fazer(banco_isolado):
    painel = _abrir(PAINEL)
    textos = _textos(painel)
    assert "Nenhum projeto ativo." in textos
    assert "Nada para retomar ainda" in textos
    detalhe = _abrir(GESTAO, vista="Projeto")
    assert "Nenhum projeto aberto" in _textos(detalhe)


def test_t05_falha_de_gravacao_nao_alega_sucesso(banco_com_projeto, monkeypatch):
    from components import projeto_dialogos
    from core.project_store import ProjetoPersistenciaErro

    def recusar(*_args, **_kwargs):
        raise ProjetoPersistenciaErro("disco cheio")

    projeto = obter_projeto_ativo()
    tarefa = pl.nova_tarefa("Conferir soldas")
    salvar_projeto(pl.adicionar_tarefa(projeto, tarefa))
    monkeypatch.setattr(projeto_dialogos, "salvar_projeto", recusar)
    pid = projeto["id"]
    teste = _abrir(GESTAO, vista="Projeto", **{f"tarefas_modo_{pid}": "Kanban"})
    caixa = next(s for s in teste.selectbox if s.key and s.key.startswith(f"kanban_{pid}_"))
    caixa.set_value(pl.EM_EXECUCAO).run()
    assert "Nada foi gravado: disco cheio" in " ".join(str(e.value) for e in teste.error)
    assert not any("movida" in str(t.value) for t in teste.toast)
    assert pl.tarefas_do_projeto(obter_projeto(pid))[0]["status"] == pl.A_FAZER


# ------------------------------------------------------------------ T07
def test_t07_exportar_importar_e_duplicar_levam_planejamento_tarefas_e_vinculos(banco_com_projeto):
    from core.project_store import duplicar_projeto, exportar_projeto, importar_projeto

    projeto = obter_projeto_ativo()
    documento_id = projeto["anexos"][1]["id"]
    projeto = pl.aplicar_planejamento(projeto, {"prazo": "2027-02-01", "prioridade": "Alta"})
    projeto = pl.adicionar_tarefa(
        projeto, pl.nova_tarefa("Receber folha de dados", entregavel_id=documento_id, peso=1)
    )
    salvar_projeto(projeto)

    for copia in (
        importar_projeto(exportar_projeto(projeto["id"])),
        duplicar_projeto(projeto["id"], novo_nome="Cópia"),
    ):
        copia = obter_projeto(copia["id"])
        assert pl.planejamento_do_projeto(copia)["prazo"] == "2027-02-01"
        [tarefa] = pl.tarefas_do_projeto(copia)
        assert tarefa["titulo"] == "Receber folha de dados"
        # O documento ganhou id novo na cópia, e a tarefa continua ligada a ele.
        assert tarefa["entregavel_id"] == copia["anexos"][1]["id"] != documento_id
        assert tarefa["id"] != pl.tarefas_do_projeto(projeto)[0]["id"]
