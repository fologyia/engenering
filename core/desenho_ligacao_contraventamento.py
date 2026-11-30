"""Desenho da ligação de contraventamento: a chapa de nó no canto viga–coluna (UFM, DG29).

Coluna à esquerda, viga em cima, chapa no canto e a diagonal descendo a θ da vertical, em escala:
perfis, chapa (l_h, l_v e cortes), grupo de parafusos ao longo do eixo, seção de Whitmore (30° a
partir da fileira mais afastada até a mais próxima do canto), as forças de cálculo em cada
interface e o quadro com os valores. A posição do grupo ao longo do eixo é ilustrativa (60 mm de
folga das faces da viga e da coluna).

Sai como :class:`core.cena_3d.Desenho2D`: a página o mostra em SVG e o memorial em PNG, o mesmo
desenho nos dois. Sem Streamlit.
"""

from __future__ import annotations

import math

from core import cena_3d as c3
from core import contraventamento_ligacao as lig
from core import contraventamento_ufm as ufm

COR_TEXTO = "#1f2328"
COR_ESTRUTURA = "#5b6470"
COR_PERFIL = "#dfe3e8"
COR_TRACAO = "#1f6feb"
COR_FORCA = "#cf222e"
COR_CHAPA = "#f2d17a"
COR_CONTORNO_CHAPA = "#8a6d1a"
COR_PARAFUSO = "#3b3b3b"
COR_WHITMORE = "#2da44e"
COR_EIXO = "#8a9099"
COR_COTA = "#555555"
LARGURA, ALTURA = 780.0, 560.0
Item = c3.Poligono2D | c3.Linha2D | c3.Seta2D | c3.Etiqueta2D


def _n(valor: float, casas: int = 1) -> str:
    if not math.isfinite(valor):
        return "∞"
    return f"{valor:.{casas}f}".replace(".", ",")


def _texto(
    x: float,
    y: float,
    conteudo: str,
    *,
    tamanho: float = 12.0,
    ancora: str = "middle",
    cor: str = COR_TEXTO,
    peso: str = "normal",
    giro: float = 0.0,
) -> c3.Etiqueta2D:
    return c3.Etiqueta2D(x, y, conteudo, cor, tamanho, peso, False, ancora, giro)


