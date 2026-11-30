"""Ligação flexível por chapa de cabeça (viga W ou U), NBR 8800 — contas à mão, alertas de
geometria, desenho no registro e a página."""

from __future__ import annotations

import math

import pytest

from core import bolted_connection as bc
from core import cena_3d as c3
from core import ligacao_chapa_de_cabeca as lcc
from core import ligacoes as lg
from core import section_catalog as sc
from core.record_charts import imagens_do_registro
from tests.test_ligacoes_pagina import abrir


def _por_nome(e):
    return {v.nome: v for v in lcc.calcular(e)}


def test_contas_a_mao_viga_w_2025():
    e = lcc.EntradaChapaDeCabeca()  # W 250 x 17,9; 2 × 3 parafusos 3/4" A325; chapa 8 mm A36
    v = _por_nome(e)
    ab = math.pi * 19.1**2 / 4
    assert v["Parafusos: corte"].resistente == pytest.approx(0.45 * ab * 830 / 1.35 / 1000)
    assert v["Parafusos: corte"].solicitante == pytest.approx(60 / 6)
    dh = float(bc.dados_parafuso('3/4"')["d_h"])
    topo = min(1.2 * (35 - dh / 2), 2.4 * 19.1) * 8 * 400 / 1.35 / 1000
    interno = min(1.2 * (70 - dh), 2.4 * 19.1) * 8 * 400 / 1.35 / 1000
    assert v["Contato e rasgamento na chapa"].resistente == pytest.approx(2 * (topo + 2 * interno))
    hp = 2 * 35 + 2 * 70
    assert v["Chapa: escoamento por cisalhamento"].resistente == pytest.approx(
        0.6 * 250 * 2 * hp * 8 / 1.10 / 1000
    )
    assert v["Chapa: ruptura por cisalhamento"].resistente == pytest.approx(
        0.6 * 400 * 2 * (hp - 3 * (dh + 2)) * 8 / 1.35 / 1000
    )
    perfil = sc.obter_perfil("W 250 x 17,9")
    lw = min(hp, perfil.altura_mm - 2 * perfil.espessura_mesa_mm) - 2 * 5
    assert v["Solda da alma na chapa (dois filetes)"].solicitante == pytest.approx(
        60 / (2 * lw) * 10
    )
    assert v["Alma da viga junto à solda: escoamento por cisalhamento"].resistente == pytest.approx(
        0.6 * 345 * perfil.espessura_alma_mm * lw / 1.10 / 1000
    )
    assert v["Flexibilidade: chapa fina e gabarito largo"].status == "OK"


def test_viga_u_avisa_da_torcao_e_desenha_as_mesas_de_um_lado():
    e = lcc.EntradaChapaDeCabeca(perfil='U 8" x 17,10', n_por_linha=2, gabarito_mm=90)
    r = lg.calcular(e)
    assert r.tipo == lg.CHAPA_DE_CABECA and r.status == "OK"
    assert any("centro de cisalhamento" in a for a in r.avisos)
    w = lg.calcular(lcc.EntradaChapaDeCabeca())
    assert not w.avisos


def test_alertas_de_geometria():
    grossa = _por_nome(lcc.EntradaChapaDeCabeca(t_chapa_mm=16.0, gabarito_mm=70.0))
    assert grossa["Flexibilidade: chapa fina e gabarito largo"].status == "ALERTA"
    alta = _por_nome(lcc.EntradaChapaDeCabeca(n_por_linha=4))  # 280 mm > d − 2 t_f
    assert alta["Chapa entre as mesas da viga"].status == "NÃO OK"
    curta = _por_nome(lcc.EntradaChapaDeCabeca(n_por_linha=1))  # 70 mm < metade da alma
    assert curta["Altura da chapa ≥ metade da alma"].status == "ALERTA"
    apertada = _por_nome(lcc.EntradaChapaDeCabeca(gabarito_mm=40.0))
    assert apertada["Folga para apertar os parafusos junto à alma"].status == "ALERTA"


def test_entradas_invalidas():
    with pytest.raises(lcc.LigacaoInvalida, match="W, I ou U"):
        lcc.calcular(lcc.EntradaChapaDeCabeca(perfil="HP 200 x 53,0 (H)"))
    with pytest.raises(lg.LigacaoInvalida):
        lg.calcular(lcc.EntradaChapaDeCabeca(v_sd_kN=0))


