"""Planejamento do projeto: tarefas, progresso físico, horas, atraso e filtros da carteira."""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from core import planejamento as pl
from core.notificacoes import notificacoes_da_carteira
from core.project_store import criar_projeto, obter_projeto, salvar_projeto
from core.projeto_documento import _validar_documento, novo_projeto_documento

HOJE = date(2026, 12, 1)


def _projeto(**planejamento) -> dict:
    documento = novo_projeto_documento("Plataforma", codigo="PRJ-1")
    return pl.aplicar_planejamento(documento, planejamento) if planejamento else documento


def test_documento_novo_e_antigo_ganham_planejamento_e_tarefas_sem_migracao():
    novo = novo_projeto_documento("A")
    assert novo["planejamento"] == {} and novo["tarefas"] == []
    antigo = dict(novo)
    del antigo["planejamento"], antigo["tarefas"]
    lido = _validar_documento(antigo)
    assert lido["planejamento"] == {} and lido["tarefas"] == []
    estragado = _validar_documento(
        {**novo, "planejamento": "x", "tarefas": [1, "a", {"titulo": "ok"}]}
    )
    assert estragado["planejamento"] == {}
    assert estragado["tarefas"] == [{"titulo": "ok"}]


def test_tarefa_valida_datas_numeros_e_titulo():
    with pytest.raises(pl.PlanejamentoErro, match="título"):
        pl.nova_tarefa("  ")
    with pytest.raises(pl.PlanejamentoErro, match="negativo"):
        pl.nova_tarefa("A", horas_previstas=-1)
    with pytest.raises(pl.PlanejamentoErro, match="anterior ao início"):
        pl.nova_tarefa("A", inicio="2026-12-10", prazo="2026-12-01")
    with pytest.raises(pl.PlanejamentoErro, match="ilegível"):
        pl.nova_tarefa("A", prazo="depois da parada")
    tarefa = pl.nova_tarefa("A", prazo="15/12/2026", prioridade="media", status="Em execução")
    assert tarefa["prazo"] == "2026-12-15"
    assert tarefa["prioridade"] == pl.PRIORIDADE_MEDIA
    assert tarefa["status"] == pl.EM_EXECUCAO
    with pytest.raises(pl.PlanejamentoErro, match="desconhecida"):
        pl.atualizar_tarefa(pl.adicionar_tarefa(_projeto(), tarefa), tarefa["id"], {"status": "X"})


def test_progresso_fisico_pelo_peso_ou_manual_e_nunca_inventado():
    projeto = _projeto()
    assert pl.progresso_fisico(projeto)["metodo"] == pl.METODO_INDEFINIDO
    assert pl.progresso_fisico(projeto)["valor"] is None

    projeto = _projeto(progresso_manual=40)
    assert pl.progresso_fisico(projeto) | {"detalhe": ""} == {
        "valor": 40.0,
        "metodo": pl.METODO_MANUAL,
        "detalhe": "",
    }

    for titulo, peso, status in (
        ("A", 3, pl.CONCLUIDA),
        ("B", 1, pl.EM_EXECUCAO),
        ("C", None, pl.CONCLUIDA),
    ):
        projeto = pl.adicionar_tarefa(projeto, pl.nova_tarefa(titulo, peso=peso, status=status))
    progresso = pl.progresso_fisico(projeto)
    # Pesos têm prioridade sobre o manual; a tarefa sem peso não entra (e isso é dito).
    assert progresso["metodo"] == pl.METODO_PESOS
    assert progresso["valor"] == 75.0
    assert "1 tarefa(s) sem peso" in progresso["detalhe"]


def test_consumo_e_desvio_de_horas_separados_do_avanco():
    projeto = _projeto()
    assert pl.horas_do_projeto(projeto)["consumo"] is None
    projeto = pl.adicionar_tarefa(
        projeto, pl.nova_tarefa("A", horas_previstas=10, horas_realizadas=12)
    )
    projeto = pl.adicionar_tarefa(projeto, pl.nova_tarefa("B", horas_previstas=30))
    horas = pl.horas_do_projeto(projeto)
    assert horas["previstas"] == 40 and horas["fonte_previstas"] == "soma das tarefas"
    assert horas["realizadas"] == 12
    assert horas["consumo"] == 30.0
    assert horas["desvio"] == -28.0
    # Horas previstas do planejamento valem no lugar da soma das tarefas.
    horas = pl.horas_do_projeto(pl.aplicar_planejamento(projeto, {"horas_previstas": 0}))
    assert horas["previstas"] == 0 and horas["consumo"] is None and horas["desvio"] == 12.0


def test_atraso_so_com_prazo_real_e_projeto_em_execucao():
    vencido = (HOJE - timedelta(days=2)).isoformat()
    projeto = _projeto(prazo=vencido)
    assert pl.projeto_atrasado(projeto, "Em elaboração", hoje=HOJE)
    assert not pl.projeto_atrasado(projeto, "Emitido", hoje=HOJE)
    assert not pl.projeto_atrasado(projeto, "Suspenso", hoje=HOJE)
    assert not pl.projeto_atrasado(_projeto(), "Em elaboração", hoje=HOJE)
    with pytest.raises(pl.PlanejamentoErro, match="anterior ao início"):
        pl.aplicar_planejamento(projeto, {"inicio": "2026-12-30", "prazo": "2026-12-01"})
    tarefa = pl.nova_tarefa("A", prazo=vencido)
    assert pl.tarefa_atrasada(tarefa, hoje=HOJE)
    assert not pl.tarefa_atrasada({**tarefa, "status": pl.CONCLUIDA}, hoje=HOJE)


