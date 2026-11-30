"""Barra (cantoneira simples, dupla ou chapa) parafusada na chapa de nó, NBR 8800 — contas à mão,
desenho no registro e a página."""

from __future__ import annotations

import math

import pytest

from core import bolted_connection as bc
from core import cena_3d as c3
from core import ligacao_barra_parafusada as lbp
from core import ligacoes as lg
from core.record_charts import imagens_do_registro
from tests.test_ligacoes_pagina import abrir


def _por_nome(linhas):
    return {v.nome: v for v in linhas}


def test_contas_a_mao_da_cantoneira_simples_2025():
    # L 2½" × ¼" (A = 767 mm², t = 6,35, x̄ = 18,3), 2 × 5/8" A325, s = 60, pontas 30/35, g = 35.
    v = _por_nome(lbp.calcular(lbp.EntradaBarraParafusada()))
    ab = math.pi * 15.9**2 / 4
    assert v["Parafusos: corte"].resistente == pytest.approx(0.45 * ab * 830 / 1.35 / 1000)
    dh = bc.dimensoes_do_furo('5/8"', bc.FURO_PADRAO, "NBR8800_2024")[0]  # furo-padrão da 2025
    ext = min(1.2 * (30 - dh / 2), 2.4 * 15.9) * 6.35 * 400 / 1.35 / 1000
    interno = min(1.2 * (60 - dh), 2.4 * 15.9) * 6.35 * 400 / 1.35 / 1000
    assert v["Contato e rasgamento na barra"].resistente == pytest.approx(ext + interno)
    assert v["Barra: escoamento da seção bruta"].resistente == pytest.approx(767 * 250 / 1.10 / 1e3)
    a_n = 767 - (dh + 2) * 6.35
    c_t = 1 - 18.3 / 60
    assert v["Barra: ruptura da seção líquida efetiva"].resistente == pytest.approx(
        c_t * a_n * 400 / 1.35 / 1000
    )
    l_bloco = 30 + 60
    a_gv, a_nv = l_bloco * 6.35, (l_bloco - 1.5 * (dh + 2)) * 6.35
    a_nt = (63.5 - 35 - (dh + 2) / 2) * 6.35
    rn = min(0.6 * 400 * a_nv + 400 * a_nt, 0.6 * 250 * a_gv + 400 * a_nt)
    assert v["Barra: colapso por rasgamento"].resistente == pytest.approx(rn / 1.35 / 1000)
    b_w = 2 * 60 * math.tan(math.radians(30))
    assert v["Chapa de nó: tração na seção de Whitmore (escoamento)"].resistente == pytest.approx(
        b_w * 8 * 250 / 1.10 / 1000
    )
    # 30 kN de tração e 20 kN de compressão: a ligação vai para o mínimo de 45 kN (6.1.5.2).
    assert v["Parafusos: corte"].solicitante == pytest.approx(45 / 2)
    assert v["Força mínima da ligação"].status == "INFO"


def test_cantoneira_dupla_tem_corte_duplo_e_metade_da_forca_em_cada():
    simples = _por_nome(lbp.calcular(lbp.EntradaBarraParafusada(n_t_sd_kN=100, n_c_sd_kN=0)))
    dupla = _por_nome(
        lbp.calcular(lbp.EntradaBarraParafusada(duas_pecas=True, n_t_sd_kN=100, n_c_sd_kN=0))
    )
    assert dupla["Parafusos: corte"].resistente == pytest.approx(
        2 * simples["Parafusos: corte"].resistente
    )
    assert dupla["Barra: escoamento da seção bruta"].resistente == pytest.approx(
        2 * simples["Barra: escoamento da seção bruta"].resistente
    )
    # A chapa de nó recebe a força inteira das duas cantoneiras: não dobra.
    assert dupla["Contato e rasgamento na chapa de nó"].resistente == pytest.approx(
        simples["Contato e rasgamento na chapa de nó"].resistente
    )


def test_um_parafuso_so_reprova_o_ct_e_avisa_na_chapa():
    v = _por_nome(lbp.calcular(lbp.EntradaBarraParafusada(n_parafusos=1)))
    assert v["Barra: ruptura da seção líquida efetiva"].status == "NÃO OK"
    assert v["Chapa de nó: seção de Whitmore"].status == "ALERTA"


def test_entradas_invalidas():
    with pytest.raises(lbp.LigacaoInvalida, match="gabarito"):
        lbp.calcular(lbp.EntradaBarraParafusada(gabarito_mm=70))
    with pytest.raises(lbp.LigacaoInvalida, match="tração ou a compressão"):
        lbp.calcular(lbp.EntradaBarraParafusada(n_t_sd_kN=0, n_c_sd_kN=0))
    with pytest.raises(lg.LigacaoInvalida):
        lg.calcular(lbp.EntradaBarraParafusada(parafuso="X"))


def test_desenho_no_registro_e_no_memorial():
    r = lg.calcular(lbp.EntradaBarraParafusada(duas_pecas=True, n_parafusos=3))
    assert r.tipo == lg.BARRA_PARAFUSADA and "2 × L 2 1/2" in r.titulo
    desenho = lbp.desenho(r.entrada)
    textos = " ".join(i.texto for i in desenho.itens if isinstance(i, c3.Etiqueta2D))
    assert "seção de Whitmore (30°)" in textos and "2 × 60" in textos and "g = 35" in textos
    circulos = [i for i in desenho.itens if isinstance(i, c3.Poligono2D) and len(i.pontos) == 20]
    assert len(circulos) == 3  # um por parafuso
    registro = lg.registro_ligacao(r)
    imagens, aviso = imagens_do_registro(registro, {})
    assert not aviso and [i["titulo"] for i in imagens] == ["Barra parafusada na chapa de nó"]
    grupos = dict(lg.verificacoes_por_grupo(r))
    assert {"Parafusos e contato", "Barra", "Chapa de nó"} <= set(grupos)


def test_pagina_calcula_e_mostra_o_desenho(banco_isolado):
    t = abrir(lg.BARRA_PARAFUSADA)
    assert any(s.value == "2. Os parafusos" for s in t.subheader)
    t.session_state["lig_bp_duas"] = True
    t.session_state["lig_bp_n"] = 3
    t.run()
    assert not t.exception, [str(e.value) for e in t.exception]
    assert {"A ligação", "Verificações", "Memorial desta ligação"} <= {s.value for s in t.subheader}
    assert any(m.label == "Status" for m in t.metric)