def test_desenho_no_registro_e_no_memorial():
    r = lg.calcular(lcc.EntradaChapaDeCabeca())
    desenho = lcc.desenho(r.entrada)
    textos = " ".join(i.texto for i in desenho.itens if isinstance(i, c3.Etiqueta2D))
    assert "Vista frontal (corte A-A)" in textos and "g = 100" in textos
    furos = [i for i in desenho.itens if isinstance(i, c3.Poligono2D) and len(i.pontos) == 20]
    assert len(furos) == 6
    imagens, aviso = imagens_do_registro(lg.registro_ligacao(r), {})
    assert not aviso and [i["titulo"] for i in imagens] == ["Ligação flexível por chapa de cabeça"]
    grupos = dict(lg.verificacoes_por_grupo(r))
    assert len(grupos["Parafusos e contato"]) == 3


def test_pagina_calcula_a_chapa_de_cabeca(banco_isolado):
    t = abrir(lg.CHAPA_DE_CABECA)
    assert {"1. A viga e o apoio", "2. A chapa e a solda", "3. Os parafusos"} <= {
        s.value for s in t.subheader
    }
    t.session_state["lig_cc_perfil"] = 'U 8" x 17,10'
    t.session_state["lig_cc_n"] = 2
    t.run()
    assert not t.exception, [str(e.value) for e in t.exception]
    assert any("centro de cisalhamento" in str(w.value) for w in t.warning)
    rotulos = {n.label for n in t.number_input}
    assert "Da face da alma ao furo (mm)" in rotulos and "Gabarito g (mm)" not in rotulos
    t.session_state["lig_cc_arranjo"] = lcc.U_INTERNO
    t.run()
    assert not t.exception, [str(e.value) for e in t.exception]
    nomes = {n for df in t.dataframe for n in df.value["Verificação"]}
    assert any("lexão no plano" in n for n in nomes) and "Parafuso dentro do U" in nomes


def test_chapa_na_altura_toda_cobre_alma_e_mesas_w_e_u():
    w = lcc.EntradaChapaDeCabeca(
        cobertura=lcc.COBRE_SECAO, extensao_mm=15, borda_vertical_mm=55, borda_horizontal_mm=40
    )
    perfil = sc.obter_perfil("W 250 x 17,9")
    assert w.altura_mm == pytest.approx(perfil.altura_mm + 30)
    assert lcc.topo_da_chapa(w) == -15
    v = _por_nome(w)
    # A solda da alma corre entre as mesas; a cortante não passa pelas mesas.
    lw = perfil.altura_mm - 2 * perfil.espessura_mesa_mm - 2 * 5
    assert v["Solda da alma na chapa (dois filetes)"].solicitante == pytest.approx(
        60 / (2 * lw) * 10
    )
    assert v["Solda: perna mínima (das mesas)"].status == "OK"
    assert v["Chapa cobre as mesas na largura"].status == "OK"
    assert v["Parafusos entre as mesas, com folga para a chave"].status == "OK"
    assert v["Rotação: chapa soldada também nas mesas"].status == "ALERTA"
    assert "Chapa entre as mesas da viga" not in v
    estreita = _por_nome(
        lcc.EntradaChapaDeCabeca(
            cobertura=lcc.COBRE_SECAO, borda_vertical_mm=55, borda_horizontal_mm=10, gabarito_mm=60
        )  # fmt: skip
    )
    assert estreita["Chapa cobre as mesas na largura"].status == "NÃO OK"
    u = lcc.EntradaChapaDeCabeca(
        perfil='U 8" x 17,10', cobertura=lcc.COBRE_SECAO, n_por_linha=2, borda_vertical_mm=65,
        borda_horizontal_mm=25, distancia_alma_mm=25,
    )  # fmt: skip
    pu = sc.obter_perfil('U 8" x 17,10')
    g = lcc.geometria(u)
    # No U a chapa vai da linha de fora até a ponta das mesas (cobertas por construção).
    assert g.x_dir == pytest.approx(pu.largura_mm - pu.espessura_alma_mm / 2)
    assert "Chapa cobre as mesas na largura" not in _por_nome(u)
    assert lg.calcular(u).status == "ALERTA"  # a rotação com as mesas soldadas
    with pytest.raises(lcc.LigacaoInvalida, match="não cabem"):
        lcc.calcular(lcc.EntradaChapaDeCabeca(cobertura=lcc.COBRE_SECAO, n_por_linha=5))
    textos = " ".join(i.texto for i in lcc.desenho(u).itens if isinstance(i, c3.Etiqueta2D))
    assert "alma e mesas" in textos and "nas mesas" in textos


