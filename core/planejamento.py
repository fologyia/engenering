"""Planejamento do projeto: tarefas, prazos, horas, progresso físico e a leitura da carteira.

O documento do projeto ganha duas partes de gestão, gravadas no mesmo ``payload_json`` e
completadas na leitura (``core.projeto_documento._validar_documento``), sem migração do SQLite:

``planejamento``
    disciplina, prioridade, início, prazo, horas previstas, progresso manual e projetistas do
    projeto inteiro.
``tarefas``
    as atividades: título, responsável, prioridade, situação, início/prazo, horas previstas e
    realizadas, peso, marco e o entregável a que a tarefa está ligada.

As regras de cálculo dos indicadores ficam aqui, num lugar só, para a Visão geral, a Gestão de
projetos e o Painel industrial dizerem o mesmo número:

* progresso físico = soma dos pesos das tarefas concluídas / soma dos pesos das tarefas
  planejadas (tarefas com peso > 0). Sem peso válido, vale o percentual manual do projeto, e o
  método diz que é manual; sem os dois, o progresso é "não definido" — nunca um número inventado;
* consumo de horas = realizadas / previstas (só com previstas > 0); desvio = realizadas − previstas.
  Consumo de horas não é avanço físico, e as duas leituras saem separadas;
* atraso = prazo anterior a hoje num projeto em execução (em elaboração ou em verificação; o
  suspenso não cobra ação) ou numa tarefa ainda não concluída. Sem prazo informado não há atraso.

Nada aqui altera cálculo de engenharia nem o fluxo de situação do projeto (``core.project_workflow``).

Sem Streamlit.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping, Sequence
from copy import deepcopy
from datetime import UTC, date, datetime
from typing import Any
from uuid import uuid4

from core.project_checklist import interpretar_prazo
from core.project_workflow import EM_ELABORACAO, EM_VERIFICACAO, EMITIDO

# --------------------------------------------------------------------------- vocabulário
A_FAZER = "A fazer"
EM_EXECUCAO = "Em execução"
EM_REVISAO = "Em revisão"
BLOQUEADA = "Bloqueado"
CONCLUIDA = "Concluído"
#: Ordem das colunas do Kanban de tarefas.
STATUS_TAREFA: tuple[str, ...] = (A_FAZER, EM_EXECUCAO, EM_REVISAO, BLOQUEADA, CONCLUIDA)

PRIORIDADE_ALTA = "Alta"
PRIORIDADE_MEDIA = "Média"
PRIORIDADE_BAIXA = "Baixa"
PRIORIDADES: tuple[str, ...] = (PRIORIDADE_ALTA, PRIORIDADE_MEDIA, PRIORIDADE_BAIXA)
_ORDEM_PRIORIDADE = {PRIORIDADE_ALTA: 0, PRIORIDADE_MEDIA: 1, PRIORIDADE_BAIXA: 2}

#: Situações em execução, as que contam prazo: emitido e arquivado terminaram, e suspenso não
#: cobra ação enquanto estiver parado.
SITUACOES_ABERTAS = frozenset({EM_ELABORACAO, EM_VERIFICACAO})

METODO_PESOS = "Pesos das tarefas"
METODO_MANUAL = "Percentual manual"
METODO_INDEFINIDO = "Não definido"

PRAZO_VENCIDO = "Vencido"
PRAZO_HOJE = "Vence hoje"
PRAZO_PROXIMO = "Próximo do prazo"
PRAZO_EM_DIA = "No prazo"
PRAZO_SEM = "Sem prazo"
PRAZO_ENCERRADO = "Encerrado"

#: Recortes da carteira (o filtro "Recorte" da Gestão de projetos e os atalhos da Visão geral).
RECORTE_TODOS = "Todos"
RECORTE_ATIVOS = "Em andamento"
RECORTE_ATRASADOS = "Atrasados"
RECORTE_PENDENCIAS = "Com pendência crítica"
RECORTE_EMITIDOS = "Concluídos"
RECORTE_PROXIMOS = "Prazo em 30 dias"
RECORTE_SEM_PRAZO = "Sem prazo"
RECORTES: tuple[str, ...] = (
    RECORTE_TODOS,
    RECORTE_ATIVOS,
    RECORTE_ATRASADOS,
    RECORTE_PENDENCIAS,
    RECORTE_EMITIDOS,
    RECORTE_PROXIMOS,
    RECORTE_SEM_PRAZO,
)

_CAMPOS_PLANEJAMENTO = (
    "disciplina",
    "prioridade",
    "inicio",
    "prazo",
    "horas_previstas",
    "progresso_manual",
    "projetistas",
)


class PlanejamentoErro(ValueError):
    """Dado de planejamento inválido (texto vazio, data ilegível, número negativo)."""


class TarefaConflitoErro(PlanejamentoErro):
    """A tarefa foi alterada por outra sessão depois que esta tela a abriu."""


# --------------------------------------------------------------------------- utilidades
def _agora() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _texto(valor: Any) -> str:
    return str(valor or "").strip()


def _numero(valor: Any) -> float | None:
    if valor is None or isinstance(valor, bool) or valor == "":
        return None
    try:
        numero = float(valor)
    except (TypeError, ValueError):
        return None
    return numero if math.isfinite(numero) else None


def _nao_negativo(valor: Any, rotulo: str) -> float | None:
    numero = _numero(valor)
    if valor not in (None, "") and numero is None:
        raise PlanejamentoErro(f"{rotulo}: informe um número.")
    if numero is not None and numero < 0:
        raise PlanejamentoErro(f"{rotulo}: o valor não pode ser negativo.")
    return numero


def _data_iso(valor: Any, rotulo: str) -> str:
    """Data gravada sempre em ISO (aaaa-mm-dd); vazio quando não informada."""
    if valor in (None, ""):
        return ""
    data = interpretar_prazo(valor)
    if data is None:
        raise PlanejamentoErro(f"{rotulo}: data ilegível ({valor}).")
    return data.isoformat()


def data_ou_none(valor: Any) -> date | None:
    """Data de um campo de planejamento, ou ``None`` se vazio ou ilegível."""
    return interpretar_prazo(valor) if _texto(valor) else None


def _prioridade(valor: Any) -> str:
    texto = _texto(valor)
    for opcao in PRIORIDADES:
        if texto.casefold() == opcao.casefold():
            return opcao
    if texto.casefold() == "media":
        return PRIORIDADE_MEDIA
    return ""


def _status_tarefa(valor: Any) -> str:
    texto = _texto(valor)
    for opcao in STATUS_TAREFA:
        if texto.casefold() == opcao.casefold():
            return opcao
    return A_FAZER


def ordem_prioridade(valor: Any) -> int:
    """0 = alta … 3 = sem prioridade; para ordenar listas."""
    return _ORDEM_PRIORIDADE.get(_prioridade(valor), 3)


# --------------------------------------------------------------------------- planejamento
def planejamento_do_projeto(projeto: Mapping[str, Any]) -> dict[str, Any]:
    """O bloco ``planejamento`` normalizado; campos ausentes ou estragados voltam vazios."""
    bruto = projeto.get("planejamento")
    bruto = bruto if isinstance(bruto, Mapping) else {}
    manual = _numero(bruto.get("progresso_manual"))
    horas = _numero(bruto.get("horas_previstas"))
    return {
        "disciplina": _texto(bruto.get("disciplina")),
        "prioridade": _prioridade(bruto.get("prioridade")),
        "inicio": _texto(bruto.get("inicio")),
        "prazo": _texto(bruto.get("prazo")),
        "horas_previstas": horas if horas is not None and horas >= 0 else None,
        "progresso_manual": (
            min(100.0, max(0.0, manual)) if manual is not None and manual >= 0 else None
        ),
        "projetistas": _texto(bruto.get("projetistas")),
    }


def aplicar_planejamento(projeto: Mapping[str, Any], campos: Mapping[str, Any]) -> dict[str, Any]:
    """Cópia do projeto com o planejamento atualizado; valida datas e números."""
    documento = deepcopy(dict(projeto))
    atual = planejamento_do_projeto(documento)
    novo = dict(atual)
    for campo in _CAMPOS_PLANEJAMENTO:
        if campo in campos:
            novo[campo] = campos[campo]
    inicio = _data_iso(novo.get("inicio"), "Início")
    prazo = _data_iso(novo.get("prazo"), "Prazo")
    if inicio and prazo and prazo < inicio:
        raise PlanejamentoErro("O prazo não pode ser anterior ao início.")
    manual = _nao_negativo(novo.get("progresso_manual"), "Progresso manual")
    if manual is not None and manual > 100:
        raise PlanejamentoErro("Progresso manual: use um valor entre 0 e 100 %.")
    documento["planejamento"] = {
        "disciplina": _texto(novo.get("disciplina")),
        "prioridade": _prioridade(novo.get("prioridade")),
        "inicio": inicio,
        "prazo": prazo,
        "horas_previstas": _nao_negativo(novo.get("horas_previstas"), "Horas previstas"),
        "progresso_manual": manual,
        "projetistas": _texto(novo.get("projetistas")),
    }
    return documento


# --------------------------------------------------------------------------- tarefas
def normalizar_tarefa(item: Mapping[str, Any]) -> dict[str, Any]:
    """Uma tarefa com os tipos certos; lida de um projeto antigo ou editado à mão."""
    horas_prev = _numero(item.get("horas_previstas"))
    horas_real = _numero(item.get("horas_realizadas"))
    peso = _numero(item.get("peso"))
    return {
        "id": _texto(item.get("id")) or str(uuid4()),
        "titulo": _texto(item.get("titulo")) or "Tarefa sem título",
        "descricao": _texto(item.get("descricao")),
        "responsavel": _texto(item.get("responsavel")),
        "prioridade": _prioridade(item.get("prioridade")),
        "status": _status_tarefa(item.get("status")),
        "inicio": _texto(item.get("inicio")),
        "prazo": _texto(item.get("prazo")),
        "horas_previstas": horas_prev if horas_prev is not None and horas_prev >= 0 else None,
        "horas_realizadas": horas_real if horas_real is not None and horas_real >= 0 else None,
        "peso": peso if peso is not None and peso >= 0 else None,
        "marco": bool(item.get("marco", False)),
        "entregavel_id": _texto(item.get("entregavel_id")),
        "criado_em": _texto(item.get("criado_em")),
        "atualizado_em": _texto(item.get("atualizado_em")),
    }


def tarefas_do_projeto(projeto: Mapping[str, Any]) -> list[dict[str, Any]]:
    lista = projeto.get("tarefas")
    if not isinstance(lista, Sequence) or isinstance(lista, (str, bytes)):
        return []
    return [normalizar_tarefa(item) for item in lista if isinstance(item, Mapping)]


def _validar_campos_tarefa(campos: Mapping[str, Any]) -> dict[str, Any]:
    saida: dict[str, Any] = {}
    if "titulo" in campos:
        titulo = _texto(campos["titulo"])
        if not titulo:
            raise PlanejamentoErro("Informe o título da tarefa.")
        saida["titulo"] = titulo
    for campo in ("descricao", "responsavel", "entregavel_id"):
        if campo in campos:
            saida[campo] = _texto(campos[campo])
    if "prioridade" in campos:
        saida["prioridade"] = _prioridade(campos["prioridade"])
    if "status" in campos:
        texto = _texto(campos["status"])
        if texto and texto not in STATUS_TAREFA:
            raise PlanejamentoErro(f"Situação de tarefa desconhecida: {texto}.")
        saida["status"] = _status_tarefa(texto)
    if "inicio" in campos:
        saida["inicio"] = _data_iso(campos["inicio"], "Início")
    if "prazo" in campos:
        saida["prazo"] = _data_iso(campos["prazo"], "Prazo")
    if "horas_previstas" in campos:
        saida["horas_previstas"] = _nao_negativo(campos["horas_previstas"], "Horas previstas")
    if "horas_realizadas" in campos:
        saida["horas_realizadas"] = _nao_negativo(campos["horas_realizadas"], "Horas realizadas")
    if "peso" in campos:
        saida["peso"] = _nao_negativo(campos["peso"], "Peso")
    if "marco" in campos:
        saida["marco"] = bool(campos["marco"])
    return saida


def _conferir_datas(tarefa: Mapping[str, Any]) -> None:
    if tarefa.get("inicio") and tarefa.get("prazo") and tarefa["prazo"] < tarefa["inicio"]:
        raise PlanejamentoErro("O prazo da tarefa não pode ser anterior ao início.")


def nova_tarefa(titulo: str, **campos: Any) -> dict[str, Any]:
    """Tarefa nova, validada; ``campos`` aceita os mesmos nomes de :func:`normalizar_tarefa`."""
    validos = _validar_campos_tarefa({"titulo": titulo, **campos})
    instante = _agora()
    tarefa = normalizar_tarefa(
        {**validos, "id": str(uuid4()), "criado_em": instante, "atualizado_em": instante}
    )
    _conferir_datas(tarefa)
    return tarefa


def _com_tarefas(projeto: Mapping[str, Any], tarefas: list[dict[str, Any]]) -> dict[str, Any]:
    documento = deepcopy(dict(projeto))
    documento["tarefas"] = tarefas
    return documento


def adicionar_tarefa(projeto: Mapping[str, Any], tarefa: Mapping[str, Any]) -> dict[str, Any]:
    return _com_tarefas(projeto, [*tarefas_do_projeto(projeto), normalizar_tarefa(tarefa)])


def _localizar(tarefas: list[dict[str, Any]], tarefa_id: str) -> int:
    for indice, tarefa in enumerate(tarefas):
        if tarefa["id"] == _texto(tarefa_id):
            return indice
    raise PlanejamentoErro("A tarefa não existe mais neste projeto (foi removida?).")


def atualizar_tarefa(
    projeto: Mapping[str, Any],
    tarefa_id: str,
    campos: Mapping[str, Any],
    *,
    esperado_atualizado_em: str | None = None,
) -> dict[str, Any]:
    """Cópia do projeto com a tarefa alterada.

    ``esperado_atualizado_em`` é o carimbo que a tela leu: se a tarefa mudou depois (outra aba,
    outra pessoa), a alteração é recusada com :class:`TarefaConflitoErro` em vez de sobrescrever.
    """
    tarefas = tarefas_do_projeto(projeto)
    indice = _localizar(tarefas, tarefa_id)
    atual = tarefas[indice]
    if esperado_atualizado_em is not None and atual["atualizado_em"] != esperado_atualizado_em:
        raise TarefaConflitoErro(
            "Esta tarefa foi alterada em outra sessão depois que você a abriu. "
            "Feche, reabra e refaça a alteração."
        )
    alterada = {**atual, **_validar_campos_tarefa(campos), "atualizado_em": _agora()}
    _conferir_datas(alterada)
    tarefas[indice] = normalizar_tarefa(alterada)
    return _com_tarefas(projeto, tarefas)


def mover_tarefa(projeto: Mapping[str, Any], tarefa_id: str, status: str) -> dict[str, Any]:
    return atualizar_tarefa(projeto, tarefa_id, {"status": status})


def remover_tarefa(projeto: Mapping[str, Any], tarefa_id: str) -> dict[str, Any]:
    tarefas = tarefas_do_projeto(projeto)
    del tarefas[_localizar(tarefas, tarefa_id)]
    return _com_tarefas(projeto, tarefas)


def situacao_do_prazo(
    prazo: Any, *, encerrado: bool, hoje: date | None = None, janela_dias: int = 7
) -> dict[str, Any]:
    """Situação de um prazo (de tarefa ou de projeto): vencido, vence hoje, próximo, em dia."""
    referencia = hoje or date.today()
    data = data_ou_none(prazo)
    if encerrado:
        return {"prazo": data, "dias": None, "situacao": PRAZO_ENCERRADO}
    if data is None:
        return {"prazo": None, "dias": None, "situacao": PRAZO_SEM}
    dias = (data - referencia).days
    if dias < 0:
        situacao = PRAZO_VENCIDO
    elif dias == 0:
        situacao = PRAZO_HOJE
    elif dias <= janela_dias:
        situacao = PRAZO_PROXIMO
    else:
        situacao = PRAZO_EM_DIA
    return {"prazo": data, "dias": dias, "situacao": situacao}


def situacao_da_tarefa(tarefa: Mapping[str, Any], *, hoje: date | None = None) -> dict[str, Any]:
    return situacao_do_prazo(
        tarefa.get("prazo"), encerrado=_status_tarefa(tarefa.get("status")) == CONCLUIDA, hoje=hoje
    )


def tarefa_atrasada(tarefa: Mapping[str, Any], *, hoje: date | None = None) -> bool:
    return situacao_da_tarefa(tarefa, hoje=hoje)["situacao"] == PRAZO_VENCIDO


# --------------------------------------------------------------------------- indicadores
def progresso_fisico(projeto: Mapping[str, Any]) -> dict[str, Any]:
    """Progresso físico pelo método declarado; ``valor`` em % ou ``None`` (não definido)."""
    tarefas = tarefas_do_projeto(projeto)
    com_peso = [t for t in tarefas if (t["peso"] or 0) > 0]
    sem_peso = len(tarefas) - len(com_peso)
    if com_peso:
        planejado = sum(t["peso"] for t in com_peso)
        concluido = sum(t["peso"] for t in com_peso if t["status"] == CONCLUIDA)
        detalhe = f"{concluido:g} de {planejado:g} de peso concluído"
        if sem_peso:
            detalhe += f"; {sem_peso} tarefa(s) sem peso não entram"
        return {
            "valor": round(100 * concluido / planejado, 1),
            "metodo": METODO_PESOS,
            "detalhe": detalhe + ".",
        }
    manual = planejamento_do_projeto(projeto)["progresso_manual"]
    if manual is not None:
        return {
            "valor": round(manual, 1),
            "metodo": METODO_MANUAL,
            "detalhe": "Percentual informado no planejamento do projeto (não vem das tarefas).",
        }
    return {
        "valor": None,
        "metodo": METODO_INDEFINIDO,
        "detalhe": "Sem tarefas com peso e sem percentual manual: o progresso não é estimado.",
    }


def horas_do_projeto(projeto: Mapping[str, Any]) -> dict[str, Any]:
    """Horas previstas (do planejamento ou, sem ele, a soma das tarefas) e realizadas."""
    tarefas = tarefas_do_projeto(projeto)
    previstas_projeto = planejamento_do_projeto(projeto)["horas_previstas"]
    previstas_tarefas = [t["horas_previstas"] for t in tarefas if t["horas_previstas"] is not None]
    if previstas_projeto is not None:
        previstas, fonte = previstas_projeto, "planejamento do projeto"
    elif previstas_tarefas:
        previstas, fonte = sum(previstas_tarefas), "soma das tarefas"
    else:
        previstas, fonte = None, ""
    apontadas = [t["horas_realizadas"] for t in tarefas if t["horas_realizadas"] is not None]
    realizadas = sum(apontadas) if apontadas else None
    consumo = (
        round(100 * realizadas / previstas, 1)
        if previstas is not None and previstas > 0 and realizadas is not None
        else None
    )
    desvio = (
        round(realizadas - previstas, 1)
        if previstas is not None and realizadas is not None
        else None
    )
    return {
        "previstas": previstas,
        "realizadas": realizadas,
        "consumo": consumo,
        "desvio": desvio,
        "fonte_previstas": fonte,
    }


def entregaveis_do_projeto(projeto: Mapping[str, Any]) -> dict[str, int]:
    """Tarefas ligadas a um entregável: quantas existem e quantas estão concluídas."""
    ligadas = [t for t in tarefas_do_projeto(projeto) if t["entregavel_id"]]
    return {
        "total": len(ligadas),
        "concluidos": sum(1 for t in ligadas if t["status"] == CONCLUIDA),
    }


def projeto_atrasado(
    projeto: Mapping[str, Any], situacao: str, *, hoje: date | None = None
) -> bool:
    """Prazo do projeto vencido com o projeto ainda aberto."""
    if situacao not in SITUACOES_ABERTAS:
        return False
    prazo = data_ou_none(planejamento_do_projeto(projeto)["prazo"])
    return prazo is not None and prazo < (hoje or date.today())


def linha_da_carteira(
    projeto: Mapping[str, Any],
    resumo: Mapping[str, Any],
    *,
    hoje: date | None = None,
    integridade: Mapping[str, int] | None = None,
) -> dict[str, Any]:
    """Uma linha da carteira com o planejamento junto do resumo de gestão (``resumir_projeto``).

    ``integridade`` é a contagem por estado de ``core.integridade_tecnica`` (``contagem``): com
    ela, "não atende" inclui utilização acima de 100 % e fator abaixo do mínimo, como no Painel
    industrial. Sem ela, valem as contagens do resumo (só o texto do status do registro).
    """
    referencia = hoje or date.today()
    plano = planejamento_do_projeto(projeto)
    tarefas = tarefas_do_projeto(projeto)
    progresso = progresso_fisico(projeto)
    horas = horas_do_projeto(projeto)
    situacao = _texto(resumo.get("status"))
    atrasadas = [t for t in tarefas if tarefa_atrasada(t, hoje=referencia)]
    prazo_info = situacao_do_prazo(
        plano["prazo"], encerrado=situacao not in SITUACOES_ABERTAS, hoje=referencia
    )
    if integridade is not None:
        nao_atendem = int(integridade.get("Não atendido", 0) or 0)
        desatualizados = int(integridade.get("Desatualizado", 0) or 0)
        com_erro = int(integridade.get("Erro de execução", 0) or 0)
    else:
        nao_atendem = int(resumo.get("registros_nao_atendem", 0) or 0)
        desatualizados = int(resumo.get("registros_desatualizados", 0) or 0)
        com_erro = 0
    pendencias_criticas = (
        nao_atendem
        + desatualizados
        + com_erro
        + int(resumo.get("checklist_vencidos", 0) or 0)
        + len(atrasadas)
    )
    return {
        **dict(resumo),
        "registros_nao_atendem": nao_atendem,
        "registros_desatualizados": desatualizados,
        "registros_com_erro": com_erro,
        "disciplina": plano["disciplina"],
        "prioridade": plano["prioridade"],
        "inicio": plano["inicio"],
        "prazo": plano["prazo"],
        "prazo_data": data_ou_none(plano["prazo"]),
        "inicio_data": data_ou_none(plano["inicio"]),
        "prazo_situacao": prazo_info["situacao"],
        "prazo_dias": prazo_info["dias"],
        "atrasado": projeto_atrasado(projeto, situacao, hoje=referencia),
        "projetistas": plano["projetistas"],
        "progresso": progresso["valor"],
        "progresso_metodo": progresso["metodo"],
        "horas_previstas": horas["previstas"],
        "horas_realizadas": horas["realizadas"],
        "tarefas_total": len(tarefas),
        "tarefas_abertas": sum(1 for t in tarefas if t["status"] != CONCLUIDA),
        "tarefas_atrasadas": len(atrasadas),
        "pendencias_criticas": pendencias_criticas,
        "emissoes": _emissoes(projeto),
    }


def _emissoes(projeto: Mapping[str, Any]) -> int:
    configuracao = projeto.get("configuracao_relatorio")
    if not isinstance(configuracao, Mapping):
        return 0
    emissoes = configuracao.get("emissoes")
    if not isinstance(emissoes, Sequence) or isinstance(emissoes, (str, bytes)):
        return 0
    return sum(1 for item in emissoes if isinstance(item, Mapping))


def indicadores_da_carteira(linhas: Sequence[Mapping[str, Any]]) -> dict[str, int]:
    """Total, em execução, atrasados e concluídos — só projetos, nunca tarefas.

    Em execução (= ativos) = em elaboração ou em verificação; concluído = emitido. Atrasado é
    calculado do prazo informado no planejamento (sem prazo, o projeto não conta como atrasado).
    Pendências críticas somam só os projetos em execução.
    """
    return {
        "total": len(linhas),
        "em_execucao": sum(1 for l in linhas if l["status"] in {EM_ELABORACAO, EM_VERIFICACAO}),
        "em_verificacao": sum(1 for l in linhas if l["status"] == EM_VERIFICACAO),
        "atrasados": sum(1 for l in linhas if l["atrasado"]),
        "concluidos": sum(1 for l in linhas if l["status"] == EMITIDO),
        "ativos": sum(1 for l in linhas if l["status"] in SITUACOES_ABERTAS),
        "pendencias_criticas": sum(
            int(l["pendencias_criticas"]) for l in linhas if l["status"] in SITUACOES_ABERTAS
        ),
        "emissoes": sum(int(l["emissoes"]) for l in linhas),
    }


def corresponde_ao_recorte(linha: Mapping[str, Any], recorte: str) -> bool:
    if recorte in ("", RECORTE_TODOS):
        return True
    if recorte == RECORTE_ATIVOS:
        return linha["status"] in SITUACOES_ABERTAS
    if recorte == RECORTE_ATRASADOS:
        return bool(linha["atrasado"])
    if recorte == RECORTE_PENDENCIAS:
        return linha["status"] in SITUACOES_ABERTAS and int(linha["pendencias_criticas"]) > 0
    if recorte == RECORTE_EMITIDOS:
        return linha["status"] == EMITIDO
    if recorte == RECORTE_PROXIMOS:
        dias = linha.get("prazo_dias")
        return dias is not None and 0 <= dias <= 30
    if recorte == RECORTE_SEM_PRAZO:
        return not linha.get("prazo_data")
    return True


def filtrar_carteira(
    linhas: Iterable[Mapping[str, Any]],
    *,
    busca: str = "",
    disciplinas: Sequence[str] = (),
    responsaveis: Sequence[str] = (),
    situacoes: Sequence[str] = (),
    prioridades: Sequence[str] = (),
    recorte: str = RECORTE_TODOS,
) -> list[dict[str, Any]]:
    """Os mesmos filtros para a lista, o Kanban, o cronograma e a equipe (filtro vazio = todos)."""
    termo = busca.strip().casefold()
    saida = []
    for linha in linhas:
        if disciplinas and linha["disciplina"] not in disciplinas:
            continue
        if responsaveis and linha["responsavel"] not in responsaveis:
            continue
        if situacoes and linha["status"] not in situacoes:
            continue
        if prioridades and (linha["prioridade"] or "Sem prioridade") not in prioridades:
            continue
        if not corresponde_ao_recorte(linha, recorte):
            continue
        if termo:
            alvo = " ".join(
                str(linha.get(chave) or "")
                for chave in (
                    "codigo",
                    "nome",
                    "cliente",
                    "area",
                    "unidade",
                    "tag",
                    "responsavel",
                    "disciplina",
                    "projetistas",
                )
            ).casefold()
            if termo not in alvo:
                continue
        saida.append(dict(linha))
    return saida


def ordenar_por_prioridade_e_prazo(linhas: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Atrasados primeiro, depois prioridade (alta → baixa) e prazo (mais cedo primeiro)."""

    def chave(linha: Mapping[str, Any]) -> tuple[bool, int, bool, date, str]:
        prazo = linha.get("prazo_data")
        return (
            not linha.get("atrasado"),
            ordem_prioridade(linha.get("prioridade")),
            prazo is None,
            prazo or date.max,
            _texto(linha.get("codigo")),
        )

    return sorted((dict(l) for l in linhas), key=chave)


