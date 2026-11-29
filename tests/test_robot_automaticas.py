"""Combinações automáticas do Robot (ELU/1, ELU/2… e as envoltórias ELU+, ELU-) e a aba
Envoltória/Extremos, no formato do relatório completo que o Robot salva em RTF."""

from __future__ import annotations

import pytest

from core import load_combinations as comb
from core import plano_de_cargas as pc
from core import reacoes_nas_bases as rb
from core import robot
from core import robot_integracao as ri

NOS = """Nó;X (m);Y (m);Z (m);Norma de apoio;Apoio
1;0,0;0,0;0,0;xxxxxx;Engastado
2;0,0;0,0;3,00;;
3;4,00;0,0;3,00;;
4;4,00;0,0;0,0;xxxxxx;Engastado
"""
BARRAS = """Barra;Nó 1;Nó 2;Seção;Material;Comprimento (m);Gama (Deg);Tipo
1;1;2;IPE 200;ASTM A36;3,00;0,0;Barra simples
2;2;3;IPE 200;ASTM A36;4,00;0,0;Barra simples
3;4;3;IPE 200;ASTM A36;3,00;0,0;Barra simples
"""
# Como no relatório do Robot: as combinações automáticas vêm na tabela de casos, sem natureza.
CASOS = """Caso;Legenda;Nome do caso;Natureza;Tipo de análise
1;PP;Peso Próprio;Estruturas metálicas;Estático - Linear
2;SC;Sobrecarga;Sobrecarga A;Estático - Linear
3;;ELU;;Estático - Linear
4;;ELU+;;Estático - Linear
5;;ELU-;;Estático - Linear
6;;ELS;;Estático - Linear
"""
COMBINACOES = "Combinações;Nome;Tipo de análise;Tipo de combinação;Natureza do caso;Definição\n"


def _esforcos(marcar: bool = False) -> str:
    linhas = ["Barra/Nó/Caso;FX (kN);FY (kN);FZ (kN);MX (kNm);MY (kNm);MZ (kNm)"]
    valores = {"1": 10.0, "2": 20.0, "ELU/1": 42.5, "ELU/2": 30.0, "ELU+": 42.5, "ELS/1": 30.0}
    for barra, nos in (("1", (1, 2)), ("2", (2, 3)), ("3", (4, 3))):
        for no in nos:
            for caso, v in valores.items():
                fx = f"{v:.2f}".replace(".", ",") + (">>" if marcar and caso == "ELU/1" else "")
                linhas.append(f"{barra}/ {no}/ {caso};{fx};0,0;1,00;0,0;-1,50;0,0")
    return "\n".join(linhas) + "\n"


def _reacoes() -> str:
    linhas = ["Nó/Caso;FX (kN);FY (kN);FZ (kN);MX (kNm);MY (kNm);MZ (kNm)"]
    for no in (1, 4):
        for caso, fz in (("1", 9.0), ("2", 18.0), ("ELU+", 40.0), ("ELU-", -5.0)):
            linhas.append(f"{no}/ {caso};0,0;0,0;{fz:.2f};0,0;0,0;0,0".replace(".", ","))
    linhas += ["", "Caso 1;Peso Próprio", "Soma de val.;0,0;0,0;18,00;0,0;0,0;0,0"]
    return "\n".join(linhas) + "\n"


def _selecoes(esforcos: str) -> dict[str, robot.Selecao]:
    textos = {
        "Nós": NOS,
        "Barras": BARRAS,
        "Casos": CASOS,
        "Combinações": COMBINACOES,
        "Esforços": esforcos,
        "Reações": _reacoes(),
    }
    saida = {}
    for tipo, texto in textos.items():
        (tabela,) = robot.ler_tabelas(f"{tipo}.txt", texto.encode("utf-8"))
        saida[tipo] = robot.Selecao(tabela, 1, robot.colunas_sugeridas(tipo, tabela.linhas[0]))
    return saida


