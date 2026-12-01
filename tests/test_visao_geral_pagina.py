"""A Visão geral mostra o que fazer agora, com dados persistidos — nunca números simulados."""

import re
from datetime import date, timedelta
from pathlib import Path

from streamlit.testing.v1 import AppTest

from core import planejamento as pl
from core import preferencias_menu as pm
from core.project_store import obter_projeto_ativo, salvar_projeto

APP = str(Path(__file__).resolve().parent.parent / "app.py")


def _metricas(tela: AppTest) -> dict[str, str]:
    return {
        re.sub(r":[a-z]+\[[^\]]*\]|:material/[a-z_]+:", "", m.label).strip(): str(m.value)
        for m in tela.metric
    }


def test_visao_geral_sem_projeto_explica_o_que_falta(banco_isolado):
    tela = AppTest.from_file(APP).run()
    assert not tela.exception
    assert [t.value for t in tela.title][:1] == ["Visão geral"]
    metricas = _metricas(tela)
    assert metricas == {
        "Projetos ativos": "00",
        "Em verificação": "00",
        "Pendências críticas": "00",
        "Memoriais gerados": "00",
    }
    textos = " ".join(str(m.value) for m in tela.markdown)
    assert "Nenhum projeto em andamento" in textos
    # Sem catálogo completo de calculadoras na página inicial.
    assert not [e for e in tela.expander if e.label == "Explorar todos os módulos"]


def test_visao_geral_le_a_carteira_e_a_agenda_do_banco(banco_com_projeto):
    projeto = obter_projeto_ativo()
    projeto = pl.adicionar_tarefa(
        projeto,
        pl.nova_tarefa(
            "Revisar placa de base",
            responsavel="Eng. Ana",
            prioridade="Alta",
            prazo=(date.today() - timedelta(days=1)).isoformat(),
        ),
    )
    projeto = pl.adicionar_tarefa(
        projeto, pl.nova_tarefa("Validar modelo Robot", responsavel="Eng. Bruno")
    )
    salvar_projeto(projeto)
    pm.definir_nome_do_usuario("Eng. Ana")

    tela = AppTest.from_file(APP, default_timeout=60).run()
    assert not tela.exception, [str(e.value) for e in tela.exception]
    metricas = _metricas(tela)
    assert metricas["Projetos ativos"] == "01"
    # 1 item do checklist vencido + 1 tarefa atrasada (o registro superado não conta).
    assert metricas["Pendências críticas"] == "02"
    textos = " ".join(str(m.value) for m in tela.markdown)
    assert "**PRJ-2026-014** · Suporte do transportador CV-204" in textos
    # A agenda mostra só as tarefas de quem está usando.
    assert "**Revisar placa de base**" in textos
    assert "Validar modelo Robot" not in textos

    # Abrir a tarefa leva ao projeto, na Gestão de projetos.
    botao = next(b for b in tela.button if b.key and b.key.startswith("inicio_tarefa_"))
    botao.click().run()
    assert not tela.exception, [str(e.value) for e in tela.exception]
    assert [t.value for t in tela.title][:1] == ["Gestão de projetos"]


def test_favoritos_editados_na_visao_geral_vao_para_o_menu(banco_isolado):
    tela = AppTest.from_file(APP).run()
    tela.multiselect(key="inicio_favoritos").set_value(["app_pages/placa_de_base.py"]).run()
    assert not tela.exception
    assert pm.fixados() == ["app_pages/placa_de_base.py"]
    tela.run()
    rotulos = [p.proto.label for p in tela.get("page_link")]
    assert rotulos.count("Placas de base") >= 2  # no menu (favoritos) e no cartão da página