def tarefas_da_carteira(
    projetos: Iterable[Mapping[str, Any]], *, hoje: date | None = None
) -> list[dict[str, Any]]:
    """Todas as tarefas da carteira, cada uma com o projeto e a situação do prazo."""
    linhas = []
    for projeto in projetos:
        for tarefa in tarefas_do_projeto(projeto):
            prazo = situacao_da_tarefa(tarefa, hoje=hoje)
            linhas.append(
                {
                    **tarefa,
                    "projeto_id": _texto(projeto.get("id")),
                    "projeto": f"{_texto(projeto.get('codigo'))} · {_texto(projeto.get('nome'))}",
                    "prazo_data": prazo["prazo"],
                    "prazo_dias": prazo["dias"],
                    "prazo_situacao": prazo["situacao"],
                }
            )
    return linhas


def agenda(
    tarefas: Iterable[Mapping[str, Any]],
    *,
    responsavel: str = "",
    limite: int = 8,
) -> list[dict[str, Any]]:
    """Tarefas abertas da pessoa (ou de todos, sem nome), das atrasadas às mais distantes."""
    nome = responsavel.strip().casefold()
    abertas = [
        dict(t)
        for t in tarefas
        if t["status"] != CONCLUIDA and (not nome or t["responsavel"].casefold() == nome)
    ]
    abertas.sort(
        key=lambda t: (
            t["prazo_dias"] is None,
            t["prazo_dias"] if t["prazo_dias"] is not None else 0,
            ordem_prioridade(t["prioridade"]),
        )
    )
    return abertas[:limite]