def test_combinacoes_automaticas_pelo_nome_e_envoltorias_ignoradas():
    modelo = robot.importar(_selecoes(_esforcos()), robot.Unidades(), "Pórtico", "A")
    casos = modelo["casos"]
    assert casos["1"]["tipo"] == casos["2"]["tipo"] == "Casos"
    assert casos["1"]["legenda"] == "PP"
    assert casos["3"]["tipo"] == "Combinações" and casos["3"]["automatica"]
    assert casos["3"]["estado"] == comb.ELU_NORMAL
    assert casos["6"]["tipo"] == "Combinações" and casos["6"]["estado"] == ""
    assert {"3/1", "3/2", "6/1"} <= casos.keys()
    assert casos["3/2"]["nome"] == "ELU/2" and casos["3/2"]["estado"] == comb.ELU_NORMAL
    # ELU+ e ELU- são envoltórias: fora dos casos, dos esforços e das reações.
    assert "4" not in casos and "5" not in casos
    assert modelo["envoltorias_ignoradas"] == ["4 · ELU+", "5 · ELU-"]
    dados = robot.dados_do_modelo(modelo)
    assert "4" not in dados.casos and dados.casos["3/1"].membros["1"][0].n == -42.5
    reacoes = rb.montar_do_robot(modelo)
    assert set(reacoes.casos) == {"1", "2"}  # só os casos simples vão ao civil


def test_verificacao_usa_as_componentes_da_combinacao_automatica():
    modelo = robot.importar(_selecoes(_esforcos()), robot.Unidades(), "Pórtico", "A")
    dados = robot.dados_do_modelo(modelo)
    preparo = robot.preparar_combinacoes(modelo, dados, pc.PlanoDeCargas(()), [comb.ELU_NORMAL])
    nomes = {nome for vetores in preparo.resultados.values() for nome, _, _ in vetores}
    assert nomes and all("ELU/" in n for n in nomes)


def test_estado_da_familia_vale_para_as_componentes():
    modelo = robot.importar(_selecoes(_esforcos()), robot.Unidades(), "Pórtico", "A")
    novo = robot.atualizar_casos(modelo, {"6": {"estado": comb.ELS_RARA}}, robot.ROBOT)
    assert novo["casos"]["6"]["estado"] == novo["casos"]["6/1"]["estado"] == comb.ELS_RARA
    assert novo["casos"]["3/1"]["estado"] == comb.ELU_NORMAL


def test_aba_envoltoria_e_recusada_com_explicacao():
    selecoes = _selecoes(_esforcos(marcar=True))
    assert robot.de_extremos(selecoes["Esforços"].tabela)
    assert not robot.de_extremos(selecoes["Reações"].tabela)
    with pytest.raises(robot.ImportacaoRobotInvalida, match="aba Valores"):
        robot.importar(selecoes, robot.Unidades(), "Pórtico", "A")


def test_memorial_recebe_o_quadro_dos_casos():
    modelo = robot.importar(_selecoes(_esforcos()), robot.Unidades(), "Pórtico", "A")
    tabela = robot.tabela_dos_casos(modelo)
    ids = [linha[0] for linha in tabela["linhas"]]
    assert ids == ["1", "2", "3", "6"]  # as componentes ficam resumidas na família
    assert tabela["linhas"][2][4] == "Combinação automática (2 componentes)"
    assert "ELU+" in tabela["legenda"]
    projeto = {robot.CAMPO: modelo, robot.CAMPO_ORIGEM: robot.ROBOT, "id": 1}
    registro = ri.registrar({"resultados": {}}, ri.fonte(projeto))
    assert registro["resultados"]["tabelas_memorial"][0] == tabela  # e as definições, se houver
    detalhe = ri.registrar({"resultados": {}}, ri.fonte(projeto, barra="1"))
    assert "tabelas_memorial" not in detalhe["resultados"]


