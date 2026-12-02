"""Memorial com o modelo do SolidWorks: os mesmos capítulos e figuras do memorial com o Robot
(materiais, geometria, cargas de cada caso, combinações, grupos, esforços da barra que governa e o
plano de bases), tirados do esqueleto da macro, dos estudos do Simulation e do plano de cargas."""

from __future__ import annotations

import json
from io import BytesIO

from docx import Document

from core import apoios_do_modelo as am
from core import esforcos_modelo as em
from core import graficos_memorial as gm
from core import leitura_do_modelo as ld
from core import load_combinations as comb
from core import memorial_anglo as ma
from core import memorial_estrutura as me
from core import memorial_modelo as mmod
from core import plano_de_cargas as pc
from core import verificacao_barras as vb
from tests import portico_3d_teste01 as t
from tests.test_nucleo_esforcos_ponta_a_ponta import montar


def _projeto_solidworks() -> dict:
    """O teste01 como fica gravado depois de enviar os arquivos, verificar e registrar as barras;
    as cargas da sobrecarga e de um vento lançadas por corpo, como a página Cargas do esqueleto."""
    dados, apoios, geometria = montar()
    dados = em.com_parametros(
        dados,
        {
            "Pilar": em.ParametrosDoTipo(b2=1.10, lx_m=2.0, ly_m=2.0),
            "Viga": em.ParametrosDoTipo(lx_m=1.5, ly_m=1.5),
        },
    )
    plano = t.plano()
    plano = pc.com_acao(
        plano,
        pc.nova_acao(
            "SC",
            cargas=[
                pc.CargaDoModelo(f"Contorno[{i}]", 1.5, "kN/m", "Z (vertical)")
                for i in (1, 2, 3, 4)
            ],
        ),
    )
    plano = pc.com_acao(
        plano,
        pc.nova_acao(
            "W180",
            cargas=[pc.CargaDoModelo(f"Pilar[{i}]", -0.45, "kN/m", "−X") for i in (1, 2, 3, 4)]
            + [pc.CargaDoModelo("Contorno[1]", -0.6, "kN", "−X")],
        ),
    )
    projeto = {
        "id": "sw",
        "codigo": "SW-1",
        "nome": "Plataforma",
        "descricao": "Plataforma de manutenção apoiada em quatro pilares.",
        "esforcos_do_modelo": em.para_dicionario(dados),
        "apoios_do_modelo": am.para_dicionario(apoios),
        "geometria_do_modelo": ld.para_dicionario(geometria),
        "plano_de_cargas": pc.para_dicionario(plano),
        "registros_tecnicos": [],
    }
    resultados, _ = vb.verificar_barras(dados, plano, [comb.ELU_NORMAL])
    projeto["registros_tecnicos"].append(
        mmod.com_origem_solidworks(
            vb.registro_das_barras(resultados, dados, [comb.ELU_NORMAL]),
            projeto,
            elemento="Modelo inteiro",
        )
    )
    return json.loads(json.dumps(projeto, default=str))


def _blocos(secoes, tipo):
    return [b for s in secoes for b in s["blocos"] if b["tipo"] == tipo]


def test_a_estrutura_do_solidworks_tem_o_numero_da_viga_e_a_planta_com_z_para_cima():
    projeto = _projeto_solidworks()
    assert me.tem_modelo(projeto)
    fonte = me.fonte_do_projeto(projeto)
    assert fonte is not None and fonte.programa == me.SOLIDWORKS
    barras = {b.numero: b for b in fonte.est.barras}
    assert sorted(barras, key=int) == [str(i) for i in range(1, 9)]
    assert barras["1"].nome == "Viga-1(Pilar[1])" and barras["1"].corpo == "Pilar[1]"
    assert barras["1"].tipo == "Pilar" and barras["5"].tipo == "Viga"
    assert barras["1"].secao == t.PILAR and barras["1"].material == em.ACO_PADRAO
    # Y do SolidWorks para cima → Z da planta: os pilares sobem em Z, do pé (−2 m) ao topo (0).
    assert sorted((barras["1"].inicio[2], barras["1"].fim[2])) == [-2.0, 0.0]
    assert len(fonte.est.apoios) == 4 and {v for *_, v in fonte.est.apoios} == {"engastado"}
    assert fonte.numero_da_barra["Viga-5(Contorno[1])"] == "5"


