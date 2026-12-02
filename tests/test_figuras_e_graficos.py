"""Gráficos e desenhos do memorial que saem da mesma fonte da página: gráficos das verificações,
desenhos das contas, figuras gravadas pelas páginas, ligação de contraventamento, fadiga, incêndio e
os resultados do modelo do Robot (aproveitamento, esforços da barra, deformada e bases)."""

from __future__ import annotations

from core import cena_3d as c3
from core import contraventamento_ligacao as lig
from core import contraventamento_registro as reg
from core import desenho_ligacao_contraventamento as dlc
from core import fadiga_estrutural as fe
from core import figuras_do_modelo as fm
from core import incendio as inc
from core import memorial_estrutura as me
from core import memorial_verificacoes as mv
from core import robot
from core import verificacao_modulo as vm
from core.graficos_memorial import grafico_de_colunas
from core.record_charts import CHAVES_DE_FIGURA, imagens_do_registro
from tests.test_contraventamento_ligacao import exemplo_5_1
from tests.test_robot_automaticas import _projeto_com_modelo


def _imagens(blocos):
    return [b for b in blocos if b.get("tipo") == "imagem" and b.get("png")]


def test_capitulo_de_verificacoes_traz_o_grafico_do_aproveitamento():
    registro = {
        "titulo": "Peça",
        "resultados": {
            "verificações": [
                {"verificação": "Tração", "solicitante": 10.0, "resistente": 50.0,
                 "aproveitamento_pct": 20.0, "status": "OK"},
                {"verificação": "Esbeltez", "solicitante": 234.0, "resistente": 200.0,
                 "aproveitamento_pct": 117.0, "status": "NÃO OK"},
            ],
            "combinacoes": [
                {"Combinação": "C1", "Aproveitamento": 0.4, "Governa": "Tração", "Status": "OK"},
                {"Combinação": "C2", "Aproveitamento": 1.17, "Governa": "Esbeltez",
                 "Status": "NÃO OK"},
            ],
        },
    }  # fmt: skip
    linhas = mv.extrair_linhas(registro)
    blocos = mv.blocos_dos_graficos(registro, linhas)
    assert len(_imagens(blocos)) == 2  # o das verificações e o das combinações
    capitulo = mv.capitulo_de_verificacoes(
        registro, linhas, titulo="Peça", nivel=2, peca="-", formatar=str, rotular=str
    )
    titulos = [b.get("titulo") for b in _imagens(capitulo["blocos"])]
    assert "Aproveitamento das verificações" in titulos


def test_pagina_grava_o_desenho_que_mostra():
    desenho = c3.Desenho2D(
        200.0, 100.0, (c3.Linha2D((0.0, 0.0), (100.0, 50.0), "#000000"),), titulo="Detalhe"
    )
    vazio = c3.Desenho2D(200.0, 100.0, (), vazio=True)
    registro = vm.com_desenhos({"resultados": {"figuras_2d": [{"x": 1}]}}, [desenho, vazio])
    assert len(registro["resultados"]["figuras_2d"]) == 2  # o que havia + o desenho da página
    assert vm.com_desenhos({"resultados": {}}, [vazio]) == {"resultados": {}}
    imagens, aviso = imagens_do_registro(vm.com_desenhos({"resultados": {}}, [desenho]), {})
    assert not aviso and len(imagens) == 1 and imagens[0]["png"][:4] == b"\x89PNG"


def test_ligacao_de_contraventamento_tem_o_desenho_da_pagina_no_memorial():
    r = lig.calcular_ligacao(exemplo_5_1())
    desenho = dlc.desenho(r)
    textos = " ".join(i.texto for i in desenho.itens if isinstance(i, c3.Etiqueta2D))
    assert "seção de Whitmore" in textos and "H_b" in textos and "ponto de trabalho" in textos
    registro = reg.registro_ligacao(r)
    imagens, _ = imagens_do_registro(registro, {})
    assert len(imagens) == 1 and "Whitmore" in imagens[0]["legenda"]
    # A página mostra o mesmo desenho (em SVG).
    from components.figuras_estrutura import svg_ligacao

    assert "seção de Whitmore" in svg_ligacao(r)