def test_perfis_e_acos_com_o_nome_da_base_do_robot():
    assert robot.perfil_do_robot("W 200x22.5") == "W 200 x 22,5"
    assert robot.perfil_do_robot("W 150x13") == "W 150 x 13,0"
    assert robot.perfil_do_robot("L 64x64x6.1") == 'L 2 1/2" × 1/4"'  # aba e massa (kg/m)
    assert robot.perfil_do_robot("IPE 200") == ""  # fora do padrão: fica para confirmar
    assert robot.perfil_do_robot("W 200x99") == ""
    assert robot.aco_do_robot("ASTM A572 Gr.50") == "ASTM A572 Gr 50"
    texto = BARRAS.replace("IPE 200", "W 200x22.5")
    (tabela,) = robot.ler_tabelas("Barras.txt", texto.encode("utf-8"))
    selecoes = _selecoes(_esforcos())
    selecoes["Barras"] = robot.Selecao(
        tabela, 1, robot.colunas_sugeridas("Barras", tabela.linhas[0])
    )
    modelo = robot.importar(selecoes, robot.Unidades(), "Pórtico", "A")
    cfg = robot.dados_do_modelo(modelo).membros["1"]
    assert (cfg.perfil, cfg.eixo_forte) == ("W 200 x 22,5", "Momento 1")


def test_combinacao_pela_definicao_soma_os_casos_simples():
    """Tabela "Combinações de tabela" do Robot (ELU/ e o número separados por tabulação) e os
    esforços só dos casos simples: cada componente sai pela soma com os fatores."""
    selecoes = _selecoes(_esforcos())
    definicao = (
        "Combinações/Comp.\tDefinição\n"
        "ELU/\t1\t1*1.25 + 2*1.50\n"
        "ELU/\t3\t1*1.00 + 2*1.50\n"
        "ELS/\t2\t1*1.00 + 2*0.40\n"
    )
    (tabela,) = robot.ler_tabelas("Combinações.txt", definicao.encode("utf-8"))
    assert tabela.linhas[1] == ("ELU/1", "1*1.25 + 2*1.50")
    selecoes["Combinações"] = robot.Selecao(
        tabela, 1, robot.colunas_sugeridas("Combinações", tabela.linhas[0])
    )
    modelo = robot.importar(selecoes, robot.Unidades(), "Pórtico", "A")
    casos = modelo["casos"]
    assert casos["3/3"]["componentes"] == {"1": 1.0, "2": 1.5}
    assert casos["3/3"]["nome"] == "ELU/3" and casos["3/3"]["estado"] == comb.ELU_NORMAL
    assert casos["6/2"]["componentes"] == {"1": 1.0, "2": 0.4}
    assert set(modelo["combinacoes_por_superposicao"]) == {"3/3", "6/2"}
    assert "3/1" not in modelo["combinacoes_por_superposicao"]  # veio com esforços próprios
    dados = robot.dados_do_modelo(modelo)
    ponto = dados.casos["3/3"].membros["1"][0]
    assert ponto.n == pytest.approx(1.0 * -10.0 + 1.5 * -20.0)
    assert ponto.m1 == pytest.approx(2.5 * -1.5)
    preparo = robot.preparar_combinacoes(modelo, dados, pc.PlanoDeCargas(()), [comb.ELU_NORMAL])
    nomes = {nome for vetores in preparo.resultados.values() for nome, _, _ in vetores}
    assert any("ELU/3" in n for n in nomes)
    quadro = robot.tabela_das_combinacoes(modelo)
    assert ["ELU/3", comb.ELU_NORMAL, "1,00 × PP + 1,50 × SC", "Soma dos casos simples"] in (
        quadro["linhas"]
    )