def distribuicao_da_equipe(tarefas: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Tarefas e horas planejadas por responsável; "Sem responsável" fica separado."""
    grupos: dict[str, dict[str, Any]] = {}
    for tarefa in tarefas:
        nome = tarefa["responsavel"] or "Sem responsável"
        linha = grupos.setdefault(
            nome,
            {
                "responsavel": nome,
                "tarefas": 0,
                "abertas": 0,
                "atrasadas": 0,
                "horas_previstas": 0.0,
                "horas_realizadas": 0.0,
                "projetos": set(),
            },
        )
        linha["tarefas"] += 1
        if tarefa["status"] != CONCLUIDA:
            linha["abertas"] += 1
        if tarefa.get("prazo_situacao") == PRAZO_VENCIDO:
            linha["atrasadas"] += 1
        linha["horas_previstas"] += tarefa["horas_previstas"] or 0.0
        linha["horas_realizadas"] += tarefa["horas_realizadas"] or 0.0
        if tarefa.get("projeto_id"):
            linha["projetos"].add(tarefa["projeto_id"])
    saida = []
    for linha in grupos.values():
        saida.append({**linha, "projetos": len(linha["projetos"])})
    saida.sort(key=lambda l: (l["responsavel"] == "Sem responsável", -l["abertas"]))
    return saida
