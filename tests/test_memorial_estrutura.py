"""Memorial do modelo do Robot: cargas e apoios da remessa, figuras, capítulos do modelo, um cálculo
de cada assunto e a paginação das tabelas (largura inteira, sem linha sozinha)."""

from __future__ import annotations

import math
from io import BytesIO

import pytest
from docx import Document
from docx.oxml.ns import qn

from core import figuras_do_modelo as fm
from core import memorial_anglo as ma
from core import memorial_anglo_render as mar
from core import memorial_estrutura as me
from core import robot
from core import robot_cargas as rc
from tests.test_robot_automaticas import _esforcos, _projeto_com_modelo, _selecoes

CARGAS = """#;Caso;Tipo de carga;Lista;Valores da carga
1;1;peso próprio;1para3;PZ Negativo Fator=1,10
2;2;carga uniforme;2;PZ=-0,36(kN/m)
3;2;carga uniforme;1 3;PY=0,50(kN/m) PZ=-0,10(kN/m) local
4;2;(EF) uniforme;9;PZ=-5,00(kN/m2)
"""
APOIOS = """;Nome do apoio;Lista de nós;Lista de arestas;Lista de objetos;Condições de apoio
;Engastado;1 4;;;UX UY UZ RX RY RZ
"""


def _com_cargas(modelo):
    linhas = [l.split(";") for l in CARGAS.strip().splitlines()]
    cab = linhas[0]
    modelo = dict(modelo)
    modelo["cargas"] = rc.ler_cargas([dict(zip(cab, l, strict=True)) for l in linhas[1:]])
    modelo["apoios_robot"] = {
        "nos": {"1": "Engastado", "4": "Engastado"},
        "condicoes": {"Engastado": "UX UY UZ RX RY RZ"},
    }
    return modelo


def test_valores_da_carga_unidades_e_vinculo():
    comp, unidade, local = rc.ler_valores("PY=-0,08(kN/m) PZ=0,06(kN/m) local")
    assert comp == {"PY": pytest.approx(-0.08), "PZ": pytest.approx(0.06)}
    assert unidade == "kN/m" and local
    comp, unidade, local = rc.ler_valores("PZ=-1,00(tf/m)")
    assert comp["PZ"] == pytest.approx(-9.80665) and unidade == "kN/m" and not local
    assert rc.ler_valores("PZ=-5,00(kN/m2)")[1] == "kN/m²"
    assert rc.vinculo("UX UY UZ RZ") == "rotulado"
    assert rc.vinculo("UX UY UZ RX RY RZ") == "engastado"
    assert rc.vinculo("UX UY UZ RY") == "com UX, UY, UZ, RY impedidos"


def test_carga_nos_eixos_locais_vai_para_os_eixos_globais():
    # Barra horizontal ao longo de X: y local = Y global, z local = Z global.
    viga = {"componentes": {"PY": 1.0, "PZ": 2.0}, "local": True}
    assert rc.vetor_global(viga, (0, 0, 3), (4, 0, 3)) == pytest.approx((0.0, 1.0, 2.0))
    # Barra vertical: y local = Y global e z local = x × y = −X global (convenção do Robot,
    # conferida na remessa real: o vento X+ simulado nos eixos locais soma +X nos globais).
    pilar = {"componentes": {"PZ": 1.0}, "local": True}
    assert rc.vetor_global(pilar, (0, 0, 0), (0, 0, 3)) == pytest.approx((-1.0, 0.0, 0.0))
    # Carga global passa direto.
    assert rc.vetor_global({"componentes": {"PX": 3.0}}, (0, 0, 0), (0, 0, 3)) == (3.0, 0.0, 0.0)
    # O gama gira y e z em torno do eixo da barra.
    _, y, z = rc.eixos_locais((0, 0, 3), (4, 0, 3), 90.0)
    assert y == pytest.approx((0.0, 0.0, 1.0)) and z == pytest.approx((0.0, -1.0, 0.0))


def test_importacao_le_cargas_e_apoios_sem_mudar_a_assinatura():
    selecoes = _selecoes(_esforcos())
    base = robot.importar(selecoes, robot.Unidades(), "Pórtico", "A")
    for tipo, texto in (("Cargas", CARGAS), ("Apoios", APOIOS)):
        (tabela,) = robot.ler_tabelas(f"{tipo}.txt", texto.encode("utf-8"))
        cabecalho = 1
        selecoes[tipo] = robot.Selecao(
            tabela, cabecalho, robot.colunas_sugeridas(tipo, tabela.linhas[0])
        )
    novo = robot.importar(selecoes, robot.Unidades(), "Pórtico", "A")
    assert novo["assinatura"] == base["assinatura"]  # os cálculos registrados não desatualizam
    assert len(novo["cargas"]) == 4 and novo["cargas"][1]["elementos"] == ["2"]
    assert novo["apoios_robot"]["condicoes"] == {"Engastado": "UX UY UZ RX RY RZ"}
    # Enviar de novo a mesma remessa, agora com as cargas, traz as cargas para o modelo gravado.
    de_novo = robot.importar(selecoes, robot.Unidades(), "Pórtico", "A", anterior=base)
    assert de_novo["cargas"] == novo["cargas"]