def test_comprimentos_de_flambagem_da_tabela_membros():
    assert robot._lista_de_barras("1para3 5 7para11Por2") == ["1", "2", "3", "5", "7", "9", "11"]
    texto = BARRAS.replace("IPE 200", "W 200x22.5")
    (barras,) = robot.ler_tabelas("Barras.txt", texto.encode("utf-8"))
    membros = (
        "Membro;Nome;Componentes;Grupo de normas;Seção;Tipo;Ly (m);Lz (m)\n"
        "1;Pilar_1;1;(N/A);W 200x22.5;Barra simples;3,00;1,50\n"
        "2;Viga_2;2 3;(N/A);W 200x22.5;Barra simples;4,00;2,00\n"
    )
    (tabela,) = robot.ler_tabelas("Membros.txt", membros.encode("utf-8"))
    selecoes = _selecoes(_esforcos())
    selecoes["Barras"] = robot.Selecao(
        barras, 1, robot.colunas_sugeridas("Barras", barras.linhas[0])
    )
    selecoes["Membros"] = robot.Selecao(
        tabela, 1, robot.colunas_sugeridas("Membros", tabela.linhas[0])
    )
    modelo = robot.importar(selecoes, robot.Unidades(), "Pórtico", "A")
    membros_cfg = robot.dados_do_modelo(modelo).membros
    # Ly do Robot é em torno do y local, o eixo forte do W (Momento 1): vale L_x.
    assert (membros_cfg["1"].lx_m, membros_cfg["1"].ly_m) == (3.0, 1.5)
    assert (membros_cfg["3"].lx_m, membros_cfg["3"].ly_m) == (4.0, 2.0)
    assert modelo["comprimentos_do_robot"] == ["1", "2", "3"]


def _com_definicao_e_deslocamentos():
    selecoes = _selecoes(_esforcos())
    definicao = (
        "Combinações/Comp.;Definição\n"
        "ELU/ 1;1*1.25 + 2*1.50\n"
        "ELU/ 2;1*1.00 + 2*1.00\n"
        "ELU/ 3;1*1.00 + 2*1.50\n"
        "ELS/ 2;1*1.00 + 2*0.40\n"
    )
    deslocamentos = (
        "Nó/Caso;UX (mm);UY (mm);UZ (mm);RX (Rad);RY (Rad);RZ (Rad)\n"
        "2/ 1;1,0;0,0;-0,5;0;0;0\n"
        "2/ 2;2,0;1,0;-1,0;0;0;0\n"
        "2/ ELU+;9,0;9,0;9,0;0;0;0\n"
        "3/ 1;0,5;0,0;-0,2;0;0;0\n"
        "3/ 2;1,0;0,0;-0,4;0;0;0\n"
    )
    for tipo, texto in (("Combinações", definicao), ("Deslocamentos", deslocamentos)):
        (tabela,) = robot.ler_tabelas(f"{tipo}.txt", texto.encode("utf-8"))
        selecoes[tipo] = robot.Selecao(tabela, 1, robot.colunas_sugeridas(tipo, tabela.linhas[0]))
    return robot.importar(selecoes, robot.Unidades(), "Pórtico", "A")


def test_reacoes_das_combinacoes_pela_soma_para_a_placa_de_base():
    modelo = _com_definicao_e_deslocamentos()
    reacoes = ri.reacoes_combinadas(modelo, pc.PlanoDeCargas(()), 1, comb.ELU_NORMAL)
    elu3 = next(v for k, v in reacoes.items() if "3/3" in k)
    assert elu3[2] == pytest.approx(1.0 * 9.0 + 1.5 * 18.0)  # FZ do nó 1
    assert not any(k.startswith("Robot 3 ") for k in reacoes)  # a família não tem reação própria
    assert set(rb.montar_do_robot(modelo).casos) == {"1", "2"}  # o civil continua com os simples


