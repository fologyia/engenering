"""Integridade técnica do projeto: o estado de cada verificação e a consolidação, sem recalcular.

Lê os registros técnicos que os módulos gravaram e classifica cada um num dos estados abaixo.
Não muda equação, fator nem critério: o veredito vem do próprio módulo (``status`` do registro) e
dos mesmos números que a validação do projeto já confere (``core.project_validation``):
utilização registrada acima de 1,0 e fator de segurança abaixo do mínimo gravado no resultado.

Estados (do mais grave para o menos grave na consolidação):

* **Erro de execução** — número inválido (NaN, infinito) no resultado ou status de erro;
* **Não atendido** — o módulo concluiu que não atende, a utilização passa de 100 % ou o fator
  fica abaixo do mínimo registrado;
* **Desatualizado** — uma fonte do cálculo (critério, material, caso de carga, registro de
  origem, modelo) mudou depois do registro (``core.project_dependencies``);
* **Dados insuficientes** — o registro não tem resultado numérico nem veredito;
* **Não verificado** — o registro está pendente, ou um item do escopo físico ainda não tem
  nenhum cálculo ligado a ele;
* **Atendido** — veredito favorável, fontes atuais e utilização dentro do limite;
* **Não aplicável** — cálculo sem critério de aceitação (gera dados para outros: vento, cargas,
  propriedades) ou dispensa registrada pelo módulo; o motivo fica escrito.

A consolidação nunca diz "atendido" se houver falha, erro, cálculo desatualizado ou item sem
verificação, e separa a verificação automática da aprovação formal de engenharia (situação
Emitido + aprovador nomeado).

Sem Streamlit.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any

from core.project_dependencies import (
    STATUS_AUSENTE,
    STATUS_CICLO,
    STATUS_DESATUALIZADO,
    sincronizar_estados_dependencias,
)
from core.project_records import menor_fator_registro, utilizacao_registro
from core.project_workflow import EMITIDO, situacao_atual
from core.technical_modules import resolver_modulo
from core.technical_records import registro_superado

ERRO = "Erro de execução"
NAO_ATENDIDO = "Não atendido"
DESATUALIZADO = "Desatualizado"
DADOS_INSUFICIENTES = "Dados insuficientes"
NAO_VERIFICADO = "Não verificado"
ATENDIDO = "Atendido"
NAO_APLICAVEL = "Não aplicável"

#: Do mais grave para o menos grave: o estado de um grupo é o mais grave dos seus registros.
ESTADOS: tuple[str, ...] = (
    ERRO,
    NAO_ATENDIDO,
    DESATUALIZADO,
    DADOS_INSUFICIENTES,
    NAO_VERIFICADO,
    ATENDIDO,
    NAO_APLICAVEL,
)
_GRAVIDADE = {estado: indice for indice, estado in enumerate(ESTADOS)}

#: Estados que impedem dizer que o projeto está atendido.
ESTADOS_QUE_BLOQUEIAM = frozenset({ERRO, NAO_ATENDIDO, DESATUALIZADO})
ESTADOS_PENDENTES = frozenset({DADOS_INSUFICIENTES, NAO_VERIFICADO})

#: Limite da utilização (demanda/capacidade) — o mesmo da validação do projeto.
LIMITE_UTILIZACAO = 1.0
#: Aviso visual de proximidade do limite; não muda o estado técnico.
LIMIAR_ATENCAO = 0.85

#: Cor e ícone de cada estado (cor + texto + ícone, nunca só a cor).
APARENCIA: dict[str, tuple[str, str]] = {
    ERRO: ("red", ":material/error:"),
    NAO_ATENDIDO: ("red", ":material/cancel:"),
    DESATUALIZADO: ("orange", ":material/update:"),
    DADOS_INSUFICIENTES: ("orange", ":material/data_alert:"),
    NAO_VERIFICADO: ("gray", ":material/radio_button_unchecked:"),
    ATENDIDO: ("green", ":material/check_circle:"),
    NAO_APLICAVEL: ("gray", ":material/remove_circle_outline:"),
}

_DEFASADOS = frozenset({STATUS_DESATUALIZADO, STATUS_AUSENTE, STATUS_CICLO})
_NAO_ATENDE = ("não atende", "nao atende", "reprovado", "não conforme", "nao conforme", "falha")
_ATENDE = ("atende", "aprovado", "conforme", "verificado", "ok", "dentro da faixa")
_PENDENTE = ("pendente", "em elaboração", "em elaboracao", "não avaliad", "nao avaliad")
_SEM_CRITERIO = ("calculado", "resultado", "informativo", "referência", "referencia")
_ERRO_STATUS = ("erro", "inválido", "invalido")
_NAO_APLICAVEL = ("não aplicável", "nao aplicavel", "dispensad")
_ATENCAO = ("atenção", "atencao", "ressalva")


def _texto(valor: Any) -> str:
    return str(valor or "").strip()


def _tem_numero_invalido(valor: Any, profundidade: int = 0) -> bool:
    if profundidade > 6:
        return False
    if isinstance(valor, float):
        return not math.isfinite(valor)
    if isinstance(valor, Mapping):
        return any(_tem_numero_invalido(v, profundidade + 1) for v in valor.values())
    if isinstance(valor, Sequence) and not isinstance(valor, (str, bytes)):
        return any(_tem_numero_invalido(v, profundidade + 1) for v in valor)
    return False


def _tem_numero(valor: Any, profundidade: int = 0) -> bool:
    if profundidade > 6:
        return False
    if isinstance(valor, bool):
        return False
    if isinstance(valor, (int, float)):
        return True
    if isinstance(valor, Mapping):
        return any(_tem_numero(v, profundidade + 1) for v in valor.values())
    if isinstance(valor, Sequence) and not isinstance(valor, (str, bytes)):
        return any(_tem_numero(v, profundidade + 1) for v in valor)
    return False


def _numero(valor: Any) -> float | None:
    if valor is None or isinstance(valor, bool):
        return None
    try:
        numero = float(valor)
    except (TypeError, ValueError):
        return None
    return numero if math.isfinite(numero) else None


def _fator_minimo(resultados: Mapping[str, Any]) -> float | None:
    for chave in ("fator_seguranca_minimo", "meta_fs", "n_requerido"):
        numero = _numero(resultados.get(chave))
        if numero is not None:
            return numero
    return None


def classificar_registro(registro: Mapping[str, Any]) -> dict[str, Any]:
    """Estado de um registro técnico, com o motivo e a utilização (razão D/C) quando houver.

    O registro deve vir com ``estado_dependencias`` sincronizado (ver
    :func:`integridade_do_projeto`); sem ele, a atualidade não é julgada.
    """
    status = _texto(registro.get("status")).casefold()
    resultados = registro.get("resultados")
    resultados = resultados if isinstance(resultados, Mapping) else {}
    utilizacao = utilizacao_registro(registro)
    fator = menor_fator_registro(registro)
    meta = _fator_minimo(resultados)
    dependencias = registro.get("estado_dependencias")
    atualidade = _texto(dependencias.get("status")) if isinstance(dependencias, Mapping) else ""
    motivos_dep = (
        [str(m) for m in dependencias.get("motivos", []) or []]
        if isinstance(dependencias, Mapping)
        else []
    )
    atencao = utilizacao is not None and LIMIAR_ATENCAO <= utilizacao <= LIMITE_UTILIZACAO

    def saida(estado: str, motivo: str) -> dict[str, Any]:
        return {
            "estado": estado,
            "motivo": motivo,
            "utilizacao": utilizacao,
            "fator": fator[1] if fator else None,
            "fator_minimo": meta,
            "atencao": atencao and estado == ATENDIDO,
        }

    if _tem_numero_invalido(resultados) or any(p in status for p in _ERRO_STATUS):
        return saida(ERRO, "Resultado inválido (número não finito ou erro registrado pelo módulo).")
    if any(p in status for p in _NAO_ATENDE):
        return saida(NAO_ATENDIDO, "O módulo concluiu que a verificação não é atendida.")
    if utilizacao is not None and utilizacao > LIMITE_UTILIZACAO:
        return saida(
            NAO_ATENDIDO, f"Utilização de {utilizacao:.0%} acima do limite de 100 % (D/C ≤ 1,0)."
        )
    if fator is not None and meta is not None and fator[1] < meta:
        return saida(
            NAO_ATENDIDO, f"Fator {fator[1]:.2f} abaixo do mínimo registrado ({meta:.2f})."
        )
    if atualidade in _DEFASADOS:
        detalhe = "; ".join(motivos_dep[:2])
        return saida(
            DESATUALIZADO,
            "Uma fonte do cálculo mudou depois do registro"
            + (f": {detalhe}" if detalhe else "")
            + ". Refaça o cálculo.",
        )
    if any(p in status for p in _NAO_APLICAVEL):
        return saida(NAO_APLICAVEL, "Dispensa registrada pelo módulo.")
    if any(p in status for p in _PENDENTE):
        return saida(NAO_VERIFICADO, "Registro com resultado pendente.")
    if any(p in status for p in _ATENCAO):
        resultado = saida(ATENDIDO, "Atende, com atenção indicada pelo módulo (margem reduzida).")
        resultado["atencao"] = True
        return resultado
    tem_veredito = any(p in status for p in _ATENDE)
    if not tem_veredito and utilizacao is None and not _tem_numero(resultados):
        return saida(DADOS_INSUFICIENTES, "O registro não tem resultado numérico nem veredito.")
    if tem_veredito or (utilizacao is not None) or (fator is not None and meta is not None):
        return saida(ATENDIDO, "Veredito favorável do módulo, com as fontes atuais.")
    if any(p in status for p in _SEM_CRITERIO) or status == "":
        return saida(
            NAO_APLICAVEL,
            "Cálculo sem critério de aceitação: gera dados para outras verificações.",
        )
    return saida(
        NAO_APLICAVEL,
        f"Situação '{_texto(registro.get('status'))}' sem critério de aceitação reconhecido.",
    )


def estado_mais_grave(estados: Sequence[str]) -> str:
    if not estados:
        return NAO_VERIFICADO
    return min(estados, key=lambda estado: _GRAVIDADE.get(estado, len(ESTADOS)))


def _pagina_do_registro(registro: Mapping[str, Any]) -> tuple[str, str]:
    modulo = resolver_modulo(_texto(registro.get("modulo_id"))) or resolver_modulo(
        _texto(registro.get("modulo"))
    )
    if modulo is None:
        return _texto(registro.get("modulo")) or "Registro técnico", ""
    return modulo.titulo, modulo.pagina


def integridade_do_projeto(projeto: Mapping[str, Any]) -> dict[str, Any]:
    """Estados por registro, por verificação (módulo) e a consolidação do projeto.

    ``verificacoes`` traz uma linha por módulo com o estado mais grave, a maior utilização, o
    registro governante (o mais grave e, entre iguais, o de maior utilização) e a página do
    módulo. ``sem_verificacao`` lista os itens do escopo físico sem nenhum cálculo ligado.
    """
    sincronizado = sincronizar_estados_dependencias(projeto)
    registros = [
        item
        for item in sincronizado.get("registros_tecnicos", [])
        if isinstance(item, Mapping) and not registro_superado(item)
    ]
    linhas: list[dict[str, Any]] = []
    for registro in registros:
        classificacao = classificar_registro(registro)
        verificacao, pagina = _pagina_do_registro(registro)
        linhas.append(
            {
                "id": _texto(registro.get("id")),
                "titulo": _texto(registro.get("titulo")) or "Registro",
                "peca": _texto(registro.get("peca")),
                "verificacao": verificacao,
                "pagina": pagina,
                "status_modulo": _texto(registro.get("status")),
                "criado_em": _texto(registro.get("criado_em")),
                "componentes_ids": [
                    _texto(v) for v in registro.get("componentes_ids", []) or [] if _texto(v)
                ],
                **classificacao,
            }
        )

    por_verificacao: dict[str, list[dict[str, Any]]] = {}
    for linha in linhas:
        por_verificacao.setdefault(linha["verificacao"], []).append(linha)
    verificacoes = []
    for nome, grupo in por_verificacao.items():
        estado = estado_mais_grave([linha["estado"] for linha in grupo])
        utilizacoes = [linha["utilizacao"] for linha in grupo if linha["utilizacao"] is not None]
        governante = min(
            grupo,
            key=lambda linha: (
                _GRAVIDADE.get(linha["estado"], len(ESTADOS)),
                -(linha["utilizacao"] or 0.0),
            ),
        )
        verificacoes.append(
            {
                "verificacao": nome,
                "pagina": governante["pagina"],
                "registros": len(grupo),
                "estado": estado,
                "utilizacao": max(utilizacoes) if utilizacoes else None,
                "atencao": estado == ATENDIDO and any(linha["atencao"] for linha in grupo),
                "governante": governante["titulo"],
                "governante_id": governante["id"],
                "motivo": governante["motivo"],
                "contagem": {e: sum(1 for l in grupo if l["estado"] == e) for e in ESTADOS},
            }
        )
    verificacoes.sort(
        key=lambda v: (_GRAVIDADE.get(v["estado"], len(ESTADOS)), -(v["utilizacao"] or 0.0))
    )

    ligados = {cid for linha in linhas for cid in linha["componentes_ids"]}
    sem_verificacao = [
        {
            "id": _texto(item.get("id")),
            "rotulo": " · ".join(
                parte for parte in (_texto(item.get("tag")), _texto(item.get("descricao"))) if parte
            )
            or "Item do escopo",
        }
        for item in sincronizado.get("componentes", [])
        if isinstance(item, Mapping)
        and _texto(item.get("id"))
        and _texto(item["id"]) not in ligados
    ]

    contagem = {estado: sum(1 for l in linhas if l["estado"] == estado) for estado in ESTADOS}
    contagem[NAO_VERIFICADO] += len(sem_verificacao)
    return {
        "registros": linhas,
        "verificacoes": verificacoes,
        "sem_verificacao": sem_verificacao,
        "contagem": contagem,
        "consolidacao": consolidar(contagem, total=len(linhas)),
        "aprovacao_formal": aprovacao_formal(projeto),
    }


def consolidar(contagem: Mapping[str, int], *, total: int) -> dict[str, Any]:
    """O estado da verificação automática do projeto, com bloqueios e pendências juntos."""
    bloqueios = {e: int(contagem.get(e, 0)) for e in ESTADOS_QUE_BLOQUEIAM if contagem.get(e)}
    pendencias = {e: int(contagem.get(e, 0)) for e in ESTADOS_PENDENTES if contagem.get(e)}
    if total == 0 and not pendencias:
        estado = NAO_VERIFICADO
        texto = "Nenhum cálculo registrado no projeto: nada foi verificado ainda."
    elif bloqueios:
        estado = estado_mais_grave(list(bloqueios))
        texto = "Há verificações que impedem a aprovação: " + ", ".join(
            f"{n} {e.lower()}" for e, n in bloqueios.items()
        )
        if pendencias:
            texto += "; e pendências: " + ", ".join(
                f"{n} {e.lower()}" for e, n in pendencias.items()
            )
        texto += "."
    elif pendencias:
        estado = estado_mais_grave(list(pendencias))
        texto = (
            "Sem falhas, mas a verificação está incompleta: "
            + ", ".join(f"{n} {e.lower()}" for e, n in pendencias.items())
            + "."
        )
    elif int(contagem.get(ATENDIDO, 0)):
        estado = ATENDIDO
        texto = (
            "Todas as verificações registradas estão atendidas, com as fontes atuais. "
            "Isto não substitui a aprovação formal do engenheiro responsável."
        )
    else:
        estado = NAO_APLICAVEL
        texto = "Os cálculos registrados não têm critério de aceitação (só geram dados)."
    return {"estado": estado, "texto": texto, "bloqueios": bloqueios, "pendencias": pendencias}


def aprovacao_formal(projeto: Mapping[str, Any]) -> dict[str, Any]:
    """Aprovação de engenharia: separada da verificação automática."""
    situacao = situacao_atual(projeto)
    aprovador = _texto(projeto.get("aprovador"))
    if situacao == EMITIDO and aprovador:
        return {
            "aprovado": True,
            "texto": f"Emitido na revisão {int(projeto.get('revisao', 0) or 0):02d}, "
            f"aprovador: {aprovador}.",
        }
    if situacao == EMITIDO:
        return {"aprovado": False, "texto": "Emitido, mas sem aprovador nomeado no cadastro."}
    return {"aprovado": False, "texto": f"Sem aprovação formal (situação: {situacao})."}
