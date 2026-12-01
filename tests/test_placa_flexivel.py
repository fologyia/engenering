"""A placa de base flexível por elementos finitos (comparação com a placa rígida)."""

from __future__ import annotations

import io
from dataclasses import replace

import numpy as np
import pytest
from PIL import Image

from core import base_de_pilar as bp
from core import placa_flexivel as pf
from core.desenho_placa_base_contas import figura_da_placa_flexivel

BASE = replace(bp.EntradaBase(), lx_mm=600.0, ly_mm=400.0, a_mm=240.0, a2_mm=200.0)


@pytest.mark.parametrize(("a", "b"), [(20.0, 20.0), (12.5, 31.0)])
def test_elemento_reproduz_curvatura_constante(a, b):
    # o patch test do ACM: w = c1·x² + c2·y² + c3·x·y dá curvaturas constantes exatas
    c1, c2, c3 = 0.3, -0.7, 0.45
    inversa, rigidez = pf._matrizes_do_elemento(a, b)
    nos = ((0.0, 0.0), (a, 0.0), (a, b), (0.0, b))
    u = []
    for x, y in nos:
        u += [c1 * x * x + c2 * y * y + c3 * x * y, 2 * c2 * y + c3 * x, -(2 * c1 * x + c3 * y)]
    for x, y in ((a / 2, b / 2), (0.1 * a, 0.9 * b)):
        kappa = -pf._curvaturas(x, y) @ inversa @ np.array(u)
        assert kappa == pytest.approx([-2 * c1, -2 * c2, -2 * c3], abs=1e-9)
    # movimento de corpo rígido não tem energia
    rigido = []
    for x, y in nos:
        rigido += [1.0 + 0.2 * y - 0.1 * x, 0.2, 0.1]
    assert rigidez @ np.array(rigido) == pytest.approx(np.zeros(12), abs=1e-9)


def test_compressao_centrada_com_placa_grossa_da_pressao_uniforme():
    r = bp.calcular(replace(BASE, n_sd_kN=300.0))
    flex = pf.placa_flexivel(r, espessura_mm=400.0)
    assert flex.convergiu
    assert flex.pressao_maxima == pytest.approx(300e3 / (600 * 400), rel=5e-3)
    assert abs(flex.residuos[0]) < 1.0 and abs(flex.residuos[1]) < 1e3


def test_no_limite_rigido_reproduz_a_distribuicao_elastica_do_programa():
    # a mesma razão de rigidez do método elástico do programa (concreto 1, chumbador n·A_se)
    e = replace(BASE, n_sd_kN=50.0, m_sd_kNm=60.0, distribuicao=bp.DISTRIBUICAO_ELASTICA)
    r = bp.calcular(e)
    n = bp.E_ACO / bp.modulo_do_concreto(e.fck_MPa)
    a_se = bp.area_resistente(e, r.linha)
    flex = pf.placa_flexivel(
        r, espessura_mm=600.0, modulo_de_reacao=1.0, rigidez_do_chumbador=n * a_se
    )
    assert flex.forcas_nos_chumbadores == pytest.approx(r.forcas_nos_chumbadores, rel=1e-2, abs=1.0)
    w0, ax, _ = r.plano_pressao
    assert flex.pressao_maxima == pytest.approx(w0 + ax * 300, rel=1e-2)


def test_placa_fina_equilibra_e_mostra_a_alavanca():
    r = bp.calcular(replace(BASE, n_sd_kN=50.0, m_sd_kNm=60.0, t_placa_mm=16.0))
    fina = pf.placa_flexivel(r)
    grossa = pf.placa_flexivel(r, espessura_mm=200.0)
    assert fina.convergiu and grossa.convergiu
    # o equilíbrio fecha nas duas (as molas e as cargas no corpo rígido do pilar)
    for flex in (fina, grossa):
        assert abs(flex.residuos[0]) < 1.0
        assert abs(flex.residuos[1]) < 1e3 and abs(flex.residuos[2]) < 1e3
    # a placa fina descola na borda: o chumbador puxa mais que na grossa (efeito alavanca)
    assert max(fina.forcas_nos_chumbadores) > max(grossa.forcas_nos_chumbadores)
    assert fina.tensao_maxima_na_placa > grossa.tensao_maxima_na_placa


def test_comparacao_e_figura():
    r = bp.calcular(replace(BASE, n_sd_kN=-30.0, m_sd_kNm=30.0))
    flex = pf.placa_flexivel(r)
    linhas = pf.comparacao_com_a_rigida(r, flex)
    assert len(linhas) == len(r.geometria.posicoes) + 1
    figura = figura_da_placa_flexivel(r, flex)
    imagem = Image.open(io.BytesIO(figura.png))
    assert imagem.size[0] > 0 and "Placa flexível" in figura.titulo