def test_deslocamentos_de_servico_pela_soma_e_limite_anglo():
    from core import criterio_anglo as ca
    from core import robot_deslocamentos as rdl

    modelo = _com_definicao_e_deslocamentos()
    assert modelo["deslocamentos"]["6/2"]["2"] == pytest.approx([1.0 + 0.8, 0.4, -0.5 - 0.4])
    assert "4" not in modelo["deslocamentos"]  # ELU+ é envoltória
    assert rdl.familias_de_servico(modelo) == {"3": "ELU", "6": "ELS"}
    limite = ca.LimiteDeDeslocamento("Teste", 400, base="H")
    linhas = rdl.horizontais(modelo, "6", limite)
    no2 = next(r for r in linhas if r.elemento == "Nó 2")
    assert no2.referencia_m == pytest.approx(3.0)
    assert no2.deslocamento_mm == pytest.approx((1.8**2 + 0.4**2) ** 0.5)
    assert no2.limite_mm == pytest.approx(7.5) and no2.status == rdl.OK


def _projeto_com_modelo():
    from core.projeto_documento import novo_projeto_documento

    modelo = _com_definicao_e_deslocamentos()
    projeto = novo_projeto_documento("Plataforma", codigo="PLT-01")
    projeto.update({"id": "p1", robot.CAMPO: modelo, robot.CAMPO_ORIGEM: robot.ROBOT})
    return projeto, modelo


def test_memorial_recebe_modelo_casos_combinacoes_e_apoios_do_modelo():
    from core import memorial_modelo as mmod

    projeto, _ = _projeto_com_modelo()
    dados = mmod.dados_do_modelo(projeto)
    resumo = dict(map(tuple, dados["resumo"]["linhas"]))
    assert resumo["Programa"] == "Autodesk Robot Structural Analysis"
    assert resumo["Nós e barras"] == "4 nós · 3 barras"
    assert [l[0] for l in dados["casos"]["linhas"]] == ["1", "2"]
    assert any(l[0] == "ELU/3" for l in dados["combinacoes"]["linhas"])
    apoio = dados["apoios"]["linhas"][0]
    # N máx. no nó 1: ELU/1 = 1,25 × 9 + 1,5 × 18 = 38,25 kN de compressão.
    assert apoio[0] == "Nó 1" and apoio[1] == ("38,25", "ELU/1")
    quadros = mmod.quadros_anglo(projeto, dados)
    assert quadros["reacoes"][0][:2] == ["Nó 1", "ELU/1"] and len(quadros["reacoes"][0]) == 8
    assert all(len(l) == 4 for l in quadros["casos"] + quadros["perfis"] + quadros["elu_comb"])


def test_bloco_de_origem_igual_em_todo_componente():
    from core import memorial_modelo as mmod

    projeto, modelo = _projeto_com_modelo()
    dados = robot.dados_do_modelo(modelo)
    linhas = ri.selecionar(modelo, dados, pc.PlanoDeCargas(()), "1", "0", "", comb.ELU_NORMAL)
    registro = ri.registrar(
        {"entradas": {}, "resultados": {}}, ri.fonte(projeto, barra="1", linhas=linhas[:1])
    )
    origem = dict(map(tuple, mmod.origem_dos_esforcos(registro)))
    assert origem["Programa"] == "Autodesk Robot Structural Analysis"
    assert origem["Elemento do modelo"] == "Barra 1"
    assert origem["Combinação que governa"] == linhas[0].combinacao
    from core.memorial_verificacoes import pares_de_entrada

    assert not any(
        "robot" in rotulo.casefold() for rotulo, _ in pares_de_entrada(registro, str, str)
    )
    sw = mmod.com_origem_solidworks({"entradas": {}}, {"esforcos_do_modelo": {}}, elemento="X")
    assert mmod.origem_dos_esforcos(sw) == []  # sem resultados do SolidWorks, sem bloco


