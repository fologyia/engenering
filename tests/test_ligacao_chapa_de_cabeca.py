"""Ligação flexível por chapa de cabeça (viga W ou U), NBR 8800 — contas à mão, alertas de
geometria, desenho no registro e a página."""

from __future__ import annotations

import math
from dataclasses import replace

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
    # chapa mais alta que o vão entre as mesas: só encosta nelas (inútil, mas não é problema)
    alta_e = lcc.EntradaChapaDeCabeca(n_por_linha=4)  # 280 mm > d − 2 t_f
    alta = _por_nome(alta_e)
    assert "Chapa entre as mesas da viga" not in alta
    perfil = sc.obter_perfil("W 250 x 17,9")
    assert lcc.topo_da_chapa(alta_e) == pytest.approx((perfil.altura_mm - 280) / 2)
    curta = _por_nome(lcc.EntradaChapaDeCabeca(n_por_linha=1))  # 70 mm < metade da alma
    assert curta["Altura da chapa ≥ metade da alma"].status == "ALERTA"
    # g = 40: do furo ao filete da alma 20 − t_w/2 − 5 mm, menos que o raio da porca 3/4"
    apertada = _por_nome(lcc.EntradaChapaDeCabeca(gabarito_mm=40.0))
    porca = apertada["Parafusos entre as mesas: a porca cabe"]
    assert porca.status == "NÃO OK"
    assert porca.resistente == pytest.approx(20 - perfil.espessura_alma_mm / 2 - 5)
    assert porca.solicitante == pytest.approx((1.5 * 19.05 + 3.175) / math.sqrt(3), abs=0.05)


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
    assert any("lexão no plano" in n for n in nomes)
    assert "Parafuso dentro do U: a porca cabe" in nomes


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
    assert v["Parafusos entre as mesas: a porca cabe"].status == "OK"
    assert v["Rotação: chapa soldada também nas mesas"].status == "ALERTA"
    assert "Chapa entre as mesas da viga" not in v
    # a chapa nunca fica mais estreita que as mesas: cresce até b_f
    estreita = lcc.EntradaChapaDeCabeca(
        cobertura=lcc.COBRE_SECAO, borda_vertical_mm=55, borda_horizontal_mm=10, gabarito_mm=60
    )
    assert estreita.largura_mm == pytest.approx(perfil.largura_mm)
    u = lcc.EntradaChapaDeCabeca(
        perfil='U 8" x 17,10', cobertura=lcc.COBRE_SECAO, n_por_linha=2, borda_vertical_mm=65,
        borda_horizontal_mm=25, distancia_alma_mm=25,
    )  # fmt: skip
    pu = sc.obter_perfil('U 8" x 17,10')
    g = lcc.geometria(u)
    # No U a chapa vai da linha de fora até a ponta das mesas (cobertas por construção).
    assert g.x_dir == pytest.approx(pu.largura_mm - pu.espessura_alma_mm / 2)
    assert lg.calcular(u).status == "ALERTA"  # a rotação com as mesas soldadas
    with pytest.raises(lcc.LigacaoInvalida, match="não cabem"):
        lcc.calcular(lcc.EntradaChapaDeCabeca(cobertura=lcc.COBRE_SECAO, n_por_linha=5))
    textos = " ".join(i.texto for i in lcc.desenho(u).itens if isinstance(i, c3.Etiqueta2D))
    assert "alma e mesas" in textos and "nas mesas" in textos


def test_pagina_mostra_a_sobra_e_a_solda_das_mesas(banco_isolado):
    t = abrir(lg.CHAPA_DE_CABECA)
    assert not [n for n in t.number_input if n.label == "Sobra acima e abaixo das mesas (mm)"]
    t.session_state["lig_cc_cobertura"] = lcc.COBRE_SECAO
    t.session_state["lig_cc_bv"] = 55.0
    t.run()
    assert not t.exception, [str(e.value) for e in t.exception]
    rotulos = {n.label for n in t.number_input}
    assert {"Sobra acima e abaixo das mesas (mm)", "Perna do filete nas mesas (mm)"} <= rotulos


def test_so_a_alma_nao_solda_as_mesas():
    alma = lcc.soldas(lcc.EntradaChapaDeCabeca())
    assert alma.filetes_alma == 2 and not alma.mesas_dentro and not alma.todo_contorno
    assert lcc.faces_das_mesas(lcc.EntradaChapaDeCabeca()) == ()
    rente = lcc.EntradaChapaDeCabeca(cobertura=lcc.COBRE_SECAO, borda_vertical_mm=55)
    assert len(lcc.faces_das_mesas(rente)) == 2  # chapa rente às mesas: só os filetes de dentro
    sobra = lcc.EntradaChapaDeCabeca(
        cobertura=lcc.COBRE_SECAO, borda_vertical_mm=55, extensao_mm=15
    )
    assert len(lcc.faces_das_mesas(sobra)) == 4

    def textos(e):
        return " ".join(i.texto for i in lcc.desenho(e).itens if isinstance(i, c3.Etiqueta2D))

    # a chapa do largo das mesas (os furos não pedem mais): as pontas ficam sem filete
    rente_dos_lados = replace(sobra, gabarito_mm=60, borda_horizontal_mm=10)
    assert "todo o contorno" not in textos(rente_dos_lados)
    tudo = replace(rente_dos_lados, sobra_lateral_mm=10)
    assert lcc.soldas(tudo).todo_contorno and "todo o contorno" in textos(tudo)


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
    # a porca do lado da viga: do furo ao filete da alma 30 − 5 mm, dentro e fora do U
    assert v["Parafuso dentro do U: a porca cabe"].resistente == pytest.approx(30 - 5)
    assert v["Parafuso por fora do U: a porca cabe"].resistente == pytest.approx(30 - 5)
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