def test_figuras_do_modelo_saem_em_png():
    _, modelo = _projeto_com_modelo()
    modelo = _com_cargas(modelo)
    est = fm.da_estrutura_do_robot(modelo)
    assert est is not None and [b.numero for b in est.barras] == ["1", "2", "3"]
    assert {v for _, _, v in est.apoios} == {"engastado"}
    assert fm.planos_de_elevacao(est, 1) == [0.0]  # o pórtico está no plano Y = 0
    for png in (
        fm.modelo_3d(est),
        fm.secoes(est),
        fm.elevacao(est, 1, 0.0),
        fm.grupo(est, ["2"]),
        fm.cargas_do_caso(est, rc.cargas_nas_barras(modelo, "2"), vento="X+"),
    ):
        assert png and png[:4] == b"\x89PNG"
    # A carga local dos pilares vira global antes do desenho.
    cargas = dict(rc.cargas_nas_barras(modelo, "2"))
    assert cargas["2"] == pytest.approx((0.0, 0.0, -0.36))
    assert math.hypot(*cargas["1"]) == pytest.approx(math.hypot(0.5, 0.1))
    assert fm.cargas_do_caso(est, []) is None


def _registro(rid, modulo, titulo, criado, entradas=None):
    return {
        "id": rid,
        "modulo_id": modulo,
        "titulo": titulo,
        "criado_em": criado,
        "entradas": entradas or {},
        "resultados": {},
    }


def test_um_calculo_de_cada_assunto_e_so_do_modelo_ativo():
    projeto, _ = _projeto_com_modelo()
    do_robot = {"modelo_robot": "Pórtico", "barra_robot": "1", "no_robot": 1}
    projeto["registros_tecnicos"] = [
        _registro("b1", "esforcos_modelo", "Verificação das barras do modelo — 52 barras", "1"),
        _registro(
            "b2",
            "esforcos_modelo",
            "Verificação das barras do modelo — 3 barras",
            "2",
            {"modelo_robot": "Pórtico"},
        ),
        _registro("p1", "placa_de_base", "Placa de base", "3", do_robot),
        _registro("p2", "placa_de_base", "Placa de base", "4", {**do_robot, "t_mm": 25}),
        _registro("s1", "sensores_do_modelo", "Sensores do modelo — Ver_est", "5"),
        _registro("e1", "emenda_pilar", "Emendas", "6", {"origem_solidworks": "Modelo"}),
        _registro("l1", "ligacoes_estruturais", "Ligação L-01", "7"),
    ]
    fora = ma.fora_do_memorial(projeto, [r["id"] for r in projeto["registros_tecnicos"]])
    assert set(fora) == {"b1", "p1", "s1", "e1"}
    assert "mais novo" in fora["b1"] and "mesmo elemento" in fora["p1"]
    assert "SolidWorks" in fora["s1"] and "SolidWorks" in fora["e1"]
    modelo = ma.montar_modelo_anglo(projeto)
    assert {t for t, _ in modelo["fora_do_memorial_anglo"]} >= {"Sensores do modelo — Ver_est"}
    # Sem o Robot ativo, o cálculo do SolidWorks volta a valer.
    projeto[robot.CAMPO_ORIGEM] = robot.SOLIDWORKS
    assert "s1" not in ma.fora_do_memorial(projeto, ["s1", "l1"])


def _tabela_do_word(linhas: int, *, fonte: float = 7.5, larguras=None):
    doc = Document(str(ma.MODELO_EMISSAO))
    fim = doc.element.body.sectPr
    bloco = {
        "legenda": "Teste.",
        "cabecalhos": ["Barra", "Perfil", "Cálculo e referência"],
        "linhas": [[str(i), "W 200 x 22,5", ""] for i in range(linhas)],
        "fonte": fonte,
    }
    if larguras:
        bloco["larguras"] = larguras
    mar.inserir_tabela(doc, fim, bloco, mar.Numeracao())
    return doc, doc.tables[-1]


def _mantem(linha) -> bool:
    return all(p.paragraph_format.keep_with_next for c in linha.cells for p in c.paragraphs)