def test_anglo_reacoes_nas_bases_fora_da_placa_e_resumo_com_solicitacao():
    from core import memorial_anglo as ma

    assert (
        ma._secao_calculo({"modulo_id": "reacoes_nas_bases", "titulo": "Reações nas bases"})
        == "modelo"
    )
    assert ma._DESTINOS_EMISSAO["modelo"] == "entradas"
    registro = {
        "resultados": {
            "verificações": [
                {
                    "verificação": "Tração",
                    "solicitante": 10.0,
                    "resistente": 50.0,
                    "unidade": "kN",
                    "aproveitamento_pct": 20.0,
                    "status": "OK",
                },
                {
                    "verificação": "Esbeltez",
                    "solicitante": 234.0,
                    "resistente": 200.0,
                    "unidade": "",
                    "aproveitamento_pct": 117.0,
                    "status": "NÃO OK",
                },
            ]
        }
    }
    assert ma._solicitacao_e_resistencia(registro) == ["Esbeltez: 234,00", "200,00"]
    projeto, _ = _projeto_com_modelo()
    for layout in ("emissao", "completo"):
        projeto["configuracao_relatorio"] = {"anglo": {"layout": layout}}
        modelo = ma.montar_modelo_anglo(projeto)
        assert modelo["tabelas_anglo"]["modelo_estrutural"]
        assert ma.gerar_word_anglo(modelo)[:2] == b"PK"


DEFLEXOES_POR_BARRA = """Barra/Caso;UX (mm);UY (mm);UZ (mm)
 1/ 1;0,0;-0,0;0,1
 2/ 1;0,0;0,0;-1,0
 2/ 2;0,0;0,1;-2,0
 2/ ELU+;0,0;0,4;0,6
 2/ ELU-;-0,0;-0,2;-4,5
 2/ ELS+;0,0;0,3;0,5
 2/ ELS-;-0,0;-0,1;-3,0
"""


def test_deflexoes_por_barra_usam_a_envoltoria_do_robot_e_nao_somam_maximos():
    from core import criterio_anglo as ca
    from core import robot_deslocamentos as rdl

    casos = CASOS + "7;;ELS+;;Estático - Linear\n8;;ELS-;;Estático - Linear\n"
    selecoes = _selecoes(_esforcos())
    definicao = "Combinações/Comp.;Definição\nELS/ 1;1*1.00 + 2*1.00\n"
    for tipo, texto in (
        ("Casos", casos),
        ("Combinações", definicao),
        ("Deflexões", DEFLEXOES_POR_BARRA),
    ):
        (tabela,) = robot.ler_tabelas(f"{tipo}.txt", texto.encode("utf-8"))
        selecoes[tipo] = robot.Selecao(tabela, 1, robot.colunas_sugeridas(tipo, tabela.linhas[0]))
    assert robot.ID_DEFLEXAO.nome in selecoes["Deflexões"].colunas
    modelo = robot.importar(selecoes, robot.Unidades(), "Pórtico", "A")
    assert modelo["deflexoes"]["2"]["2"] == {robot.MAXIMO_DA_BARRA: [0.0, 0.1, -2.0]}
    # O máximo de cada caso cai num ponto diferente da barra: ELS/1 não é a soma dos máximos.
    assert "6/1" not in modelo["deflexoes"]
    assert modelo["deflexoes_envoltorias"]["6"]["2"] == pytest.approx([0.0, 0.3, 3.0])
    assert modelo["deflexoes_envoltorias"]["3"]["2"] == pytest.approx([0.0, 0.4, 4.5])
    assert rdl.familias_de_servico(modelo) == {"3": "ELU", "6": "ELS"}
    limite = ca.LimiteDeDeslocamento("Teste", 350, base="L")
    (viga,) = rdl.flechas(modelo, "6", limite, ["2"])
    assert viga.deslocamento_mm == pytest.approx((0.3**2 + 3.0**2) ** 0.5)
    assert viga.combinacao == "ELS± (envoltória do Robot)"
    assert viga.limite_mm == pytest.approx(4000 / 350)