def desenho(r: lig.ResultadoLigacao) -> c3.Desenho2D:
    e = r.entrada
    f = r.forcas
    caso_3 = e.caso == ufm.CASO_3
    dc = e.perfil_coluna.d_mm if e.ligacao_na_mesa_da_coluna else e.perfil_coluna.tw_mm
    db = e.perfil_viga.d_mm
    theta = math.radians(e.theta_graus)
    direcao = (math.sin(theta), -math.cos(theta))  # para baixo e para a direita
    perp = (math.cos(theta), math.sin(theta))  # para o lado da viga
    wp = (-e.perfil_coluna.d_mm / 2.0 if e.ligacao_na_mesa_da_coluna else 0.0, db / 2.0)
    arr = r.arranjo
    meia_grupo = arr.largura_do_grupo_mm / 2.0
    folga = 60.0
    t_inicio = 0.0
    for passo in range(0, 50000, 5):
        x = wp[0] + passo * direcao[0]
        y = wp[1] + passo * direcao[1]
        if x - meia_grupo * perp[0] >= folga and y + meia_grupo * perp[1] <= -folga:
            t_inicio = float(passo)
            break
    t_fim = t_inicio + arr.comprimento_do_grupo_mm

    def no_eixo(t: float, deslocamento: float = 0.0) -> tuple[float, float]:
        return (
            wp[0] + t * direcao[0] + deslocamento * perp[0],
            wp[1] + t * direcao[1] + deslocamento * perp[1],
        )

    lh, lv = e.lh_mm, (0.0 if caso_3 else e.lv_mm)
    borda = meia_grupo + arr.extremidade_mm
    t_borda = t_fim + arr.extremidade_mm + 30.0
    canto_a = no_eixo(t_borda, borda)
    canto_b = no_eixo(t_borda, -borda)
    pontos_chapa = [(e.corte_h_mm, 0.0), (max(lh, e.corte_h_mm + 1), 0.0), canto_a, canto_b]
    if caso_3:
        pontos_chapa.append((e.corte_h_mm, canto_b[1]))
    else:
        pontos_chapa += [(0.0, -lv), (0.0, -e.corte_v_mm)]
    fim_barra = t_fim + max(700.0, 0.6 * arr.comprimento_do_grupo_mm)
    ponta = no_eixo(fim_barra)
    xs = [x for x, _ in pontos_chapa] + [ponta[0], -dc]
    ys = [y for _, y in pontos_chapa] + [ponta[1], db]
    xmin, xmax = min(xs) - 90, max(xs) + 40
    ymin, ymax = min(ys) - 80, max(ys) + 50
    esquerda, direita, topo, base = 40.0, 250.0, 46.0, 40.0
    escala = min(
        (LARGURA - esquerda - direita) / (xmax - xmin), (ALTURA - topo - base) / (ymax - ymin)
    )

    def px(x: float) -> float:
        return esquerda + (x - xmin) * escala

    def py(y: float) -> float:
        return topo + (ymax - y) * escala

    def p(x: float, y: float) -> c3.Ponto2:
        return (px(x), py(y))

    def linha(a: c3.Ponto2, b: c3.Ponto2, cor: str, largura: float = 2.0, tracejado: str = ""):
        return c3.Linha2D(a, b, cor, largura, tracejado)

    def retangulo(x0: float, y0: float, x1: float, y1: float, cor: str, contorno: str) -> Item:
        return c3.Poligono2D(((x0, y0), (x1, y0), (x1, y1), (x0, y1)), cor, contorno, 2.0)

    itens: list[Item] = [
        retangulo(px(-dc), py(ymax), px(0), py(ymin), COR_PERFIL, COR_ESTRUTURA),
        retangulo(px(0), py(db), px(xmax), py(0), COR_PERFIL, COR_ESTRUTURA),
        _texto(px(xmax) - 8, py(db) + 14, f"viga {e.perfil_viga.nome}", tamanho=11, ancora="end"),
        _texto(
            px(-dc / 2),
            py(ymin) - 14,
            f"coluna {e.perfil_coluna.nome}",
            tamanho=11,
            giro=-90,
            ancora="start",
        ),
    ]
    eixo = "12 4 3 4"
    itens.append(linha(p(xmin, db / 2), p(xmax, db / 2), COR_EIXO, 1.0, eixo))
    if e.ligacao_na_mesa_da_coluna:
        itens.append(linha(p(-dc / 2, ymin), p(-dc / 2, ymax), COR_EIXO, 1.0, eixo))
    itens.append(
        c3.Poligono2D(tuple(p(x, y) for x, y in pontos_chapa), COR_CHAPA, COR_CONTORNO_CHAPA, 2.0)
    )
    # barra do contraventamento (contorno) e o eixo até o ponto de trabalho
    meia_barra = meia_grupo + 0.6 * arr.extremidade_mm + 15
    inicio_barra = t_inicio - arr.extremidade_mm
    for lado in (-1.0, 1.0):
        itens.append(
            linha(
                p(*no_eixo(inicio_barra, lado * meia_barra)),
                p(*no_eixo(fim_barra, lado * meia_barra)),
                COR_TRACAO,
                2.5,
            )
        )
    itens.append(
        linha(
            p(*no_eixo(inicio_barra, -meia_barra)),
            p(*no_eixo(inicio_barra, meia_barra)),
            COR_TRACAO,
            2.5,
        )
    )
    itens.append(linha(p(*wp), p(*ponta), COR_EIXO, 1.0, eixo))
    itens.append(c3.circulo(p(*wp), 5.0, preenchimento=COR_FORCA, contorno=COR_FORCA))
    itens.append(
        _texto(px(wp[0]) + 8, py(wp[1]) - 12, "ponto de trabalho", tamanho=10, ancora="start")
    )
    # Whitmore: da fileira mais afastada (por onde a força entra) até a mais próxima do canto
    meia_w = r.largura_de_whitmore_mm / 2.0
    for lado in (-1.0, 1.0):
        itens.append(
            linha(
                p(*no_eixo(t_fim, lado * meia_grupo)),
                p(*no_eixo(t_inicio, lado * meia_w)),
                COR_WHITMORE,
                1.5,
                "5 4",
            )
        )
    itens.append(
        linha(p(*no_eixo(t_inicio, -meia_w)), p(*no_eixo(t_inicio, meia_w)), COR_WHITMORE, 2.5)
    )
    # parafusos
    raio = max(2.5, 0.5 * 22.0 * escala)
    for i in range(arr.por_fileira):
        for jf in range(arr.fileiras):
            centro = no_eixo(
                t_inicio + i * arr.passo_mm, (jf - (arr.fileiras - 1) / 2) * arr.gabarito_mm
            )
            itens.append(
                c3.circulo(
                    p(*centro), raio, preenchimento=COR_PARAFUSO, contorno=COR_PARAFUSO, lados=16
                )
            )
    # cotas l_h (abaixo de tudo) e l_v (à esquerda da coluna)
    y_cota = min(ys) - 45
    itens.append(linha(p(0, y_cota), p(lh, y_cota), COR_COTA, 1.0))
    for x in (0.0, lh):
        itens.append(linha((px(x), py(y_cota) - 6), (px(x), py(y_cota) + 6), COR_COTA, 1.0))
    itens.append(_texto(px(lh / 2), py(y_cota) + 13, f"l_h = {_n(lh, 0)} mm", tamanho=11))
    if not caso_3:
        x_cota = -dc - 45
        itens.append(linha(p(x_cota, 0), p(x_cota, -lv), COR_COTA, 1.0))
        for y in (0.0, -lv):
            itens.append(linha((px(x_cota) - 6, py(y)), (px(x_cota) + 6, py(y)), COR_COTA, 1.0))
        itens.append(
            _texto(px(x_cota) - 12, py(-lv / 2), f"l_v = {_n(lv, 0)} mm", tamanho=11, giro=-90)
        )
    # forças nas interfaces, do lado do perfil (fora da chapa)
    xa = px(r.alfa_real_mm)
    itens.append(c3.Seta2D((xa - 55, py(0) - 16), (xa, py(0) - 16), COR_FORCA, 2.0, 10.0))
    itens.append(
        _texto(xa - 60, py(0) - 16, "H_b", tamanho=11, ancora="end", cor=COR_FORCA, peso="bold")
    )
    itens.append(c3.Seta2D((xa + 16, py(0) - 62), (xa + 16, py(0) - 4), COR_FORCA, 2.0, 10.0))
    itens.append(
        _texto(xa + 24, py(0) - 52, "V_b", tamanho=11, ancora="start", cor=COR_FORCA, peso="bold")
    )
    if not caso_3:
        yb = py(-r.beta_real_mm)
        itens.append(c3.Seta2D((px(0) - 62, yb + 14), (px(0) - 4, yb + 14), COR_FORCA, 2.0, 10.0))
        itens.append(_texto(px(0) - 50, yb + 28, "H_c", tamanho=11, cor=COR_FORCA, peso="bold"))
        itens.append(c3.Seta2D((px(0) - 18, yb + 50), (px(0) - 18, yb - 6), COR_FORCA, 2.0, 10.0))
        itens.append(
            _texto(px(0) - 26, yb - 16, "V_c", tamanho=11, ancora="end", cor=COR_FORCA, peso="bold")
        )
    # quadro de valores
    xq = LARGURA - direita + 18
    quadro: list[tuple[str, bool]] = [
        ("Forças de cálculo (UFM)", True),
        (
            f"P = {_n(max(e.P_tracao_kN, e.P_compressao_kN), 0)} kN a "
            f"{_n(e.theta_graus, 1)}° da vertical",
            False,
        ),
        ("Chapa–viga", True),
        (f"  H_b = {_n(f.viga_cisalhamento_kN, 0)} kN   V_b = {_n(f.viga_normal_kN, 0)} kN", False),
    ]
    if not caso_3:
        quadro += [
            ("Chapa–coluna", True),
            (
                f"  V_c = {_n(f.coluna_cisalhamento_kN, 0)} kN   "
                f"H_c = {_n(f.coluna_normal_kN, 0)} kN",
                False,
            ),
        ]
    quadro += [
        ("Viga–coluna", True),
        (f"  V = {_n(f.vc_cisalhamento_kN, 0)} kN   N = {_n(f.vc_axial_kN, 0)} kN", False),
        ("Geometria", True),
        (f"  α̅ = {_n(f.alfa_ideal_mm, 0)} mm   α = {_n(r.alfa_real_mm, 0)} mm", False),
    ]
    if not caso_3:
        quadro.append(
            (f"  β̅ = {_n(f.beta_ideal_mm, 0)} mm   β = {_n(r.beta_real_mm, 0)} mm", False)
        )
    quadro += [
        (f"  chapa t = {_n(e.t_chapa_mm, 1)} mm", False),
        (
            f"  {arr.fileiras} × {arr.por_fileira} parafusos {e.designacao_do_parafuso} "
            f"{e.grau_do_parafuso}",
            False,
        ),
        (f"  Whitmore {_n(r.largura_de_whitmore_mm, 0)} mm", False),
        (
            f"  solda {_n(e.perna_na_viga_mm, 0)} mm na viga"
            + ("" if caso_3 else f", {_n(e.perna_na_coluna_mm, 0)} mm na coluna"),
            False,
        ),
    ]
    y = topo + 4
    for texto, negrito in quadro:
        itens.append(
            _texto(xq, y, texto, tamanho=11, ancora="start", peso="bold" if negrito else "normal")
        )
        y += 18
    itens.append(linha((xq, y + 12), (xq + 22, y + 12), COR_WHITMORE, 3.0, "5 4"))
    itens.append(_texto(xq + 28, y + 12, "seção de Whitmore", tamanho=11, ancora="start"))
    itens.append(
        _texto(
            16,
            20,
            "Chapa de nó — viga em cima, coluna à esquerda (em escala)",
            tamanho=14,
            ancora="start",
            peso="bold",
        )
    )
    itens.append(
        _texto(
            16,
            ALTURA - 14,
            "Posição do grupo ao longo do eixo e recortes ilustrativos: confira no desenho de "
            "fabricação.",
            tamanho=10,
            ancora="start",
            cor="#666666",
        )
    )
    return c3.Desenho2D(LARGURA, ALTURA, tuple(itens))


def figura_para_o_registro(r: lig.ResultadoLigacao) -> dict[str, object]:
    return c3.desenho_para_dicionario(
        desenho(r),
        legenda=(
            "Chapa de nó da ligação de contraventamento em escala: perfis, chapa, parafusos, seção "
            "de Whitmore e forças de cálculo nas interfaces (UFM, AISC Design Guide 29)."
        ),
    )
