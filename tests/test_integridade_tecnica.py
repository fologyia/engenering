"""Integridade técnica: cada estado sai do registro, e a consolidação nunca aprova falha."""

from __future__ import annotations

import math

from core import integridade_tecnica as it
from core.project_store import (
    criar_item,
    criar_projeto,
    obter_projeto,
    registrar_calculo_tecnico,
    salvar_projeto,
)
from core.projeto_documento import novo_projeto_documento


def _registro(status: str, resultados: dict | None = None, **extra) -> dict:
    return {"status": status, "resultados": resultados or {}, **extra}


def test_cada_estado_vem_de_um_dado_do_registro():
    casos = {
        it.ATENDIDO: _registro("Atende", {"utilizacao": 0.62}),
        it.NAO_ATENDIDO: _registro("Não atende", {"utilizacao": 0.5}),
        it.ERRO: _registro("Atende", {"utilizacao": math.nan}),
        it.DADOS_INSUFICIENTES: _registro("Registrado", {}),
        it.NAO_VERIFICADO: _registro("Pendente", {"x": 1.0}),
        it.NAO_APLICAVEL: _registro("Calculado", {"pressao_kPa": 1.2}),
        it.DESATUALIZADO: _registro(
            "Atende",
            {"utilizacao": 0.4},
            estado_dependencias={"status": "Desatualizado", "motivos": ["Critério alterado"]},
        ),
    }
    for esperado, registro in casos.items():
        assert it.classificar_registro(registro)["estado"] == esperado, esperado


def test_utilizacao_de_112_porcento_nao_atende_mesmo_com_status_atende():
    # O exemplo da especificação: chumbadores a 112 % com limite de 100 %.
    resultado = it.classificar_registro(_registro("Atende", {"utilizacao": 1.12}))
    assert resultado["estado"] == it.NAO_ATENDIDO
    assert "112%" in resultado["motivo"]
    assert (
        it.classificar_registro(_registro("Atende", {"utilizacao": 1.0}))["estado"] == it.ATENDIDO
    )


def test_aviso_de_85_porcento_nao_muda_o_estado():
    perto = it.classificar_registro(_registro("Atende", {"utilizacao": 0.91}))
    assert perto["estado"] == it.ATENDIDO and perto["atencao"]
    longe = it.classificar_registro(_registro("Atende", {"utilizacao": 0.62}))
    assert not longe["atencao"]
    atencao = it.classificar_registro(_registro("Atenção", {"fator_seguranca": 1.3}))
    assert atencao["estado"] == it.ATENDIDO and atencao["atencao"]


def test_fator_abaixo_do_minimo_registrado_nao_atende():
    registro = _registro("Atende", {"fator_seguranca": 1.2, "fator_seguranca_minimo": 1.5})
    assert it.classificar_registro(registro)["estado"] == it.NAO_ATENDIDO


def test_consolidacao_nunca_aprova_falha_erro_desatualizado_ou_falta():
    assert it.consolidar({it.ATENDIDO: 3}, total=3)["estado"] == it.ATENDIDO
    assert it.consolidar({it.ATENDIDO: 3, it.NAO_ATENDIDO: 1}, total=4)["estado"] == it.NAO_ATENDIDO
    assert (
        it.consolidar({it.ATENDIDO: 3, it.DESATUALIZADO: 1}, total=4)["estado"] == it.DESATUALIZADO
    )
    assert (
        it.consolidar({it.ATENDIDO: 3, it.ERRO: 1, it.NAO_ATENDIDO: 1}, total=5)["estado"]
        == it.ERRO
    )
    pendente = it.consolidar({it.ATENDIDO: 3, it.NAO_VERIFICADO: 1}, total=3)
    assert pendente["estado"] == it.NAO_VERIFICADO and "incompleta" in pendente["texto"]
    assert it.consolidar({}, total=0)["estado"] == it.NAO_VERIFICADO
    juntos = it.consolidar({it.NAO_ATENDIDO: 1, it.DADOS_INSUFICIENTES: 2}, total=3)
    assert "pendências" in juntos["texto"]  # bloqueios e pendências aparecem juntos


def test_projeto_agrupa_por_verificacao_e_aponta_o_governante_e_o_escopo_sem_calculo():
    projeto = novo_projeto_documento("P", codigo="P-1")
    suporte = criar_item(tag="SUP-01", descricao="Suporte")
    viga = criar_item(tag="V-02", descricao="Viga")
    projeto["componentes"] = [suporte, viga]
    projeto["registros_tecnicos"] = [
        {
            "id": "r1",
            "modulo_id": "placa_de_base",
            "titulo": "Pilar A1",
            "status": "Atende",
            "resultados": {"utilizacao": 0.7},
            "componentes_ids": [suporte["id"]],
        },
        {
            "id": "r2",
            "modulo_id": "placa_de_base",
            "titulo": "Pilar A3 — chumbadores",
            "status": "Atende",
            "resultados": {"utilizacao": 1.12},
        },
        {"id": "r3", "modulo_id": "placa_de_base", "titulo": "Antigo", "status": "Superado"},
    ]
    leitura = it.integridade_do_projeto(projeto)
    [placa] = leitura["verificacoes"]
    assert placa["verificacao"] == "Placas de base"
    assert placa["pagina"] == "app_pages/placa_de_base.py"
    assert placa["estado"] == it.NAO_ATENDIDO and placa["registros"] == 2
    assert placa["governante"] == "Pilar A3 — chumbadores"
    assert placa["utilizacao"] == 1.12
    assert [item["rotulo"] for item in leitura["sem_verificacao"]] == ["V-02 · Viga"]
    assert leitura["contagem"][it.NAO_VERIFICADO] == 1
    assert leitura["consolidacao"]["estado"] == it.NAO_ATENDIDO
    assert not leitura["aprovacao_formal"]["aprovado"]


def test_premissa_alterada_marca_o_calculo_como_desatualizado(banco_isolado):
    """Aceite da página 9: mudar um critério sinaliza revalidação nos cálculos dependentes."""
    projeto = criar_projeto("P", codigo="P-2", objetivo="Verificar.")
    projeto["criterios_projeto"] = {"seguranca": {"fator_seguranca_minimo": 1.5}}
    projeto = salvar_projeto(projeto)
    registrar_calculo_tecnico(
        projeto["id"],
        {
            "modulo_id": "analise_estatica",
            "titulo": "Ponto P1",
            "status": "Atende",
            "resultados": {"fator_seguranca": 2.0},
        },
    )
    antes = it.integridade_do_projeto(obter_projeto(projeto["id"]))
    assert antes["consolidacao"]["estado"] == it.ATENDIDO
    alterado = obter_projeto(projeto["id"])
    alterado["criterios_projeto"] = {"seguranca": {"fator_seguranca_minimo": 2.5}}
    salvar_projeto(alterado)
    depois = it.integridade_do_projeto(obter_projeto(projeto["id"]))
    assert depois["registros"][0]["estado"] == it.DESATUALIZADO
    assert depois["consolidacao"]["estado"] == it.DESATUALIZADO