def test_pagina_mostra_a_sobra_e_a_solda_das_mesas(banco_isolado):
    t = abrir(lg.CHAPA_DE_CABECA)
    assert not [n for n in t.number_input if n.label == "Sobra além de cada mesa (mm)"]
    t.session_state["lig_cc_cobertura"] = lcc.COBRE_SECAO
    t.session_state["lig_cc_bv"] = 55.0
    t.run()
    assert not t.exception, [str(e.value) for e in t.exception]
    rotulos = {n.label for n in t.number_input}
    assert {"Sobra além de cada mesa (mm)", "Perna do filete nas mesas (mm)"} <= rotulos


def test_so_a_alma_nao_desenha_solda_nas_mesas():
    def solda_horizontal(e):
        return [
            i
            for i in lcc.desenho(e).itens
            if isinstance(i, c3.Linha2D) and i.cor == lcc._SOLDA and abs(i.a[1] - i.b[1]) < 1e-6
        ]

    assert not solda_horizontal(lcc.EntradaChapaDeCabeca())
    rente = lcc.EntradaChapaDeCabeca(cobertura=lcc.COBRE_SECAO, borda_vertical_mm=55)
    assert len(solda_horizontal(rente)) == 2  # chapa rente às mesas: só os filetes de dentro
    sobra = lcc.EntradaChapaDeCabeca(
        cobertura=lcc.COBRE_SECAO, borda_vertical_mm=55, extensao_mm=15
    )
    assert len(solda_horizontal(sobra)) == 4


U8 = 'U 8" x 17,10'


def test_u_dois_lados_quatro_parafusos_junto_da_alma():
    e = lcc.EntradaChapaDeCabeca(perfil=U8, n_por_linha=2, distancia_alma_mm=30,
                                 borda_horizontal_mm=25)  # fmt: skip
    pu = sc.obter_perfil(U8)
    g = lcc.geometria(e)
    c = pu.espessura_alma_mm / 2 + 30
    assert g.linhas_x == pytest.approx((-c, c)) and g.excentricidade == 0
    # a chapa só tem o que os parafusos pedem: 2·(c + borda), não a largura das mesas dobrada
    assert e.largura_mm == pytest.approx(2 * (c + 25))
    v = _por_nome(e)
    assert v["Parafusos: corte"].solicitante == pytest.approx(60 / 4)
    assert v["Parafuso dentro do U"].status == "OK"
    assert v["Folga para apertar os parafusos junto à alma"].resistente == pytest.approx(30 - 5)
    assert lg.calcular(e).status == "OK"
    furos = [
        i for i in lcc.desenho(e).itens if isinstance(i, c3.Poligono2D) and len(i.pontos) == 20
    ]
    assert len(furos) == 4


def test_u_interno_dois_parafusos_com_o_momento_da_excentricidade():
    e = lcc.EntradaChapaDeCabeca(perfil=U8, n_por_linha=2, arranjo_u=lcc.U_INTERNO,
                                 distancia_alma_mm=30, borda_horizontal_mm=20)  # fmt: skip
    pu = sc.obter_perfil(U8)
    g = lcc.geometria(e)
    ex = pu.espessura_alma_mm / 2 + 30
    assert g.linhas_x == pytest.approx((ex,)) and g.excentricidade == pytest.approx(ex)
    # a chapa passa das costas da alma só o assento do filete (2 pernas) e termina na borda
    assert g.x_esq == pytest.approx(-pu.espessura_alma_mm / 2 - 2 * 5)
    assert e.largura_mm == pytest.approx(pu.espessura_alma_mm + 2 * 5 + 30 + 20)
    v = _por_nome(e)
    # dois parafusos a 70 mm: F = √((V/2)² + (M·35/J)²), J = 2·35²
    m = 60 * ex
    esperado = math.hypot(30, m * 35 / (2 * 35**2))
    assert v["Parafusos: corte"].solicitante == pytest.approx(esperado)
    assert v["Chapa: flexão no plano (M = V·e)"].solicitante == pytest.approx(m / 1000)
    hp = 2 * 35 + 70
    lw = min(hp, pu.altura_mm - 2 * pu.espessura_mesa_mm) - 2 * 5
    assert v["Solda da alma na chapa (dois filetes)"].solicitante == pytest.approx(
        math.hypot(60 / (2 * lw), 3 * m / lw**2) * 10
    )
    assert "Flexibilidade: chapa fina" in v
    textos = " ".join(i.texto for i in lcc.desenho(e).itens if isinstance(i, c3.Etiqueta2D))
    assert "dentro do U" in textos and "2 parafusos" in textos


def test_u_parafuso_fora_das_mesas_avisa():
    e = lcc.EntradaChapaDeCabeca(perfil=U8, n_por_linha=2, distancia_alma_mm=50)
    assert _por_nome(e)["Parafuso dentro do U"].status == "ALERTA"
