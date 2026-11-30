"""Placa de base padronizada: todos os pés da estrutura com a mesma placa, com o nome do pé das
Reações nas bases e o pilar de cada um."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from streamlit.testing.v1 import AppTest

from core import base_de_pilar as bdp
from core import placa_base_pilares as pbp
from core import reacoes_nas_bases as rb
from core import robot
from core import robot_integracao as ri
from core.project_store import obter_projeto_ativo, salvar_projeto
from tests.test_robot import ARQUIVOS_ROBOT, EXPORTACAO_ROBOT, TIPOS_ROBOT

RAIZ = Path(__file__).resolve().parent.parent
APP = str(RAIZ / "app.py")
PAGINA = "app_pages/placa_de_base.py"
PERFIL = "W 200 x 19,3"


def _portico(perfil_do_pilar_3: str = PERFIL) -> dict:
    """O pórtico 3D do Robot 2027 (dois pilares, nós 1 e 4) com o perfil e o eixo forte."""
    tabelas = {}
    for tipo, nome in zip(TIPOS_ROBOT, ARQUIVOS_ROBOT, strict=True):
        arquivo = EXPORTACAO_ROBOT / f"{nome}.txt"
        (tabela,) = robot.ler_tabelas(arquivo.name, arquivo.read_bytes())
        tabelas[tipo] = robot.Selecao(tabela, 1, robot.colunas_sugeridas(tipo, tabela.linhas[0]))
    modelo = robot.importar(tabelas, robot.Unidades(), "Pórtico", "A")
    dados = robot.dados_do_modelo(modelo)
    perfis = {"1": PERFIL, "2": PERFIL, "3": perfil_do_pilar_3}
    membros = {
        b: replace(cfg, perfil=perfis[b], eixo_forte="Momento 1")
        for b, cfg in dados.membros.items()
    }
    return robot.com_configuracao(modelo, replace(dados, membros=membros))


def _projeto(modelo: dict) -> dict:
    return {robot.CAMPO: modelo, robot.CAMPO_ORIGEM: robot.ROBOT}


def test_cada_no_de_apoio_tem_o_pilar_e_o_mesmo_nome_nas_reacoes():
    modelo = _portico()
    pilares = ri.pilares_nas_bases(modelo, robot.dados_do_modelo(modelo))
    assert {no: p.barra for no, p in pilares.items()} == {1: "1", 4: "3"}
    reacoes = rb.montar_do_robot(modelo)
    assert [(p.rotulo, p.pilar, p.perfil) for p in reacoes.pes] == [
        ("Nó 1", "1", PERFIL),
        ("Nó 4", "3", PERFIL),
    ]
    assert [rb.nome_da_base(p) for p in reacoes.pes] == [
        "Nó 1 · pilar barra 1",
        "Nó 4 · pilar barra 3",
    ]
    # a locação das Reações nas bases mostra o pilar de cada pé
    assert [linha[:3] for linha in rb.linhas_da_locacao(reacoes)] == [
        ["Nó 1", "1", PERFIL],
        ["Nó 4", "3", PERFIL],
    ]
    bases = pbp.bases_do_projeto(_projeto(modelo))
    assert [b.pe for b in bases] == [p.rotulo for p in reacoes.pes]
    assert all(b.casos and b.perfil == PERFIL for b in bases)
    assert bases[0].casos_com_o_pe()[0]["nome"].startswith("Nó 1 · ")


def test_pilar_sem_eixo_forte_fica_de_fora_com_motivo():
    modelo = _portico()
    dados = robot.dados_do_modelo(modelo)
    membros = dict(dados.membros)
    membros["3"] = replace(membros["3"], eixo_forte="")
    bases = pbp.bases_do_projeto(
        _projeto(robot.com_configuracao(modelo, replace(dados, membros=membros)))
    )
    assert [bool(b.casos) for b in bases] == [True, False]
    assert "eixo forte" in bases[1].motivo


def test_resumo_separa_a_envoltoria_pe_a_pe():
    leve = {"n_sd_kN": 50.0, "m_sd_kNm": 1.0, "v_sd_kN": 2.0}
    pesado = {"n_sd_kN": 50.0, "m_sd_kNm": 400.0, "v_sd_kN": 2.0}
    casos = (
        bdp.caso_de_dicionario({"nome": "A1 · ELU 1", **leve}),
        bdp.caso_de_dicionario({"nome": "A1 · ELU 2", **leve}),
        bdp.caso_de_dicionario({"nome": "A2 · ELU 1", **pesado}),
    )
    resultado = bdp.calcular(replace(bdp.EntradaBase(), casos=casos))
    resumo = pbp.resumo_por_pe(resultado)
    assert [r.pe for r in resumo] == ["A1", "A2"]
    assert resumo[1].status == "NÃO OK" and resumo[1].combinacao == "ELU 1"
    assert resumo[0].aproveitamento < resumo[1].aproveitamento


def _abrir(**estado) -> AppTest:
    t = AppTest.from_file(APP, default_timeout=180)
    t.run()
    t.switch_page(PAGINA)
    for chave, valor in estado.items():
        t.session_state[chave] = valor
    t.run()
    assert not t.exception, [str(e.value) for e in t.exception]
    return t


def test_pagina_testa_todos_os_pes_com_a_mesma_placa(banco_com_projeto):
    projeto = obter_projeto_ativo()
    salvar_projeto({**projeto, **_projeto(_portico())}, motivo="Robot")
    t = _abrir(pb_perfil="W 310 x 38,7", pb_todos_pes=True)  # o perfil vem dos pilares
    assert t.subheader[0].value == "Placa padronizada"  # a opção abre a página
    assert t.session_state["pb_perfil"] == PERFIL and t.selectbox(key="pb_perfil").disabled
    assert any(s.value == "Pé a pé" for s in t.subheader)
    tabela = next(d.value for d in t.dataframe if "Combinação que manda" in d.value.columns)
    assert list(tabela["Pé"]) == ["Nó 1", "Nó 4"]
    assert list(tabela["Pilar"]) == ["1", "3"]
    combinacoes = next(d.value for d in t.dataframe if "R_N (kN)" in d.value.columns)
    assert all(nome.startswith(("Nó 1 · ", "Nó 4 · ")) for nome in combinacoes["Combinação"])
    # desligado: um pé de cada vez, pelo seletor com o mesmo nome
    t.toggle(key="pb_todos_pes").set_value(False).run()
    t.radio(key="pb_varias").set_value("varias").run()
    seletor = t.selectbox(key="pb_pilar_modelo")
    assert seletor.options == [
        "Nó 1 · pilar barra 1 — W 200 x 19,3",
        "Nó 4 · pilar barra 3 — W 200 x 19,3",
    ]
    t.button(key="pb_trazer_casos").click().run()
    assert not t.exception
    assert t.session_state["pb_base_do_modelo"] == "Nó 1 · pilar barra 1"
    assert any("Nó 1 · pilar barra 1" in c.value for c in t.caption)


def test_pes_de_outro_perfil_sao_escolhidos_no_topo(banco_com_projeto):
    projeto = obter_projeto_ativo()
    salvar_projeto({**projeto, **_projeto(_portico("W 250 x 32,7"))}, motivo="Robot")
    t = _abrir(pb_todos_pes=True)
    escolha = t.radio(key="pb_perfil_pes")
    assert escolha.options == ["W 200 x 19,3 (Nó 1)", "W 250 x 32,7 (Nó 4)"]
    tabela = next(d.value for d in t.dataframe if "Combinação que manda" in d.value.columns)
    assert list(tabela["Pé"]) == ["Nó 1"]
    escolha.set_value("W 250 x 32,7").run()
    assert not t.exception and t.session_state["pb_perfil"] == "W 250 x 32,7"
    tabela = next(d.value for d in t.dataframe if "Combinação que manda" in d.value.columns)
    assert list(tabela["Pé"]) == ["Nó 4"]


def test_distancia_a_automatica_ou_informada():
    import pytest

    e = bdp.EntradaBase()
    g = bdp.calcular(e).geometria
    assert g.a == g.lx / 2 - g.a1  # automática
    maior = bdp.calcular(replace(e, a_mm=g.a + 50)).geometria
    assert maior.a == g.a + 50 and maior.lx == 2 * (g.a + 50 + g.a1)
    assert {abs(x) for x, _ in maior.posicoes} == {g.a + 50}
    com_lx = bdp.calcular(replace(e, a_mm=g.a + 50, lx_mm=maior.lx + 100)).geometria
    assert com_lx.a == g.a + 50 and com_lx.lx == maior.lx + 100  # sobra borda
    with pytest.raises(bdp.BaseInvalida, match="d/2"):
        bdp.calcular(replace(e, a_mm=g.d / 2 + g.a1 - 5))
    with pytest.raises(bdp.BaseInvalida, match="ℓx"):
        bdp.calcular(replace(e, a_mm=g.a + 50, lx_mm=maior.lx - 10))
    # tipo 2: a é a₂/2, o campo não vale
    tipo2 = replace(e, tipo=bdp.TIPO_2, a_mm=999)
    assert bdp.calcular(tipo2).geometria.a == bdp.calcular(replace(tipo2, a_mm=0)).geometria.a


def test_pagina_aceita_a_informada(banco_isolado):
    t = _abrir(pb_a=0.0)
    assert any("a = " in c.value and "ℓx/2" in c.value for c in t.caption)
    t.number_input(key="pb_a").set_value(260.0).run()
    assert not t.exception
    assert not any("a = " in c.value and "ℓx/2" in c.value for c in t.caption)