def test_u_parafuso_alem_da_ponta_das_mesas_nao_e_problema():
    # o lado aberto do U não prende a porca: o que conta é a alma, as mesas e os filetes
    e = lcc.EntradaChapaDeCabeca(perfil=U8, n_por_linha=2, distancia_alma_mm=50)
    assert _por_nome(e)["Parafuso dentro do U: a porca cabe"].status == "OK"
    junto = lcc.EntradaChapaDeCabeca(perfil=U8, n_por_linha=2, distancia_alma_mm=15)
    assert _por_nome(junto)["Parafuso dentro do U: a porca cabe"].status == "NÃO OK"


def test_porca_entre_as_mesas_conta_a_mesa_e_o_filete_dela():
    # U 6": chapa em todo o contorno, furo a 25 mm da mesa de dentro: sobra 25 − 5 = 20 mm
    pu = sc.obter_perfil('U 6" x 12,20')
    e = lcc.EntradaChapaDeCabeca(
        perfil='U 6" x 12,20', n_por_linha=2, arranjo_u=lcc.U_INTERNO, cobertura=lcc.COBRE_SECAO,
        borda_vertical_mm=pu.espessura_mesa_mm + 25, passo_mm=70, distancia_alma_mm=40,
        sobra_lateral_mm=10,
    )  # fmt: skip
    assert _por_nome(e)["Parafuso dentro do U: a porca cabe"].resistente == pytest.approx(20)


def test_u_chapa_do_tamanho_do_perfil():
    pu = sc.obter_perfil(U8)
    tw, bf = pu.espessura_alma_mm, pu.largura_mm
    e = lcc.EntradaChapaDeCabeca(
        perfil=U8, n_por_linha=2, arranjo_u=lcc.U_INTERNO, cobertura=lcc.COBRE_SECAO,
        tamanho=lcc.TAMANHO_PERFIL, extensao_mm=30, sobra_lateral_mm=30, borda_vertical_mm=50,
        passo_mm=100, distancia_alma_mm=25,
    )  # fmt: skip
    g = lcc.geometria(e)
    # a chapa tem o contorno do perfil: as sobras não valem
    assert (g.x_esq, g.x_dir) == pytest.approx((-tw / 2, bf - tw / 2))
    assert e.altura_mm == pytest.approx(pu.altura_mm)
    assert g.bordas == pytest.approx((bf - tw / 2 - (tw / 2 + 25),))
    s = lcc.soldas(e)
    assert s.filetes_alma == 1 and not s.costas and not s.mesas_fora and not s.pontas
    v = _por_nome(e)
    lw = pu.altura_mm - 2 * pu.espessura_mesa_mm - 2 * 5
    m = 60 * (tw / 2 + 25)
    # um filete só (por dentro do U): f = √((V/ℓ)² + (6M/ℓ²)²)
    assert v["Solda da alma na chapa (um filete, por dentro do U)"].solicitante == pytest.approx(
        math.hypot(60 / lw, 6 * m / lw**2) * 10
    )
    textos = " ".join(i.texto for i in lcc.desenho(e).itens if isinstance(i, c3.Etiqueta2D))
    assert "do tamanho do perfil" in textos and "bordas rentes sem filete" in textos
    with pytest.raises(lcc.LigacaoInvalida, match="atrás da alma"):
        lcc.calcular(replace(e, arranjo_u=lcc.U_DOIS_LADOS))


def test_w_chapa_do_tamanho_do_perfil_e_maior():
    perfil = sc.obter_perfil("W 250 x 17,9")
    justa = lcc.EntradaChapaDeCabeca(cobertura=lcc.COBRE_SECAO, tamanho=lcc.TAMANHO_PERFIL,
                                     borda_vertical_mm=55, gabarito_mm=60)  # fmt: skip
    assert justa.largura_mm == pytest.approx(perfil.largura_mm)
    assert lcc.geometria(justa).bordas == pytest.approx((perfil.largura_mm / 2 - 30,) * 2)
    with pytest.raises(lcc.LigacaoInvalida, match="fora da chapa"):
        lcc.calcular(replace(justa, gabarito_mm=120))
    maior = replace(justa, tamanho=lcc.TAMANHO_MAIOR, extensao_mm=15, sobra_lateral_mm=10,
                    borda_horizontal_mm=10)  # fmt: skip
    assert maior.largura_mm == pytest.approx(perfil.largura_mm + 20)
    assert maior.altura_mm == pytest.approx(perfil.altura_mm + 30)
    assert lcc.soldas(maior).todo_contorno
    assert lg.calcular(maior).status == "ALERTA"  # só a rotação com as mesas soldadas


def test_pagina_mostra_o_tamanho_da_chapa(banco_isolado):
    t = abrir(lg.CHAPA_DE_CABECA)
    t.session_state["lig_cc_cobertura"] = lcc.COBRE_SECAO
    t.session_state["lig_cc_bv"] = 55.0
    t.session_state["lig_cc_tamanho"] = lcc.TAMANHO_PERFIL
    t.run()
    assert not t.exception, [str(e.value) for e in t.exception]
    rotulos = {n.label for n in t.number_input}
    assert "Sobra dos lados (mm)" not in rotulos
    t.session_state["lig_cc_tamanho"] = lcc.TAMANHO_MAIOR
    t.run()
    assert not t.exception, [str(e.value) for e in t.exception]
    rotulos = {n.label for n in t.number_input}
    assert {"Sobra acima e abaixo das mesas (mm)", "Sobra dos lados (mm)"} <= rotulos