def test_capitulos_do_solidworks_iguais_aos_do_robot():
    projeto = _projeto_solidworks()
    capitulos = me.capitulos(projeto)
    assert set(capitulos) == {
        "materiais",
        "estrutura",
        "cargas",
        "combinacoes",
        "grupos",
        "deslocamentos",
        "fundacoes",
    }
    titulos = [s["titulo"] for s in capitulos["estrutura"]]
    assert titulos == [
        "",
        "Seção das barras",
        "Propriedades das seções",
        "Elevações – filas e eixos",
        "Plantas por nível",
        "Lista de membros",
    ]
    lista = _blocos(capitulos["estrutura"], "tabela")[-1]
    assert lista["cabecalhos"][:3] == ["Barra", "Corpo no modelo", "Seção"]
    # As cargas de cada caso: o texto e o desenho nas barras.
    cargas = {s["titulo"]: s for s in capitulos["cargas"]}
    sc = cargas["SC – Sobrecarga de uso"]
    textos = [b["texto"] for b in sc["blocos"] if b["tipo"] == "paragrafo"]
    assert "Carga uniforme de 1,50 kN/m (vertical, para baixo) nas barras 5 a 8." in textos
    assert "Resultante das cargas do caso: Fx = 0,00 kN; Fy = 0,00 kN; Fz = -7,50 kN." in textos
    assert any(b["tipo"] == "imagem" for b in sc["blocos"])
    vento = next(s for titulo, s in cargas.items() if titulo.startswith("W180"))
    textos = [b["texto"] for b in vento["blocos"] if b["tipo"] == "paragrafo"]
    assert "Carga uniforme de 0,45 kN/m (−X) nas barras 1 a 4." in textos
    assert "Força concentrada de 0,60 kN (−X) na barra 5." in textos
    pp = next(s for titulo, s in cargas.items() if titulo.startswith("PP"))
    assert any("com fator 1,07" in b.get("texto", "") for b in pp["blocos"])
    # As combinações em matriz caso × coeficiente, com os nomes da verificação (C11-ELU).
    (matriz,) = [
        b for b in _blocos(capitulos["combinacoes"], "tabela") if "Comb." in b["cabecalhos"]
    ]
    assert matriz["cabecalhos"][:3] == ["Comb.", "Tipo", "PP"]
    nomes = [linha[0] for linha in matriz["linhas"]]
    assert "C11-ELU" in nomes and any(n.endswith("ELSR") for n in nomes)
    # Grupos, aproveitamento e o diagrama da barra que governa cada grupo.
    grupos = [s["titulo"] for s in capitulos["grupos"]]
    assert grupos == [
        "Identificação das barras por grupo",
        "Aproveitamento das barras",
        "Esforços na barra que governa cada grupo",
    ]
    diagramas = _blocos(capitulos["grupos"][2:], "imagem")
    assert len(diagramas) == 2 and "Simulation" in diagramas[0]["legenda"]
    # O plano de bases e a força vertical de cada pé, como no Robot.
    assert len(_blocos(capitulos["fundacoes"], "imagem")) == 2


def test_memorial_anglo_do_solidworks_com_os_capitulos_do_modelo():
    projeto = _projeto_solidworks()
    montado = ma.montar_modelo_anglo(projeto)
    assert montado["com_modelo_anglo"]
    for chave in ("materiais", "estrutura", "cargas", "combinacoes", "fundacoes", "els"):
        assert chave in montado["capitulos_anglo"]
    assert "entradas" not in montado["capitulos_anglo"]
    assert montado["premissas_do_modelo_anglo"]["programa"] == "SolidWorks Simulation"
    word = Document(BytesIO(ma.gerar_word_anglo(montado)))
    titulos = [p.text for p in word.paragraphs if p.style.name == "Heading 1"]
    assert titulos == list(montado["capitulos_anglo"].values())
    assert len(word.inline_shapes) >= 10
    texto = "\n".join(n.text or "" for n in word.element.xpath(".//w:t"))
    assert "Combinações e coeficientes de cada caso" in texto
    assert "Plano de bases" in texto
    # Sem deslocamentos do modelo nem verificação de serviço, o capítulo fica para preencher.
    paragrafos = [p.text for p in word.paragraphs]
    els = paragrafos.index(montado["capitulos_anglo"]["els"])
    assert paragrafos[els + 1] == me.VAZIO


def test_rotulo_do_zero_no_grafico_de_colunas():
    # A soma do passo da escala deixava o zero como "-2,77556e-16".
    imagem = gm.grafico_de_colunas(
        [("A1", [("PP", 0.5), ("W0", -0.6)]), ("A2", [("PP", 1.9), ("W0", -1.1)])],
        titulo="t",
        legenda="l",
        unidade="N (kN)",
    )
    assert imagem is not None