def test_fadiga_e_incendio_tem_os_graficos_no_memorial():
    assert {"grafico_fadiga", "grafico_incendio"} <= CHAVES_DE_FIGURA
    fadiga = fe.registro(fe.calcular(fe.EntradaFadiga()))
    dados = fadiga["resultados"]["grafico_fadiga"]
    assert dados["N"] == fe.EntradaFadiga().N and len(dados["detalhes"]) == 3
    imagens, aviso = imagens_do_registro(fadiga, {})
    assert not aviso and [i["titulo"] for i in imagens] == [
        "Curvas S-N das categorias dos detalhes"
    ]
    incendio = inc.registro(inc.calcular(inc.EntradaIncendio()))
    imagens, aviso = imagens_do_registro(incendio, {})
    assert not aviso and len(imagens) == 2
    assert incendio["resultados"]["grafico_incendio"]["curva"][0] == [0.0, 20.0, 20.0]


def test_grafico_de_colunas_com_positivos_e_negativos():
    grafico = grafico_de_colunas(
        [("Nó 1", [("PP", 4.5), ("W0", -5.4)]), ("Nó 6", [("PP", 4.7), ("W0", 5.1)])],
        titulo="Força vertical",
        legenda="Teste.",
        unidade="N (kN)",
    )
    assert grafico is not None and grafico.png[:4] == b"\x89PNG"
    assert grafico_de_colunas([], titulo="", legenda="", unidade="") is None


def _verificacao_das_barras(projeto):
    return {
        "id": "vb",
        "modulo_id": "esforcos_modelo",
        "titulo": "Verificação das barras do modelo — 3 barras",
        "resultados": {
            "tabelas_memorial": [
                {
                    "cabecalhos": ["Barra", "Perfil", "Tipo", "Combinação", "Posição", "N (kN)",
                                   "M forte", "Aprov.", "Situação"],
                    "linhas": [
                        ["1", "IPE 200", "Pilar", "Robot 3/1 · ELU/1", "x/L = 0", "-10", "1",
                         "35,0 %", "OK"],
                        ["2", "IPE 200", "Viga", "Robot 3/1 · ELU/1", "x/L = 0,5", "0", "5",
                         "120,0 %", "NÃO OK"],
                    ],
                }
            ]
        },
    }  # fmt: skip


def test_resultados_do_modelo_aproveitamento_esforcos_deformada_e_bases():
    projeto, modelo = _projeto_com_modelo()
    projeto["registros_tecnicos"] = [_verificacao_das_barras(projeto)]
    verificadas = me.barras_verificadas(projeto)
    assert verificadas["2"]["aproveitamento"] == 1.2 and verificadas["2"]["codigo"] == "3/1"
    est = fm.da_estrutura_do_robot(modelo)
    assert fm.aproveitamento_3d(est, {"1": 0.35, "2": 1.2})[:4] == b"\x89PNG"
    fonte = me.fonte_do_robot(modelo)
    secoes = me.aproveitamento_das_barras(fonte, verificadas)
    assert [s["titulo"] for s in secoes][0] == "Aproveitamento das barras"
    dados = robot.dados_do_modelo(modelo)
    if "3/1" in dados.casos:
        imagem = fm.diagramas_da_barra(est.barras[1], dados.casos["3/1"].membros["2"], "ELU/1")
        assert imagem is not None and "N, V e M" in imagem.legenda
    deslocados = {"2": (5.0, 0.0, 0.0), "3": (5.0, 0.0, -1.0)}
    assert fm.deformada(est, deslocados, modelo["nos"])[:4] == b"\x89PNG"
    assert fm.deformada(est, {}, modelo["nos"]) is None
    bases = me.fundacoes(fonte)
    assert bases and len(_imagens(bases[0]["blocos"])) == 2  # plano de bases + gráfico
    capitulos = me.capitulos(projeto)
    assert capitulos["fundacoes"] and any(
        s["titulo"] == "Aproveitamento das barras" for s in capitulos["grupos"]
    )