def test_tabela_ocupa_a_largura_toda_sem_linha_partida_e_sem_a_preencher():
    doc, tabela = _tabela_do_word(5)
    util = mar.largura_util_dxa(doc)
    tbl_pr = tabela._tbl.tblPr
    assert tbl_pr.find(qn("w:tblW")).get(qn("w:w")) == str(util)
    assert tbl_pr.find(qn("w:tblLayout")).get(qn("w:type")) == "fixed"
    larguras = [int(c.get(qn("w:w"))) for c in tabela._tbl.tblGrid.findall(qn("w:gridCol"))]
    assert sum(larguras) == util
    assert all(l._tr.trPr.find(qn("w:cantSplit")) is not None for l in tabela.rows)
    assert tabela.rows[0]._tr.trPr.find(qn("w:tblHeader")) is not None
    texto = "\n".join(c.text for l in tabela.rows for c in l.cells)
    assert "[a preencher]" not in texto
    # Curta: vai inteira (todas as linhas menos a última presas à seguinte).
    assert all(_mantem(l) for l in tabela.rows[:-1]) and not _mantem(tabela.rows[-1])
    legenda = [p for p in doc.paragraphs if p.text.startswith("Tabela 1 – Teste")]
    assert legenda and legenda[0].paragraph_format.keep_with_next


def test_tabela_longa_nao_deixa_linha_sozinha_numa_pagina():
    _, tabela = _tabela_do_word(120, fonte=8.0)
    linhas = tabela.rows
    assert all(_mantem(l) for l in linhas[:5])  # o cabeçalho segue com 4 linhas
    assert all(_mantem(l) for l in linhas[-4:-1]) and not _mantem(linhas[-1])
    assert not _mantem(linhas[40])  # no meio, a tabela pode passar de página


def test_colunas_pela_quantidade_de_texto():
    pesos = mar.larguras_pelo_conteudo(
        ["Barra", "Cálculo e referência"], [["1", "x" * 200], ["2", "y" * 180]]
    )
    larguras = mar._distribuir(pesos, 10000)
    assert sum(larguras) == 10000 and larguras[1] > 5 * larguras[0]


def test_lista_longa_na_celula_vira_contagem():
    valor = ", ".join(str(i) for i in range(1, 135))
    assert mar.resumir_lista(valor).startswith("134 itens: 1, 2, 3, 4, 5, 6 … 133, 134")
    assert mar.resumir_lista("PP, PE, SC") == "PP, PE, SC"


def test_premissas_com_o_que_o_modelo_diz():
    projeto, modelo = _projeto_com_modelo()
    projeto[robot.CAMPO] = _com_cargas(modelo)
    info = me.premissas_do_modelo(projeto)
    assert info["programa"] == "Autodesk Robot Structural Analysis"
    assert info["bases"] == "engastadas"
    assert info["modelo"] == "pórtico plano"
    textos = ma._preencher_premissas(
        [
            "a)\tPrograma: análise e verificação em [programa], versão [versão/ano], modelo de "
            "[pórtico espacial/plano] com análise [elástica de 1ª/2ª ordem].",
            "e)\tVínculos: bases [rotuladas/engastadas]; ligações viga-pilar [flexíveis/rígidas].",
            "h)\tTemperatura: ±10 °C — [considerada / não aplicável].",
        ],
        info,
    )
    assert "Autodesk Robot" in textos[0] and "[versão/ano]" in textos[0]  # o que não sabe fica
    assert "pórtico plano" in textos[0]
    assert "bases engastadas" in textos[1] and "[flexíveis/rígidas]" in textos[1]
    assert textos[2].endswith("não aplicável.")


def test_memorial_anglo_com_o_modelo_traz_os_capitulos_e_as_figuras():
    projeto, modelo = _projeto_com_modelo()
    projeto[robot.CAMPO] = _com_cargas(modelo)
    montado = ma.montar_modelo_anglo(projeto)
    assert montado["com_modelo_anglo"]
    word = Document(BytesIO(ma.gerar_word_anglo(montado)))
    titulos = [p.text for p in word.paragraphs if p.style.name == "Heading 1"]
    assert titulos == list(montado["capitulos_anglo"].values())
    for capitulo in (
        "MATERIAIS UTILIZADOS",
        "GEOMETRIA DA ESTRUTURA",
        "CARREGAMENTOS",
        "COMBINAÇÕES DE CARGAS",
    ):
        assert capitulo in titulos
    assert titulos.index("GEOMETRIA DA ESTRUTURA") < titulos.index("CARREGAMENTOS")
    assert "DADOS DE ENTRADA E ESFORÇOS SOLICITANTES DE CÁLCULO" not in titulos
    subtitulos = [p.text for p in word.paragraphs if p.style.name == "Heading 2"]
    assert {"Lista de membros", "Propriedades das seções", "Seção das barras"} <= set(subtitulos)
    assert len(word.inline_shapes) >= 4
    texto = "\n".join(n.text or "" for n in word.element.xpath(".//w:t"))
    assert "Figura 1 – Modelo de cálculo." in texto
    assert "Combinações e coeficientes de cada caso" in texto
    assert "Autodesk Robot Structural Analysis" in texto
    # Sem o modelo, o memorial continua com os quadros de dados de entrada do modelo Anglo.
    sem = ma.montar_modelo_anglo({"id": "x", "nome": "Plataforma"})
    assert not sem["com_modelo_anglo"]
    assert "entradas" in sem["capitulos_anglo"] and "materiais" not in sem["capitulos_anglo"]
