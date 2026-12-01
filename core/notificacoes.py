"""Notificações da carteira: só eventos reais, com a origem e o lugar onde se resolve.

Cada notificação nasce de um dado gravado no projeto — prazo vencido (do projeto, de tarefa ou do
checklist), cálculo desatualizado por mudança de fonte, verificação não atendida e revisão
esperando o verificador. Nada é estimado nem simulado; projeto suspenso, emitido ou arquivado
não cobra ação.

Sem Streamlit.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from core.project_workflow import EM_ELABORACAO, EM_VERIFICACAO

GRAVE = "grave"
ATENCAO = "atencao"
INFORMACAO = "informacao"

_SITUACOES_QUE_COBRAM = frozenset({EM_ELABORACAO, EM_VERIFICACAO})
_ORDEM = {GRAVE: 0, ATENCAO: 1, INFORMACAO: 2}

PAGINA_GESTAO = "app_pages/gestao_projetos.py"
PAGINA_PAINEL = "app_pages/painel_industrial.py"
PAGINA_VALIDACAO = "app_pages/central_validacao.py"


def notificacoes_da_carteira(linhas: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Uma lista ordenada (grave → informação) a partir das linhas da carteira.

    ``linhas`` são as de :func:`core.planejamento.linha_da_carteira`. Cada notificação traz
    ``projeto_id``, ``origem`` (código do projeto), ``tipo``, ``mensagem``, ``gravidade`` e o
    destino (``pagina``, ``vista`` e ``aba``) onde a pendência se resolve.
    """
    saida: list[dict[str, Any]] = []
    for linha in linhas:
        if linha.get("status") not in _SITUACOES_QUE_COBRAM:
            continue
        origem = str(linha.get("codigo") or linha.get("nome") or "Projeto")
        projeto_id = str(linha.get("id") or "")

        def anotar(
            tipo: str,
            mensagem: str,
            gravidade: str,
            pagina: str,
            vista: str = "",
            aba: str = "",
            *,
            _projeto_id: str = projeto_id,
            _origem: str = origem,
        ) -> None:
            saida.append(
                {
                    "projeto_id": _projeto_id,
                    "origem": _origem,
                    "tipo": tipo,
                    "mensagem": mensagem,
                    "gravidade": gravidade,
                    "pagina": pagina,
                    "vista": vista,
                    "aba": aba,
                }
            )

        if int(linha.get("registros_nao_atendem", 0) or 0):
            anotar(
                "Verificação não atendida",
                f"{linha['registros_nao_atendem']} verificação(ões) não atendida(s) "
                "(veredito do módulo, utilização acima de 100 % ou fator abaixo do mínimo).",
                GRAVE,
                PAGINA_PAINEL,
            )
        if int(linha.get("registros_com_erro", 0) or 0):
            anotar(
                "Erro de cálculo",
                f"{linha['registros_com_erro']} registro(s) com resultado inválido: refazer.",
                GRAVE,
                PAGINA_PAINEL,
            )
        if int(linha.get("registros_desatualizados", 0) or 0):
            anotar(
                "Cálculo desatualizado",
                f"{linha['registros_desatualizados']} cálculo(s) usam fontes que mudaram depois "
                "do registro: refazer antes de emitir.",
                GRAVE,
                PAGINA_PAINEL,
            )
        if linha.get("atrasado"):
            dias = linha.get("prazo_dias")
            atraso = f" há {-int(dias)} dia(s)" if isinstance(dias, int) and dias < 0 else ""
            anotar(
                "Prazo do projeto vencido",
                f"O prazo do projeto venceu{atraso}.",
                GRAVE,
                PAGINA_GESTAO,
                "Projeto",
                "resumo",
            )
        if int(linha.get("tarefas_atrasadas", 0) or 0):
            anotar(
                "Tarefas atrasadas",
                f"{linha['tarefas_atrasadas']} tarefa(s) com prazo vencido.",
                ATENCAO,
                PAGINA_GESTAO,
                "Projeto",
                "tarefas",
            )
        if int(linha.get("checklist_vencidos", 0) or 0):
            anotar(
                "Checklist vencido",
                f"{linha['checklist_vencidos']} item(ns) do checklist com prazo vencido.",
                ATENCAO,
                PAGINA_GESTAO,
                "Projeto",
                "tarefas",
            )
        if linha.get("status") == EM_VERIFICACAO:
            anotar(
                "Revisão pendente",
                "Projeto em verificação, aguardando o verificador concluir.",
                INFORMACAO,
                PAGINA_VALIDACAO,
            )
    saida.sort(key=lambda item: (_ORDEM.get(item["gravidade"], 3), item["origem"]))
    return saida