def test_mover_tarefa_recusa_alteracao_de_outra_sessao():
    tarefa = pl.nova_tarefa("A")
    projeto = pl.adicionar_tarefa(_projeto(), tarefa)
    movido = pl.mover_tarefa(projeto, tarefa["id"], pl.EM_REVISAO)
    assert pl.tarefas_do_projeto(movido)[0]["status"] == pl.EM_REVISAO
    with pytest.raises(pl.TarefaConflitoErro):
        pl.atualizar_tarefa(
            movido, tarefa["id"], {"status": pl.CONCLUIDA}, esperado_atualizado_em="carimbo velho"
        )
    assert pl.tarefas_do_projeto(pl.remover_tarefa(movido, tarefa["id"])) == []
    with pytest.raises(pl.PlanejamentoErro, match="não existe"):
        pl.remover_tarefa(projeto, "id-que-nao-existe")


def _linha(**dados):
    base = {
        "id": "x",
        "codigo": "PRJ-1",
        "nome": "Plataforma",
        "status": "Em elaboração",
        "cliente": "",
        "area": "",
        "unidade": "",
        "tag": "",
        "responsavel": "",
        "registros_nao_atendem": 0,
        "registros_desatualizados": 0,
        "checklist_vencidos": 0,
    }
    resumo = {**base, **{k: v for k, v in dados.items() if k in base}}
    projeto = _projeto(**{k: v for k, v in dados.items() if k not in base})
    return pl.linha_da_carteira(projeto, resumo, hoje=HOJE)


def test_indicadores_e_filtros_usam_as_mesmas_linhas():
    linhas = [
        _linha(id="a", codigo="A", prazo="2026-11-20", disciplina="Mecânica", prioridade="Alta"),
        _linha(id="b", codigo="B", status="Em verificação", responsavel="Eng. Ana"),
        _linha(id="c", codigo="C", status="Emitido", prazo="2026-11-01"),
        _linha(id="d", codigo="D", status="Em elaboração", registros_nao_atendem=1),
    ]
    kpi = pl.indicadores_da_carteira(linhas)
    assert (kpi["total"], kpi["em_execucao"], kpi["atrasados"], kpi["concluidos"]) == (4, 3, 1, 1)
    assert kpi["pendencias_criticas"] == 1
    assert [l["codigo"] for l in pl.filtrar_carteira(linhas, recorte=pl.RECORTE_ATRASADOS)] == ["A"]
    assert [l["codigo"] for l in pl.filtrar_carteira(linhas, recorte=pl.RECORTE_PENDENCIAS)] == [
        "D"
    ]
    assert [l["codigo"] for l in pl.filtrar_carteira(linhas, busca="ana")] == ["B"]
    assert [l["codigo"] for l in pl.filtrar_carteira(linhas, prioridades=["Sem prioridade"])] == [
        "B",
        "C",
        "D",
    ]
    assert [l["codigo"] for l in pl.ordenar_por_prioridade_e_prazo(linhas)][0] == "A"


def test_notificacoes_so_de_eventos_reais_e_so_de_projetos_em_execucao():
    linhas = [
        _linha(id="a", codigo="A", prazo="2026-11-20"),
        _linha(id="b", codigo="B", status="Em verificação", registros_desatualizados=2),
        _linha(id="c", codigo="C", status="Suspenso", registros_nao_atendem=3),
        _linha(id="d", codigo="D"),
    ]
    tipos = {(n["origem"], n["tipo"]) for n in notificacoes_da_carteira(linhas)}
    assert tipos == {
        ("A", "Prazo do projeto vencido"),
        ("B", "Cálculo desatualizado"),
        ("B", "Revisão pendente"),
    }


def test_tarefas_e_planejamento_persistem_no_banco(banco_isolado):
    projeto = criar_projeto("Mezanino", codigo="PRJ-MEZ", objetivo="Verificar.")
    projeto = pl.aplicar_planejamento(projeto, {"prazo": "2027-01-15", "prioridade": "Alta"})
    projeto = pl.adicionar_tarefa(projeto, pl.nova_tarefa("Revisar", responsavel="Eng. Ana"))
    salvar_projeto(projeto, motivo="Planejamento")
    lido = obter_projeto(projeto["id"])
    assert pl.planejamento_do_projeto(lido)["prazo"] == "2027-01-15"
    assert [t["titulo"] for t in pl.tarefas_do_projeto(lido)] == ["Revisar"]
    linhas = pl.tarefas_da_carteira([lido], hoje=HOJE)
    assert linhas[0]["projeto"] == "PRJ-MEZ · Mezanino"
    assert pl.agenda(linhas, responsavel="eng. ana")[0]["titulo"] == "Revisar"
    assert pl.agenda(linhas, responsavel="Outro") == []
    equipe = pl.distribuicao_da_equipe(linhas)
    assert equipe[0]["responsavel"] == "Eng. Ana" and equipe[0]["abertas"] == 1
