"""Figuras de apoio às contas da base de pilar, para o memorial.

Cada figura mostra uma conta do memorial, ao lado dela:

* :func:`figura_das_pressoes` — o corte pelo plano do momento: a pressão de contato sob a placa
  (o bloco uniforme da 6.7 ou o trapézio da distribuição elástica), a resultante de compressão e
  as forças nos chumbadores tracionados, com N e M de cálculo;
* :func:`figura_da_tracao_a_45` — a planta da tração na placa: o balanço m de cada chumbador até a
  face da mesa e a largura b_eff aberta a 45° (limitada pela borda e pela metade do espaçamento);
* :func:`figura_do_cone` — a planta do bloco com a área projetada A_Nc do cone de concreto do grupo
  tracionado (o quadrado de lado 3·h_ef de cada chumbador, cortado pelas bordas e pela
  sobreposição) e as distâncias às bordas;
* :func:`figura_da_ruptura_da_borda` e :func:`figura_da_frente_da_placa` — a superfície de ruptura
  do concreto pela cortante (ACI 318-19 17.7.2 e 17.11.3): a planta com c_a1 e o traço da superfície,
  e a face do bloco com a área projetada A_Vc;
* :func:`figura_da_interacao` — o ponto (V/φV_n; N/φN_n) de cada combinação contra a fronteira da
  interação da 17.8.

Desenhos em tons de cinza, legíveis impressos em preto e branco; as medidas saem das mesmas
funções do cálculo (:func:`core.base_de_pilar.aberturas_a_45_graus`,
:func:`core.base_de_pilar.area_do_cone`).
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import Any

from PIL import Image, ImageDraw

from core import base_de_pilar as bp
from core import desenho_girado as dg
from core.beam_charts import ImagemDiagrama, _fonte, figura_final
from core.graficos_memorial import fonte_em_negrito

ESC = dg.ESC
_FUNDO = "#ffffff"
_TRACO = "#111827"
_COTA = "#374151"
_PLACA = "#e5e7eb"
_PILAR = "#9ca3af"
_CONCRETO = "#f3f4f6"
_HACHURA = "#6b7280"
_LARGURA_PX, _ALTURA_PX = 900, 560
Ponto = tuple[float, float]


def _n(valor: float, casas: int = 0) -> str:
    return f"{valor:.{casas}f}".replace(".", ",")


def _hachurar(
    imagem: Image.Image, pontos: Sequence[Ponto], *, passo: float = 9 * ESC, angulo: float = 45.0
) -> None:
    """Linhas paralelas dentro do polígono (px): a área sem depender de cor."""
    if len(pontos) < 3:
        return
    mascara = Image.new("L", imagem.size, 0)
    ImageDraw.Draw(mascara).polygon(list(pontos), fill=255)
    camada = Image.new("RGB", imagem.size, _HACHURA)
    linhas = Image.new("L", imagem.size, 0)
    d = ImageDraw.Draw(linhas)
    xs = [p[0] for p in pontos]
    ys = [p[1] for p in pontos]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    altura = y1 - y0
    tg = math.tan(math.radians(angulo))
    inicio = x0 - altura / tg if tg else x0
    x = inicio
    while x <= x1:
        d.line([(x, y1), (x + altura / tg, y0)] if tg else [(x, y0), (x, y1)], fill=255, width=ESC)
        x += passo
    from PIL import ImageChops

    imagem.paste(camada, (0, 0), ImageChops.multiply(mascara, linhas))


def _seta(d: ImageDraw.ImageDraw, a: Ponto, b: Ponto, *, largura: int = 3 * ESC) -> None:
    dg.seta(d, a, b, _TRACO, largura=largura, ponta_px=11 * ESC)


def _texto(
    d: ImageDraw.ImageDraw, ponto: Ponto, texto: str, ancora: str = "mm", *, negrito: bool = False
) -> None:
    fonte = fonte_em_negrito(12 * ESC) if negrito else _fonte(12 * ESC)
    caixa = d.textbbox(ponto, texto, font=fonte, anchor=ancora)
    d.rectangle([caixa[0] - 3 * ESC, caixa[1] - 2 * ESC, caixa[2] + 3 * ESC, caixa[3] + 2 * ESC], fill=_FUNDO)  # fmt: skip
    d.text(ponto, texto, fill=_TRACO, font=fonte, anchor=ancora)


def _cota(
    d: ImageDraw.ImageDraw, a: Ponto, b: Ponto, lado: Ponto, texto: str, afasta: float
) -> None:
    dg.cota_alinhada(d, a, b, lado, texto, afasta, cor=_COTA, fundo=True)


def _retangulo(tela: dg.Tela, x0: float, y0: float, x1: float, y1: float) -> list[Ponto]:
    """Retângulo em mm (y para cima) como polígono em px."""
    return [tela(x0, -y0), tela(x1, -y0), tela(x1, -y1), tela(x0, -y1)]


def _perfil(d: ImageDraw.ImageDraw, tela: dg.Tela, g: bp.Geometria) -> None:
    """O perfil do pilar em planta (I com as mesas paralelas a y, ou U)."""
    d.polygon([tela(x, -y) for x, y in bp.contorno_do_perfil(g)], fill=_PILAR, outline=_TRACO)


def _chumbador(
    d: ImageDraw.ImageDraw, tela: dg.Tela, x: float, y: float, raio_mm: float, cheio: bool
) -> None:
    cx, cy = tela(x, -y)
    raio = max(raio_mm * tela.esc, 4 * ESC)
    d.ellipse(
        [cx - raio, cy - raio, cx + raio, cy + raio],
        fill=_TRACO if cheio else _FUNDO,
        outline=_TRACO,
        width=2 * ESC,
    )


# ============================================================================================
# Pressão sob a placa e forças nos chumbadores (corte)
# ============================================================================================
def _pressao_no_corte(r: bp.ResultadoBase) -> tuple[Any, float, str]:
    """(σ(x) em MPa, σ máxima, como ela se distribui) no corte pelo plano do momento."""
    corte = bp.corte_de_pressao(r)
    if corte is None:
        return (lambda x: 0.0), 0.0, "sem contato"
    a, b, qa, qb, y = corte

    def pressao(x):
        if x < a or x > b or a == b:
            return 0.0
        return qa + (qb - qa) * (x - a) / (b - a)

    tipo = (
        "linear elástica"
        if r.entrada.distribuicao == bp.DISTRIBUICAO_ELASTICA
        else "bloco uniforme"
    )
    return pressao, max(qa, qb), f"{tipo}, corte y = {_n(y, 2)} mm"


def figura_das_pressoes(r: bp.ResultadoBase, combinacao: str = "") -> ImagemDiagrama | None:
    """O corte da base com a pressão de contato e as forças nos chumbadores (ver o módulo)."""
    e, g = r.entrada, r.geometria
    sigma, sigma_max, onde = _pressao_no_corte(r)
    forcas_por_x: dict[float, float] = {}
    for (x, _), f in zip(g.posicoes, r.forcas_nos_chumbadores, strict=True):
        chave = round(x, 6)
        forcas_por_x[chave] = max(forcas_por_x.get(chave, 0.0), f)
    if sigma_max <= 0 and not any(f > 0 for f in forcas_por_x.values()):
        return None
    lx = g.lx
    t_desenho = max(e.t_placa_mm, 0.035 * lx)
    profundidade = 0.22 * lx
    altura_pilar = 0.30 * lx
    pontos = [
        (-lx / 2 - 0.30 * lx, -altura_pilar - 0.12 * lx),
        (lx / 2 + 0.30 * lx, t_desenho + 0.42 * lx),
    ]
    imagem = Image.new("RGB", (_LARGURA_PX * ESC, _ALTURA_PX * ESC), _FUNDO)
    d = ImageDraw.Draw(imagem)
    tela = dg.Tela(pontos, (30, 20, _LARGURA_PX - 30, _ALTURA_PX - 20))

    # concreto, placa e pilar
    d.line([tela(-lx / 2 - 0.25 * lx, t_desenho), tela(lx / 2 + 0.25 * lx, t_desenho)], fill=_COTA, width=2 * ESC)  # fmt: skip
    d.rectangle(
        [tela(-lx / 2, 0), tela(lx / 2, t_desenho)], fill=_PLACA, outline=_TRACO, width=2 * ESC
    )
    d.rectangle(
        [tela(-g.d / 2, -altura_pilar), tela(g.d / 2, 0)],
        fill=_FUNDO,
        outline=_TRACO,
        width=2 * ESC,
    )
    for x0, x1 in ((-g.d / 2, -g.d / 2 + g.t_f), (g.d / 2 - g.t_f, g.d / 2)):
        d.rectangle([tela(x0, -altura_pilar), tela(x1, 0)], fill=_PILAR, outline=_TRACO)

    # pressão de contato
    if sigma_max > 0:
        amostras = [(-lx / 2 + lx * k / 200) for k in range(201)]
        corte = bp.corte_de_pressao(r)
        assert corte is not None
        amostras = sorted(set(amostras + list(corte[:2])))
        valores = [sigma(x) for x in amostras]
        borda = [
            tela(x, t_desenho + profundidade * v / sigma_max)
            for x, v in zip(amostras, valores, strict=True)
        ]
        poligono = [tela(amostras[0], t_desenho), *borda, tela(amostras[-1], t_desenho)]
        d.polygon(poligono, fill=_CONCRETO)
        _hachurar(imagem, poligono, angulo=90.0, passo=7 * ESC)
        d.line(borda, fill=_TRACO, width=2 * ESC)
        com_pressao = [x for x, v in zip(amostras, valores, strict=True) if v > 1e-9]
        if com_pressao:  # σ no meio do trecho (uniforme) ou na borda mais comprimida (linear)
            inicio, fim = min(com_pressao), max(com_pressao)
            uniforme = abs(sigma(inicio) - sigma(fim)) <= 1e-6 * sigma_max
            x_rotulo = (inicio + fim) / 2 if uniforme else max(amostras, key=sigma)
            fundo_do_diagrama = t_desenho + profundidade * sigma(x_rotulo) / sigma_max
            _texto(d, dg.mais(tela(x_rotulo, fundo_do_diagrama), (0, 1), 14 * ESC), f"σ = {_n(sigma_max, 2)} MPa", "mt", negrito=True)  # fmt: skip
        if com_pressao:
            inicio, fim = min(com_pressao), max(com_pressao)
            y_cota = t_desenho + profundidade + 0.10 * lx
            _cota(d, tela(inicio, y_cota), tela(fim, y_cota), (0, 1), f"trecho comprimido {_n(fim - inicio, 0)} mm", 0)  # fmt: skip
        # a resultante de compressão: C = N + ΣF
        compressao = e.n_sd_kN * 1e3 + sum(r.forcas_nos_chumbadores)
        if compressao > 0 and r.centro_pressao is not None:
            x_c = r.centro_pressao[0]
            ponta = tela(x_c, t_desenho)
            base = tela(x_c, t_desenho + profundidade * 0.95)
            _seta(d, base, ponta)
            meio = ((base[0] + ponta[0]) / 2, (base[1] + ponta[1]) / 2)
            _texto(d, dg.mais(meio, (1, 0), 8 * ESC), f"C = {_n(compressao / 1e3, 1)} kN", "lm")

    # chumbadores e as forças de tração
    for x, f in sorted(forcas_por_x.items()):
        d.line([tela(x, -0.06 * lx), tela(x, t_desenho + 0.34 * lx)], fill=_TRACO, width=3 * ESC)
        d.rectangle(
            [tela(x - 0.025 * lx, -0.06 * lx), tela(x + 0.025 * lx, -0.02 * lx)], fill=_TRACO
        )
        if f > 0:
            a = tela(x, t_desenho + 0.06 * lx)
            b = tela(x, t_desenho + 0.26 * lx)
            _seta(d, a, b)
            lado = -1 if x < 0 else 1
            _texto(d, dg.mais(b, (lado, 0), 10 * ESC), f"F_t = {_n(f / 1e3, 2)} kN", "lm" if lado > 0 else "rm", negrito=True)  # fmt: skip

    # N e M no topo do pilar
    topo = tela(0, -altura_pilar)
    n_kn = e.n_sd_kN
    if abs(n_kn) > 1e-9:
        a, b = dg.mais(topo, (0, -1), 60 * ESC), dg.mais(topo, (0, -1), 6 * ESC)
        if n_kn > 0:
            _seta(d, a, b)  # compressão: N empurra o pilar
        else:
            _seta(d, b, a)
    esforcos = f"N = {_n(n_kn, 1)} kN" + (f";  M = {_n(e.m_sd_kNm, 1)} kN·m" if e.m_sd_kNm else "")
    if e.m_sd_y_kNm:
        esforcos += f";  M_y = {_n(e.m_sd_y_kNm, 1)} kN·m"
    _texto(d, dg.mais(topo, (1, -1), 40 * ESC), esforcos, "lm")

    titulo = "Pressão sob a placa e forças nos chumbadores" + (
        f" — {combinacao}" if combinacao else ""
    )
    legenda = (
        f"Pressão de contato ({onde}, caso {r.caso}). A seta C representa a resultante da área "
        "inteira, projetada no corte. F_t indica a maior tração na fila de chumbadores."
    )
    return figura_final(imagem, titulo, legenda)


# ============================================================================================
# Tração na placa: balanço m e largura b_eff a 45° (planta)
# ============================================================================================
def figura_da_tracao_a_45(r: bp.ResultadoBase, combinacao: str = "") -> ImagemDiagrama | None:
    """A planta com a largura efetiva a 45° de cada chumbador externo tracionado."""
    g = r.geometria
    aberturas = bp.aberturas_a_45_graus(g, r.forcas_nos_chumbadores)
    if not aberturas:
        return None
    fy = bp.ACOS[r.entrada.aco_placa][0]
    governa = max(aberturas, key=lambda a: a.f * a.m / a.b_eff)
    margem = 0.18 * max(g.lx, g.ly)
    pontos = [(-g.lx / 2 - margem, -g.ly / 2 - margem), (g.lx / 2 + margem, g.ly / 2 + margem)]
    imagem = Image.new("RGB", (_LARGURA_PX * ESC, _ALTURA_PX * ESC), _FUNDO)
    d = ImageDraw.Draw(imagem)
    tela = dg.Tela(pontos, (30, 20, _LARGURA_PX - 30, _ALTURA_PX - 20))
    d.polygon(
        _retangulo(tela, -g.lx / 2, -g.ly / 2, g.lx / 2, g.ly / 2), fill=_PLACA, outline=_TRACO
    )
    _perfil(d, tela, g)
    for a in aberturas:
        s = 1.0 if a.x > 0 else -1.0
        face = s * g.d / 2
        poligono = [
            tela(a.x, -a.y),
            tela(a.x - s * a.lado_mais, -(a.y + a.lado_mais)),
            tela(face, -(a.y + a.lado_mais)),
            tela(face, -(a.y - a.lado_menos)),
            tela(a.x - s * a.lado_menos, -(a.y - a.lado_menos)),
        ]
        d.polygon(poligono, fill=_FUNDO)
        _hachurar(imagem, poligono, passo=8 * ESC)
        d.polygon(poligono, outline=_TRACO, width=(3 if a is governa else 1) * ESC)
    raio = r.linha.d_b / 2
    tracionados = {(round(a.x, 6), round(a.y, 6)) for a in aberturas}
    for x, y in g.posicoes:
        _chumbador(d, tela, x, y, raio, (round(x, 6), round(y, 6)) in tracionados)
    # cotas do que governa
    s = 1.0 if governa.x > 0 else -1.0
    face = s * g.d / 2
    raio_px = max(r.linha.d_b / 2 * tela.esc, 4 * ESC)
    _cota(  # abaixo do chumbador, para o texto não cobrir o círculo
        d,
        tela(governa.x, -governa.y),
        tela(face, -governa.y),
        (0, 1),
        f"m = {_n(governa.m, 1)} mm",
        raio_px + 10 * ESC,
    )
    _cota(  # do lado do chumbador, fora da mesa
        d,
        tela(face, -(governa.y - governa.lado_menos)),
        tela(face, -(governa.y + governa.lado_mais)),
        (s, 0),
        f"b_eff = {_n(governa.b_eff, 1)} mm",
        8 * ESC,
    )
    t = math.sqrt(
        4
        * governa.f
        * governa.m
        / (governa.b_eff * fy / bp.sd.coeficientes(r.entrada.combinacao).a1)
    )
    titulo = "Tração na placa: balanço até a face da mesa e largura a 45°" + (
        f" — {combinacao}" if combinacao else ""
    )
    legenda = (
        "Planta: cada chumbador tracionado (em preto) carrega a faixa da placa aberta a 45° até a "
        "face da mesa, limitada pela borda da placa e pela metade do espaçamento; a faixa em traço "
        f"grosso é a que governa: F_t = {_n(governa.f / 1e3, 2)} kN, m = {_n(governa.m, 1)} mm, "
        f"b_eff = {_n(governa.b_eff, 1)} mm → t = {_n(t, 1)} mm."
    )
    return figura_final(imagem, titulo, legenda)


# ============================================================================================
# Cone de concreto (planta do bloco)
# ============================================================================================
def figura_do_cone(r: bp.ResultadoBase, combinacao: str = "") -> ImagemDiagrama | None:
    """A planta do bloco com a área projetada A_Nc do cone do grupo tracionado."""
    e, g = r.entrada, r.geometria
    area = bp.area_do_cone(e, g, r.linha, r.forcas_nos_chumbadores)
    if area is None:
        return None
    bx, by, h = area.bx, area.by, area.h_ef
    margem = 0.16 * max(bx, by)
    xmin, xmax, ymin, ymax = bp.limites_bloco(e, bx, by)
    pontos = [(xmin - margem, -ymax - margem), (xmax + margem, -ymin + margem)]
    imagem = Image.new("RGB", (_LARGURA_PX * ESC, _ALTURA_PX * ESC), _FUNDO)
    d = ImageDraw.Draw(imagem)
    tela = dg.Tela(pontos, (30, 20, _LARGURA_PX - 30, _ALTURA_PX - 20))
    d.polygon(_retangulo(tela,xmin,ymin,xmax,ymax), fill=_CONCRETO, outline=_TRACO, width=2 * ESC)  # fmt: skip
    x0, x1, y0, y1 = area.retangulo
    for x, y, _ in area.tracionados:  # o quadrado 3·h_ef de cada um, cortado pelo bloco
        canto = (
            max(x - 1.5 * h, xmin), max(y - 1.5 * h, ymin),
            min(x + 1.5 * h, xmax), min(y + 1.5 * h, ymax),
        )  # fmt: skip
        quadrado = _retangulo(tela, *canto)
        _hachurar(imagem, quadrado, passo=9 * ESC)
        for k in range(4):
            dg.tracejado(d, quadrado[k], quadrado[(k + 1) % 4], _COTA, largura=ESC)
    d.polygon(_retangulo(tela, -g.lx / 2, -g.ly / 2, g.lx / 2, g.ly / 2), outline=_COTA, width=ESC)
    tracionados = {(round(x, 6), round(y, 6)) for x, y, _ in area.tracionados}
    for x, y in g.posicoes:
        _chumbador(d, tela, x, y, r.linha.d_b / 2, (round(x, 6), round(y, 6)) in tracionados)
    # distâncias às bordas, dos chumbadores tracionados extremos
    xs = [x for x, _, _ in area.tracionados]
    ys = [y for _, y, _ in area.tracionados]
    c_menos_x, c_mais_x, c_menos_y, c_mais_y = area.bordas
    y_meio = (min(ys) + max(ys)) / 2
    x_meio = (min(xs) + max(xs)) / 2
    _cota(d, tela(xmin, -y_meio), tela(min(xs), -y_meio), (0, -1), f"c = {_n(c_menos_x, 0)}", 0)
    _cota(d, tela(max(xs), -y_meio), tela(xmax, -y_meio), (0, -1), f"c = {_n(c_mais_x, 0)}", 0)
    _cota(d, tela(x_meio, -ymin), tela(x_meio, -min(ys)), (1, 0), f"c = {_n(c_menos_y, 0)}", 0)
    _cota(d, tela(x_meio, -max(ys)), tela(x_meio, -ymax), (1, 0), f"c = {_n(c_mais_y, 0)}", 0)
    _texto(
        d,
        tela(x1, -y1),
        f"A_Nc = {_n(area.a_nc / 100, 0)} cm²",
        "rb",
        negrito=True,
    )
    reducao = (
        f"; h_ef útil {_n(h, 0)} mm, reduzido de {_n(area.h_ef_informado, 0)} mm pela ACI 17.6.2.1.2"
        if area.reduzido
        else f"; h_ef = {_n(h, 0)} mm"
    )
    titulo = "Cone de concreto: área projetada A_Nc no bloco" + (
        f" — {combinacao}" if combinacao else ""
    )
    legenda = (
        f"Planta do bloco {_n(bx, 0)} × {_n(by, 0)} mm: em tracejado, o quadrado de lado 3·h_ef de "
        f"cada chumbador tracionado (em preto); hachurada, a área A_Nc do grupo, cortada pelas "
        f"bordas e sem contar a sobreposição; A_Nco = 9·h_ef² = {_n(area.a_nco / 100, 0)} cm²"
        f"{reducao}; c, a distância de cada borda."
    )
    return figura_final(imagem, titulo, legenda)


# ============================================================================================
# Ruptura do concreto da borda por cortante (planta e face do bloco)
# ============================================================================================
def _face_do_bloco(
    imagem: Image.Image,
    d: ImageDraw.ImageDraw,
    caixa: tuple[int, int, int, int],
    largura: float,
    h_a: float,
    de: float,
    ate: float,
    altura: float,
    vazio: tuple[float, float, float] | None = None,
) -> dg.Tela:
    """A face do bloco para onde a cortante empurra, com A_Vc hachurada (mm; v ao longo da face,
    de −largura/2 a +largura/2; profundidade para baixo). ``vazio`` (de, até, altura) é a área de
    contato da placa de cisalhamento, que fica fora de A_Vc."""
    margem = 0.12 * max(largura, h_a)
    tela = dg.Tela([(-largura / 2 - margem, -margem), (largura / 2 + margem, h_a + margem)], caixa)
    d.polygon([tela(-largura / 2, 0), tela(largura / 2, 0), tela(largura / 2, h_a), tela(-largura / 2, h_a)], fill=_CONCRETO, outline=_TRACO, width=2 * ESC)  # fmt: skip
    area = [tela(de, 0), tela(ate, 0), tela(ate, altura), tela(de, altura)]
    d.polygon(area, fill=_FUNDO)
    _hachurar(imagem, area, passo=9 * ESC)
    d.polygon(area, outline=_TRACO, width=2 * ESC)
    if vazio is not None:
        v0, v1, prof = vazio
        buraco = [tela(v0, 0), tela(v1, 0), tela(v1, prof), tela(v0, prof)]
        d.polygon(buraco, fill=_FUNDO, outline=_TRACO, width=ESC)
    _cota(d, tela(de, 0), tela(ate, 0), (0, -1), f"{_n(ate - de, 0)} mm", 10 * ESC)
    _cota(d, tela(ate, 0), tela(ate, altura), (1, 0), f"{_n(altura, 0)} mm", 10 * ESC)
    _cota(d, tela(-largura / 2, 0), tela(-largura / 2, h_a), (-1, 0), f"h_a = {_n(h_a, 0)}", 10 * ESC)  # fmt: skip
    return tela


def figura_da_ruptura_da_borda(r: bp.ResultadoBase, combinacao: str = "") -> ImagemDiagrama | None:
    """A ruptura do concreto da borda pela cortante dos chumbadores (ACI 318-19 17.7.2): a planta
    com a fila da frente, c_a1 e o traço da superfície, e a face do bloco com A_Vc."""
    detalhe = bp.detalhe_da_ruptura_da_borda(r)
    if detalhe is None:
        return None
    v, resistente, m = detalhe
    e, g = r.entrada, r.geometria
    eixo, sinal = int(m["eixo"]), int(m["sinal"])
    bx, by, h_a, c1 = m["bx"], m["by"], m["h_a"], m["c1"]
    imagem = Image.new("RGB", (_LARGURA_PX * ESC, _ALTURA_PX * ESC), _FUNDO)
    d = ImageDraw.Draw(imagem)
    # planta do bloco (y para cima nas contas; a tela tem y para baixo)
    margem = 0.12 * max(bx, by)
    planta = dg.Tela([(-bx / 2 - margem, -by / 2 - margem), (bx / 2 + margem, by / 2 + margem)], (20, 40, 440, 520))  # fmt: skip
    d.polygon(_retangulo(planta, -bx / 2, -by / 2, bx / 2, by / 2), fill=_CONCRETO, outline=_TRACO, width=2 * ESC)  # fmt: skip
    dx, dy = e.desloc_x_mm, e.desloc_y_mm
    d.polygon(_retangulo(planta, dx - g.lx / 2, dy - g.ly / 2, dx + g.lx / 2, dy + g.ly / 2), fill=_PLACA, outline=_TRACO)  # fmt: skip
    fila = [tuple(p) for p in m["fila"]]
    # o traço da superfície em planta: da fila da frente até a face, abrindo 1,5·c_a1 de cada lado
    frente = m["frente"]
    face = sinal * (bx if eixo == 0 else by) / 2
    transversais = [p[1 - eixo] for p in fila]

    def ponto(ao_longo: float, transversal: float) -> Ponto:
        x, y = (ao_longo, transversal) if eixo == 0 else (transversal, ao_longo)
        return planta(x, -y)

    traco = [
        ponto(frente, min(transversais)), ponto(frente, max(transversais)),
        ponto(face, m["ate"]), ponto(face, m["de"]),
    ]  # fmt: skip
    _hachurar(imagem, traco, passo=9 * ESC)
    d.polygon(traco, outline=_TRACO, width=2 * ESC)
    na_fila = {(round(p[0], 6), round(p[1], 6)) for p in fila}
    for x, y in g.posicoes:
        xb, yb = x + dx, y + dy
        _chumbador(d, planta, xb, yb, r.linha.d_b / 2, (round(xb, 6), round(yb, 6)) in na_fila)
    meio = (min(transversais) + max(transversais)) / 2
    inicio = ponto(frente - sinal * 0.18 * c1, meio)
    _seta(d, inicio, ponto(frente - sinal * 0.02 * c1, meio))
    lado = (0, -1) if eixo == 0 else (-1, 0)
    _cota(d, ponto(frente, max(transversais)), ponto(face, max(transversais)), lado, f"c_a1 = {_n(c1, 0)}", 16 * ESC)  # fmt: skip
    _texto(d, (230 * ESC, 32 * ESC), "Planta do bloco", "mb", negrito=True)
    # a face do bloco
    largura_face = by if eixo == 0 else bx
    _face_do_bloco(imagem, d, (470, 80, 880, 470), largura_face, h_a, m["de"], m["ate"], m["altura"])  # fmt: skip
    _texto(d, (675 * ESC, 32 * ESC), "Face do bloco: A_Vc", "mb", negrito=True)
    _texto(d, (675 * ESC, 500 * ESC), f"A_Vc = {_n(m['a_vc'] / 100, 0)} cm²; A_Vco = 4,5·c_a1² = {_n(m['a_vco'] / 100, 0)} cm²", "mm")  # fmt: skip
    direcao = ("+" if sinal > 0 else "−") + ("x" if eixo == 0 else "y")
    titulo = "Ruptura do concreto da borda pela cortante" + (
        f" — {combinacao}" if combinacao else ""
    )
    legenda = (
        f"Planta: a fila da frente (em preto) leva a cortante para a face {direcao} do bloco "
        f"(ACI 318-19 17.7.2, a hipótese do AISC Design Guide 1); hachurado, o traço da superfície "
        f"de ruptura, que abre 1,5·c_a1 de cada lado. Face: a área projetada A_Vc, de altura "
        f"mín(1,5·c_a1; h_a). V = {_n(v / 1e3, 1)} kN; φ·V_cbg = {_n(resistente / 1e3, 1)} kN."
    )
    return figura_final(imagem, titulo, legenda)


def figura_da_frente_da_placa(r: bp.ResultadoBase, combinacao: str = "") -> ImagemDiagrama | None:
    """O concreto à frente da placa de cisalhamento (ACI 318-19 17.11.3): a placa, c_a1 e a face do
    bloco com A_Vc, descontada a área de contato A_ef,sl."""
    detalhe = bp.detalhe_da_frente_da_placa(r)
    if detalhe is None:
        return None
    v, resistente, m = detalhe
    c1, h_ef, h_a = m["c1"], m["h_ef"], m["h_a"]
    meia_l, meia_t = m["meia_l"], m["meia_t"]
    largura, espessura = m["largura_face"], m["espessura"]
    imagem = Image.new("RGB", (_LARGURA_PX * ESC, _ALTURA_PX * ESC), _FUNDO)
    d = ImageDraw.Draw(imagem)
    # planta local: u ao longo da cortante (para a direita), v transversal; a placa no centro
    margem = 0.15 * max(meia_l, meia_t)
    planta = dg.Tela([(-margem - espessura, -meia_t - margem), (meia_l + margem, meia_t + margem)], (20, 60, 440, 500))  # fmt: skip
    d.polygon([planta(-espessura - margem * 0.6, -meia_t), planta(meia_l, -meia_t), planta(meia_l, meia_t), planta(-espessura - margem * 0.6, meia_t)], fill=_CONCRETO, outline=_TRACO, width=2 * ESC)  # fmt: skip
    face = meia_l
    traco = [planta(espessura / 2, -largura / 2), planta(espessura / 2, largura / 2), planta(face, m["ate"]), planta(face, m["de"])]  # fmt: skip
    _hachurar(imagem, traco, passo=9 * ESC)
    d.polygon(traco, outline=_TRACO, width=2 * ESC)
    d.polygon([planta(-espessura / 2, -largura / 2), planta(espessura / 2, -largura / 2), planta(espessura / 2, largura / 2), planta(-espessura / 2, largura / 2)], fill=_PILAR, outline=_TRACO, width=2 * ESC)  # fmt: skip
    _seta(d, planta(-espessura / 2 - 0.25 * c1, 0), planta(-espessura / 2 - 0.02 * c1, 0))
    _cota(d, planta(espessura / 2, largura / 2), planta(face, largura / 2), (0, -1), f"c_a1 = {_n(c1, 0)}", 14 * ESC)  # fmt: skip
    _texto(d, (230 * ESC, 32 * ESC), "Planta: a placa de cisalhamento", "mb", negrito=True)
    _face_do_bloco(imagem, d, (470, 80, 880, 470), 2 * meia_t, h_a, m["de"], m["ate"], m["altura"], vazio=(-largura / 2, largura / 2, h_ef))  # fmt: skip
    _texto(d, (675 * ESC, 32 * ESC), "Face do bloco: A_Vc sem A_ef,sl", "mb", negrito=True)
    _texto(d, (675 * ESC, 500 * ESC), f"A_Vc = {_n(m['a_vc'] / 100, 0)} cm²; h_ef,sl = {_n(h_ef, 0)} mm", "mm")  # fmt: skip
    titulo = "Concreto à frente da placa de cisalhamento" + (
        f" — {combinacao}" if combinacao else ""
    )
    legenda = (
        "Planta: a placa de cisalhamento (cinza) empurra o concreto até a face do bloco; hachurado, o "
        "traço da superfície de ruptura, que abre 1,5·c_a1 de cada lado. Face: A_Vc até "
        f"h_ef,sl + 1,5·c_a1 (limitada por h_a), sem a área de contato A_ef,sl (o retângulo em branco, "
        f"ACI 318-19 17.11.3.1.1). V = {_n(v / 1e3, 1)} kN; φ·V_cb,sl = {_n(resistente / 1e3, 1)} kN."
    )
    return figura_final(imagem, titulo, legenda)


# ============================================================================================
# Interação tração × cortante (ACI 318-19 17.8)
# ============================================================================================
def figura_da_interacao(r: bp.ResultadoBase) -> ImagemDiagrama | None:
    """O ponto (V/φV_n; N/φN_n) de cada combinação contra a fronteira da ACI 318-19 17.8: até 0,2
    numa delas, a outra vai a 1,0; acima, a soma vai a 1,2."""
    pontos: list[tuple[str, tuple[float, float]]] = []
    if r.casos:
        pontos = [(i.caso.nome, i.resultado.interacao) for i in r.casos if i.resultado.interacao]
    elif r.interacao is not None:
        pontos = [("", r.interacao)]
    if not pontos:
        return None
    imagem = Image.new("RGB", (_LARGURA_PX * ESC, _ALTURA_PX * ESC), _FUNDO)
    d = ImageDraw.Draw(imagem)
    maximo = max(1.3, max(max(p[0], p[1]) for _, p in pontos) * 1.1)
    tela = dg.Tela([(0.0, -maximo), (maximo * 1.55, 0.0)], (70, 30, 870, 500))

    def q(v: float, n: float) -> Ponto:  # V no eixo horizontal, N no vertical (para cima)
        return tela(v, -n)

    fronteira = [q(0, 1.0), q(0.2, 1.0), q(1.0, 0.2), q(1.0, 0), q(0, 0)]
    d.polygon(fronteira, fill="#eef2f7")
    d.line(fronteira[:4], fill=_TRACO, width=3 * ESC)
    for k in range(int(maximo * 10) + 1):  # grade a cada 0,1
        t = k / 10
        cor = "#d1d5db" if k % 5 else "#9ca3af"
        d.line([q(t, 0), q(t, maximo)], fill=cor, width=ESC)
        d.line([q(0, t), q(maximo, t)], fill=cor, width=ESC)
        if k % 2 == 0:
            if k:  # o zero fica só no eixo vertical, para não sobrepor
                _texto(d, dg.mais(q(t, 0), (0, 1), 6 * ESC), _n(t, 1), "mt")
            _texto(d, dg.mais(q(0, t), (-1, 0), 6 * ESC), _n(t, 1), "rm")
    _texto(d, dg.mais(q(maximo, 0), (0, 1), 26 * ESC), "V/φV_n", "rt", negrito=True)
    _texto(d, dg.mais(q(0, maximo), (1, 0), 8 * ESC), "N/φN_n", "lm", negrito=True)
    _texto(d, q(0.62, 0.62), "N + V ≤ 1,2", "lb")
    for nome, (n, v) in pontos:
        c = q(v, n)
        dentro = (
            (n <= 0.2 and v <= 1.0)
            or (v <= 0.2 and n <= 1.0)
            or (n + v <= 1.2 and n <= 1 and v <= 1)
        )
        raio = 6 * ESC
        d.ellipse([c[0] - raio, c[1] - raio, c[0] + raio, c[1] + raio], fill=_TRACO if dentro else _FUNDO, outline=_TRACO, width=2 * ESC)  # fmt: skip
        if nome:
            _texto(d, dg.mais(c, (1, -1), 10 * ESC), nome, "lb")
    pior = max(pontos, key=lambda par: par[1][0] + par[1][1])
    titulo = "Interação tração × cortante nos chumbadores (ACI 318-19 17.8)"
    legenda = (
        "Cada ponto é uma combinação: N/φN_n e V/φV_n pelo modo que governa cada uma (aço ou "
        "concreto). Dentro da área sombreada, atende: até 0,2 numa delas, a outra vai a 1,0 "
        "(17.8.1 e 17.8.2); acima, N/φN_n + V/φV_n ≤ 1,2 (17.8.3). Ponto vazio: não atende. "
        f"Mais exigente: {pior[0] or 'a combinação calculada'}, N/φN_n = {_n(pior[1][0], 2)} e "
        f"V/φV_n = {_n(pior[1][1], 2)}."
    )
    return figura_final(imagem, titulo, legenda)


# ============================================================================================
# Placa flexível (elementos finitos): o mapa da pressão no concreto
# ============================================================================================
def figura_da_placa_flexivel(r: bp.ResultadoBase, flex: Any) -> ImagemDiagrama:
    """A planta da placa deformável: a pressão no concreto em tons (mais escuro, mais pressão), o
    perfil, os chumbadores com a tração de cada um (placa flexível e, entre parênteses, rígida)."""
    g = r.geometria
    xs, ys, pressoes = flex.xs, flex.ys, flex.pressoes
    pico = max(flex.pressao_maxima, 1e-9)
    margem = 0.12 * max(g.lx, g.ly)
    imagem = Image.new("RGB", (_LARGURA_PX * ESC, _ALTURA_PX * ESC), _FUNDO)
    d = ImageDraw.Draw(imagem)
    tela = dg.Tela([(-g.lx / 2 - margem, -g.ly / 2 - margem), (g.lx / 2 + margem, g.ly / 2 + margem)], (30, 40, 700, 520))  # fmt: skip

    def tom(p: float) -> str:
        f = max(0.0, min(1.0, p / pico))
        claro, escuro = (255, 255, 255), (30, 64, 175)
        r_, g_, b_ = (round(c + (s - c) * f) for c, s in zip(claro, escuro, strict=True))
        return f"#{r_:02x}{g_:02x}{b_:02x}"

    for j in range(len(ys) - 1):
        for i in range(len(xs) - 1):
            media = (
                pressoes[j][i] + pressoes[j][i + 1] + pressoes[j + 1][i] + pressoes[j + 1][i + 1]
            ) / 4
            if media <= 0:
                continue
            d.polygon(_retangulo(tela, xs[i], ys[j], xs[i + 1], ys[j + 1]), fill=tom(media))
    d.polygon(
        _retangulo(tela, -g.lx / 2, -g.ly / 2, g.lx / 2, g.ly / 2), outline=_TRACO, width=2 * ESC
    )
    d.polygon([tela(x, -y) for x, y in bp.contorno_do_perfil(g)], outline=_TRACO, width=2 * ESC)
    for k, ((x, y), f_flex, f_rig) in enumerate(
        zip(g.posicoes, flex.forcas_nos_chumbadores, r.forcas_nos_chumbadores, strict=True), 1
    ):
        _chumbador(d, tela, x, y, r.linha.d_b / 2, f_flex > 0)
        direcao = (1 if x >= 0 else -1, -1 if y >= 0 else 1)
        texto = f"{k}: {_n(f_flex / 1e3, 1)} ({_n(f_rig / 1e3, 1)}) kN"
        _texto(d, dg.mais(tela(x, -y), direcao, 22 * ESC), texto, "mm")
    # a escala de tons
    for k in range(11):
        y0 = (120 + 30 * k) * ESC
        d.rectangle(
            [740 * ESC, y0, 770 * ESC, y0 + 30 * ESC], fill=tom(pico * (10 - k) / 10), outline=_COTA
        )
        _texto(d, (778 * ESC, y0 + 15 * ESC), f"{_n(pico * (10 - k) / 10, 2)} MPa", "lm")
    _texto(d, (760 * ESC, 100 * ESC), "Pressão", "mm", negrito=True)
    titulo = "Placa flexível (elementos finitos): pressão no concreto e tração nos chumbadores"
    legenda = (
        f"Planta: a pressão no concreto da placa deformável (t_p = {_n(r.entrada.t_placa_mm, 1)} mm, "
        f"{flex.elementos} elementos), mais escura onde é maior (máxima {_n(flex.pressao_maxima, 2)} "
        "MPa); em cada chumbador, a tração na placa flexível e, entre parênteses, na placa rígida da "
        "norma. Molas do concreto e dos chumbadores pela EN 1993-1-8 (Tabela 6.11): é uma comparação, "
        "a verificação da base continua a da placa rígida."
    )
    return figura_final(imagem, titulo, legenda)


# ============================================================================================
# As figuras de cada verificação (para o memorial separado)
# ============================================================================================
def figuras_das_contas(r: bp.ResultadoBase) -> dict[str, list[ImagemDiagrama]]:
    """As figuras de apoio, pelo nome da verificação ao lado da qual entram.

    Numa envoltória, cada figura é a da combinação que governa a verificação dela (o nome entre
    colchetes no começo da fórmula), e o título diz qual.
    """
    from core.memorial_trecho import separar_combinacao

    por_nome = {v.nome: v for v in r.verificacoes}
    casos = {item.caso.nome: item.resultado for item in r.casos}

    def resultado_de(nome: str) -> tuple[bp.ResultadoBase, str]:
        v = por_nome.get(nome)
        combinacao = separar_combinacao(v.formula)[0] if v is not None else ""
        if combinacao in casos:
            return casos[combinacao], combinacao
        return r, r.combinacao_governante

    saida: dict[str, list[ImagemDiagrama]] = {}

    def anexar(nome: str, figura: ImagemDiagrama | None) -> None:
        if figura is not None and figura.png:
            saida.setdefault(nome, []).append(figura)

    nomes_da_pressao = (
        "Concreto: pressão de contato σ_c,Sd ≤ σ_c,Rd",
        "Concreto: pressão de contato",
        "Placa de base: espessura t_p ≥ t_p,min",
    )
    nome = next((n for n in nomes_da_pressao if n in por_nome), "")
    if nome and resultado_de(nome)[0].equilibrio_valido:
        anexar(nome, figura_das_pressoes(*resultado_de(nome)))
    placa = "Placa de base: espessura t_p ≥ t_p,min"
    if placa in por_nome:
        resultado, combinacao = resultado_de(placa)
        if not bp.aberturas_a_45_graus(resultado.geometria, resultado.forcas_nos_chumbadores):
            # a placa governada pela compressão: a figura a 45° vem da combinação mais tracionada
            if r.casos:
                item = max(r.casos, key=lambda i: i.resultado.f_t_sd)
                resultado, combinacao = item.resultado, item.caso.nome
        if resultado.equilibrio_valido:
            anexar(placa, figura_da_tracao_a_45(resultado, combinacao))
    for nome_cone in (bp.LINHA_DO_CONE, "Cone de concreto: armadura de ancoragem no bloco"):
        if (
            nome_cone in por_nome
            and resultado_de(nome_cone)[0].equilibrio_valido
            and por_nome[nome_cone].status != "ALERTA"
        ):
            anexar(nome_cone, figura_do_cone(*resultado_de(nome_cone)))
    # as superfícies de ruptura do concreto pela cortante e a interação da 17.8
    for nome_ruptura, desenhar in (
        (bp.LINHA_RUPTURA_DA_BORDA, figura_da_ruptura_da_borda),
        (bp.LINHA_FRENTE_DA_PLACA, figura_da_frente_da_placa),
    ):
        if nome_ruptura in por_nome and por_nome[nome_ruptura].solicitante is not None:
            anexar(nome_ruptura, desenhar(*resultado_de(nome_ruptura)))
    if bp.LINHA_INTERACAO in por_nome and por_nome[bp.LINHA_INTERACAO].status != "ALERTA":
        anexar(bp.LINHA_INTERACAO, figura_da_interacao(r))
    return saida
