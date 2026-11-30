"""Emendas de pilar padronizadas: as emendas do modelo do Robot (fora das bases), agrupadas pelo
perfil da coluna, cada grupo com a mesma tala."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from streamlit.testing.v1 import AppTest

from components import emendas_do_modelo_ui as emu
from core import emenda_pilar as ep
from core import emendas_padronizadas as epz
from core import load_combinations as comb
from core import robot
from core import robot_integracao as ri
from core.project_store import obter_projeto_ativo, salvar_projeto

RAIZ = Path(__file__).resolve().parent.parent
APP = str(RAIZ / "app.py")
PAGINA = "app_pages/emenda_pilar.py"
ELU = [comb.ELU_NORMAL]

# Pórtico de dois andares: pilares 1 (nó 1→2) e 3 (nó 4→3) embaixo, 4 (2→5) e 5 (3→6) em cima;
# vigas 2 (2–3) e 6 (5–6). As emendas ficam nos nós 2 e 3.
NOS = {1: (0, 0, 0), 2: (0, 0, 3), 3: (4, 0, 3), 4: (4, 0, 0), 5: (0, 0, 6), 6: (4, 0, 6)}
BARRAS = {1: (1, 2), 2: (2, 3), 3: (4, 3), 4: (2, 5), 5: (3, 6), 6: (5, 6)}
#: (N, V, M) do caso 1 (PP) em cada barra; o caso 2 (SC) é o dobro.
PP = {1: (60.0, 4.0, 6.0), 2: (3.0, 12.0, 9.0), 3: (55.0, 3.5, 5.0),
      4: (30.0, 2.5, 4.0), 5: (28.0, 2.0, 3.5), 6: (2.0, 10.0, 8.0)}  # fmt: skip


def _num(x: float) -> str:
    return f"{x:.2f}".replace(".", ",")


def _tabelas() -> dict[str, bytes]:
    nos = ["Nó;X (m);Y (m);Z (m);Norma de apoio;Apoio"]
    for n, (x, y, z) in NOS.items():
        apoio = ";xxxxxx;QA fixed" if z == 0 else ";;"
        nos.append(f" {n};{_num(x)};{_num(y)};{_num(z)}{apoio}")
    barras = ["Barra;Nó 1;Nó 2;Seção;Material;Comprimento (m);Gama (Deg);Tipo;Objeto estrutural"]
    for b, (a, c) in BARRAS.items():
        comprimento = sum((p - q) ** 2 for p, q in zip(NOS[a], NOS[c], strict=True)) ** 0.5
        barras.append(f" {b};{a};{c};IPE 200;ASTM A36;{_num(comprimento)};0,0;Barra simples;Barra")
    casos = [
        "Caso;Legenda;Nome do caso;Natureza;Tipo de análise",
        "1;PP;PP;permanente;Estático - Linear",
        "2;SC;SC;variável;Estático - Linear",
        "3;;ELU normal;variável;Combinação linear",
        "4;;ELS rara;variável;Combinação linear",
    ]
    combinacoes = [
        "Combinações;Nome;Tipo de análise;Tipo de combinação;Natureza do caso;Definição",
        " 3 (C);ELU normal;Combinação linear;ELU;variável;1*1.25+2*1.50",
        " 4 (C);ELS rara;Combinação linear;ELS;variável;(1+2)*1.00",
    ]
    fatores = {"1": 1.0, "2": 2.0, "3 (C)": 1.25 + 3.0, "4 (C)": 3.0}
    esforcos = ["Barra/Ponto/Caso;FX (kN);FY (kN);FZ (kN);MX (kNm);MY (kNm);MZ (kNm)"]
    for b, (n, v, m) in PP.items():
        a, c = BARRAS[b]  # nas pontas, o Robot escreve o número do nó
        for ponto, x in ((str(a), 0.0), ("2/5", 0.25), ("3/5", 0.5), ("4/5", 0.75), (str(c), 1.0)):
            for caso, f in fatores.items():
                momento = m * (1 - 2 * x)
                esforcos.append(
                    f" {b}/ {ponto}/ {caso};{_num(f * n)};0,0;{_num(f * v)};0,0;"
                    f"{_num(f * momento)};0,0"
                )
    reacoes = ["Nó/Caso;FX (kN);FY (kN);FZ (kN);MX (kNm);MY (kNm);MZ (kNm)"]
    for no, barra in ((1, 1), (4, 3)):
        n, v, m = PP[barra]
        for caso, f in fatores.items():
            reacoes.append(f" {no}/ {caso};{_num(-f * v)};0,0;{_num(f * n)};0,0;{_num(-f * m)};0,0")
    return {
        "Nós": "\n".join(nos).encode("utf-8"),
        "Barras": "\n".join(barras).encode("utf-8"),
        "Casos": "\n".join(casos).encode("utf-8"),
        "Combinações": "\n".join(combinacoes).encode("utf-8"),
        "Esforços": "\n".join(esforcos).encode("utf-8"),
        "Reações": "\n".join(reacoes).encode("utf-8"),
    }


def portico_de_dois_andares(de_baixo: str = "W 250 x 44,8", de_cima: str = "W 250 x 32,7") -> dict:
    tabelas = {}
    for tipo, conteudo in _tabelas().items():
        (tabela,) = robot.ler_tabelas(f"{tipo}.txt", conteudo)
        tabelas[tipo] = robot.Selecao(tabela, 1, robot.colunas_sugeridas(tipo, tabela.linhas[0]))
    modelo = robot.importar(tabelas, robot.Unidades(), "Pórtico de dois andares", "A")
    dados = robot.dados_do_modelo(modelo)
    perfis = {"1": de_baixo, "3": de_baixo, "4": de_cima, "5": de_cima}
    membros = {
        b: replace(cfg, perfil=perfis.get(b, "W 250 x 32,7"), eixo_forte="Momento 1")
        for b, cfg in dados.membros.items()
    }
    return robot.com_configuracao(modelo, replace(dados, membros=membros))


def _projeto(modelo: dict) -> dict:
    return {robot.CAMPO: modelo, robot.CAMPO_ORIGEM: robot.ROBOT}


def test_emendas_nos_nos_dos_pilares_sem_as_bases():
    modelo = portico_de_dois_andares()
    dados = robot.dados_do_modelo(modelo)
    emendas = epz.emendas_do_robot(modelo, dados)
    assert [(e.no, e.barra_inferior, e.barra, e.ponta) for e in emendas] == [
        (2, "1", "4", "0"),
        (3, "3", "5", "0"),
    ]
    assert all(e.origem == "troca de perfil" for e in emendas)
    assert emendas[0].nome == "Nó 2 · barra 1 → 4, cota 3,00 m"
    assert {e.perfil_superior for e in emendas} == {"W 250 x 32,7"}


def test_esforcos_iguais_aos_de_trazer_do_modelo():
    modelo = portico_de_dois_andares()
    dados = robot.dados_do_modelo(modelo)
    from core import plano_de_cargas as pc

    plano = pc.plano_do_projeto(_projeto(modelo))
    emenda = epz.emendas_do_robot(modelo, dados)[0]
    casos = epz.casos_no_robot(modelo, dados, plano, emenda, ELU)
    selecionadas = ri.selecionar(modelo, dados, plano, "4", "0", "", comb.ELU_NORMAL)
    assert [c.nome for c in casos] == [s.combinacao for s in selecionadas]
    s = selecionadas[0]
    assert casos[0].N == -s.vetor[0]
    assert casos[0].Mx == s.vetor[3] and casos[0].V == s.vetor[2]


def test_mesmo_perfil_mesma_tala_e_cada_emenda_verificada():
    projeto = epz.emendas_do_projeto(_projeto(portico_de_dois_andares()), ELU, ep.EntradaEmenda())
    assert projeto.origem == epz.ORIGEM_ROBOT
    assert len(projeto.com_entrada) == 2
    (grupo,) = epz.agrupar(projeto.montadas)
    assert grupo.perfis == "W 250 x 32,7 sobre W 250 x 44,8"
    envoltoria = epz.entrada_do_grupo(grupo, ep.EntradaEmenda())
    assert len(envoltoria.casos) == sum(len(m.entrada.casos) for m in grupo.montadas)
    assert envoltoria.casos[0].nome.startswith("Nó 2 · ")
    assert envoltoria.Lx == 3000.0 and envoltoria.a == 0.0
    feitos, pendentes = epz.verificar_todas(projeto, ep.EntradaEmenda())
    assert not pendentes
    (g,) = feitos
    assert g.sugestao.cabe
    talas = {tuple(sorted(epz.talas(v.sugestao.entrada).items())) for v in g.verificadas}
    assert len(talas) == 1  # a mesma tala nas duas emendas
    assert all(v.status in ("OK", "ALERTA") for v in g.verificadas)
    (linha,) = epz.linhas_dos_grupos(feitos)
    assert linha[1] == 2 and linha[-1].startswith("Atende")


def test_dois_perfis_de_coluna_dois_grupos():
    modelo = portico_de_dois_andares()
    dados = robot.dados_do_modelo(modelo)
    membros = dict(dados.membros)
    membros["5"] = replace(membros["5"], perfil="W 250 x 44,8")
    modelo = robot.com_configuracao(modelo, replace(dados, membros=membros))
    projeto = epz.emendas_do_projeto(_projeto(modelo), ELU, ep.EntradaEmenda())
    grupos = epz.agrupar(projeto.montadas)
    assert [g.perfis for g in grupos] == ["W 250 x 32,7 sobre W 250 x 44,8", "W 250 x 44,8"]


def test_perfil_fora_da_emenda_fica_sem_dados():
    projeto = epz.emendas_do_projeto(
        _projeto(portico_de_dois_andares(de_cima='L 3" x 1/4"')), ELU, ep.EntradaEmenda()
    )
    feitos, pendentes = epz.verificar_todas(projeto, ep.EntradaEmenda())
    assert not feitos and len(pendentes) == 2
    assert "famílias" in pendentes[0].motivo


def test_registro_da_pagina_leva_as_emendas():
    projeto = epz.emendas_do_projeto(_projeto(portico_de_dois_andares()), ELU, ep.EntradaEmenda())
    (grupo,) = epz.agrupar(projeto.montadas)
    sugestao = epz.sugerir_do_grupo(grupo, ep.EntradaEmenda())
    verificadas = epz.verificar_com(grupo, sugestao.entrada)
    registro = epz.com_as_emendas(ep.registro(ep.calcular(sugestao.entrada)), grupo, verificadas)
    assert "padronizada (2 emendas)" in registro["titulo"]
    assert "Nó 2" in registro["entradas"]["emendas_com_esta_tala"]
    assert registro["resultados"]["tabelas_memorial"][-1]["subtitulo"].startswith("Emendas com")


def _abrir(**estado) -> AppTest:
    t = AppTest.from_file(APP, default_timeout=180)
    t.run()
    t.switch_page(PAGINA)
    for chave, valor in estado.items():
        t.session_state[chave] = valor
    t.run()
    assert not t.exception, [str(e.value) for e in t.exception]
    return t


def test_pagina_com_a_emenda_padronizada(banco_com_projeto):
    projeto = obter_projeto_ativo()
    salvar_projeto({**projeto, **_projeto(portico_de_dois_andares())}, motivo="Robot")
    t = _abrir(emp_padronizada=True)
    assert t.subheader[0].value == "Emenda padronizada"  # a opção abre a página
    assert t.session_state["emp_perfil_s"] == "W 250 x 32,7"
    assert t.session_state["emp_perfil_i"] == "W 250 x 44,8"
    assert t.selectbox(key="emp_perfil_s").disabled
    casos = t.session_state[emu.CASOS_BASE]
    assert {c["Caso"].split(" · ")[0] for c in casos} == {"Nó 2", "Nó 3"}
    assert any(s.value.startswith("Emenda a emenda") for s in t.subheader)
    tabela = next(d.value for d in t.dataframe if "Talas da mesa" in d.value.columns)
    assert list(tabela["Emenda"]) == [
        "Nó 2 · barra 1 → 4, cota 3,00 m",
        "Nó 3 · barra 3 → 5, cota 3,00 m",
    ]
    assert len(set(tabela["Talas da mesa"])) == 1  # a mesma tala nas duas
    # trocou o parafuso: as talas são sugeridas de novo para a coluna
    t.selectbox(key="emp_diam").set_value('5/8"').run()
    assert not t.exception
    t.run()
    assert not t.exception
    # todas as emendas de uma vez, no fim da página
    t.toggle(key="emp_verificar_todas").set_value(True).run()
    assert not t.exception
    assert any("Tala da mesa" in d.value.columns for d in t.dataframe)
    # desligada: uma emenda de cada vez, com o Trazer do modelo do Robot
    t.toggle(key="emp_padronizada").set_value(False).run()
    assert not t.exception
    assert not t.selectbox(key="emp_perfil_s").disabled
