"""Barra parafusada na chapa de nó: a cantoneira (simples ou dupla) ou a chapa do contraventamento
ligada por uma linha de parafusos, como as diagonais e os montantes das plataformas e escadas.

O par parafusado da "barra soldada na chapa de nó" (:mod:`core.ligacoes_soldadas`). Verifica, pela
ABNT NBR 8800 (2008 ou 2025, com os coeficientes de cada versão em :mod:`core.bolted_connection`):

* **parafusos** — corte (um plano na cantoneira simples, dois na dupla com a chapa de nó entre as
  duas) e pressão de contato com rasgamento na barra e na chapa de nó, furo a furo (6.3.3.2 e
  6.3.3.3);
* **barra** — escoamento da seção bruta e ruptura da seção líquida efetiva, A_e = C_t·A_n com
  C_t = 1 − e_c/ℓ_c (5.2.2 e 5.2.5 c), e colapso por rasgamento até a borda livre da aba (6.5.6);
* **chapa de nó** — tração na seção de Whitmore (escoamento e ruptura, 6.5.3) e compressão na
  seção de Whitmore com K·L/r da chapa (6.5.4 e item 5.3); o rasgamento da chapa numa linha só
  de parafusos é o do contato (6.3.3.3);
* **disposições** — espaçamento e distâncias às bordas (6.3.9 a 6.3.12), pelo
  :func:`core.bolted_connection.disposicoes_construtivas`, e a força mínima de 45 kN (6.1.5.2).

O comprimento de flambagem e a esbeltez da própria barra ficam com a verificação das barras.
Unidades: mm, MPa, kN. Sem Streamlit.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from core import bolted_connection as bc
from core import cantoneiras as ct
from core import cena_3d as c3
from core import nbr8800 as nb
from core import soldas as sd
from core.beam_charts import ImagemDiagrama
from core.verificacao import Verificacao

BARRA_PARAFUSADA = "barra_parafusada"
PECA_CANTONEIRA = "cantoneira"
PECA_CHAPA = "chapa"
PECAS = {PECA_CANTONEIRA: "Cantoneira", PECA_CHAPA: "Chapa (barra chata)"}
NORMAS = {sd.NBR_2025: "NBR8800_2024", sd.NBR_2008: "NBR8800_2008"}
TAN_30 = math.tan(math.radians(30.0))
FORCA_MINIMA_KN = 45.0  # NBR 8800 6.1.5.2


class LigacaoInvalida(ValueError):
    """Dado que a verificação não aceita; a mensagem diz o que corrigir."""


@dataclass(frozen=True)
class EntradaBarraParafusada:
    norma: str = sd.NBR_2025
    peca: str = PECA_CANTONEIRA
    cantoneira: str = 'L 2 1/2" × 1/4"'
    largura_mm: float = 63.5  # chapa: largura
    t_peca_mm: float = 6.35  # chapa: espessura
    aco_peca: str = "ASTM A36"
    duas_pecas: bool = False  # cantoneira dupla: uma de cada lado da chapa de nó
    t_no_mm: float = 8.0
    aco_no: str = "ASTM A36"
    largura_no_mm: float = 0.0  # da chapa de nó na seção de Whitmore (0: não limita)
    parafuso: str = '5/8"'
    grau: str = "A325"
    rosca_no_plano: bool = True
    furo_de_broca: bool = False
    n_parafusos: int = 2  # na linha, na direção da força
    passo_mm: float = 60.0
    borda_barra_mm: float = 30.0  # do último furo à ponta da barra
    borda_no_mm: float = 35.0  # do primeiro furo à borda da chapa de nó, na direção da força
    gabarito_mm: float = 35.0  # da linha de furos ao dorso da cantoneira (ou à borda da chapa)
    n_t_sd_kN: float = 30.0
    n_c_sd_kN: float = 20.0
    k_no: float = 1.2
    l_livre_no_mm: float = 100.0
    minimo_45kN: bool = True
    theta_graus: float = 45.0  # só para o desenho


@dataclass(frozen=True)
class _Barra:
    nome: str
    area_mm2: float  # de uma peça
    t: float
    largura: float  # da aba ligada (ou da chapa)
    x_barra: float  # e_c: do plano de contato ao centro geométrico


def _barra(e: EntradaBarraParafusada) -> _Barra:
    if e.peca == PECA_CANTONEIRA:
        c = ct.obter_cantoneira(e.cantoneira)
        return _Barra(c.nome, c.area_mm2, c.t_mm, c.b_mm, c.x_barra_mm)
    return _Barra(
        f"chapa {e.largura_mm:g} × {e.t_peca_mm:g} mm",
        e.largura_mm * e.t_peca_mm,
        e.t_peca_mm,
        e.largura_mm,
        e.t_peca_mm / 2,
    )


def _n(valor: float, casas: int = 2) -> str:
    return f"{valor:.{casas}f}".replace(".", ",")


def validar(e: EntradaBarraParafusada) -> None:
    if e.norma not in NORMAS:
        raise LigacaoInvalida("Escolha a ABNT NBR 8800:2008 ou a 2025.")
    if e.peca == PECA_CANTONEIRA:
        try:
            ct.obter_cantoneira(e.cantoneira)
        except ValueError as erro:
            raise LigacaoInvalida(str(erro)) from erro
    elif e.largura_mm <= 0 or e.t_peca_mm <= 0:
        raise LigacaoInvalida("Informe a largura e a espessura da chapa.")
    if e.aco_peca not in bc.ACOS or e.aco_no not in bc.ACOS:
        raise LigacaoInvalida("Escolha os aços da barra e da chapa de nó.")
    if e.parafuso not in bc.PARAFUSOS or e.grau not in bc.GRAUS:
        raise LigacaoInvalida("Escolha o parafuso e o grau.")
    if e.n_parafusos < 1:
        raise LigacaoInvalida("A linha precisa de pelo menos um parafuso.")
    if min(e.t_no_mm, e.borda_barra_mm, e.borda_no_mm, e.gabarito_mm) <= 0:
        raise LigacaoInvalida("Informe a chapa de nó, as bordas e o gabarito (positivos).")
    if e.n_parafusos > 1 and e.passo_mm <= 0:
        raise LigacaoInvalida("Informe o passo entre os parafusos.")
    if e.n_t_sd_kN < 0 or e.n_c_sd_kN < 0 or (e.n_t_sd_kN == 0 and e.n_c_sd_kN == 0):
        raise LigacaoInvalida("Informe a tração ou a compressão de cálculo da barra (positivas).")
    barra = _barra(e)
    if e.gabarito_mm >= barra.largura:
        raise LigacaoInvalida("O gabarito precisa caber na aba (menor que a largura da aba).")


def _ref(e: EntradaBarraParafusada, item: str) -> str:
    return sd.ref(e.norma, item)


def forca_de_calculo(e: EntradaBarraParafusada) -> tuple[float, list[Verificacao]]:
    """A maior força da ligação (tração ou compressão), com o mínimo de 45 kN (6.1.5.2)."""
    n = max(e.n_t_sd_kN, e.n_c_sd_kN)
    linhas: list[Verificacao] = []
    if e.minimo_45kN and n < FORCA_MINIMA_KN:
        linhas.append(
            Verificacao(
                "Força mínima da ligação",
                None,
                None,
                "kN",
                _ref(e, "6.1.5.2"),
                f"N_Sd = {_n(n, 1)} kN < 45 kN: a ligação é verificada para 45 kN",
                status="INFO",
            )
        )
        n = FORCA_MINIMA_KN
    return n, linhas


def calcular(e: EntradaBarraParafusada) -> list[Verificacao]:
    """As verificações da ligação, na ordem do memorial (parafusos, barra, chapa de nó, detalhes)."""
    validar(e)
    norma = NORMAS[e.norma]
    barra = _barra(e)
    pecas = 2 if e.duas_pecas and e.peca == PECA_CANTONEIRA else 1
    n_total, linhas = forca_de_calculo(e)
    d_b, _, e_min, *_ = bc.PARAFUSOS[e.parafuso]
    d_h = bc.dimensoes_do_furo(e.parafuso, bc.FURO_PADRAO, norma)[0]
    n = e.n_parafusos
    fy_p, fu_p = bc.ACOS[e.aco_peca]
    fy_n, fu_n = bc.ACOS[e.aco_no]
    planos = pecas  # cantoneira dupla: a chapa de nó entre as duas, dois planos de corte
    # Parafusos: corte e contato, furo a furo (o da ponta com a borda, os internos com o passo).
    fv = bc.resist_corte(d_b, e.grau, norma, e.rosca_no_plano, n_planos=planos)
    linhas.append(
        Verificacao(
            "Parafusos: corte",
            n_total / n,
            fv,
            "kN",
            _ref(e, "6.3.3.2"),
            f"{n} parafuso(s) {e.parafuso} {e.grau}, {planos} plano(s) de corte, rosca "
            f"{'no' if e.rosca_no_plano else 'fora do'} plano; F_v,Rd por parafuso = {_n(fv)} kN",
        )
    )

    def contato(t: float, fu: float, borda: float, lado: str) -> None:
        ext = bc.resist_contato(d_b, t, fu, bc.lf_borda(borda, d_h), norma)
        internos = (
            bc.resist_contato(d_b, t, fu, bc.lf_entre_furos(e.passo_mm, d_h), norma)
            if n > 1
            else 0.0
        )
        resistencia = ext + (n - 1) * internos
        linhas.append(
            Verificacao(
                f"Contato e rasgamento na {lado}",
                n_total,
                resistencia * (pecas if lado != "chapa de nó" else 1),
                "kN",
                _ref(e, "6.3.3.3"),
                f"t = {_n(t)} mm; furo d_h = {_n(d_h, 1)} mm; borda {_n(borda, 0)} mm "
                f"(ℓ_f = {_n(bc.lf_borda(borda, d_h), 1)} mm) e passo {_n(e.passo_mm, 0)} mm; "
                f"min(1,2·ℓ_f·t·f_u; 2,4·d_b·t·f_u)/γ_a2 por furo, somados"
                + (" nas duas cantoneiras" if pecas == 2 and lado != "chapa de nó" else ""),
            )
        )

    contato(barra.t, fu_p, e.borda_barra_mm, "barra")
    contato(e.t_no_mm, fu_n, e.borda_no_mm, "chapa de nó")
    # Barra: seção bruta, seção líquida efetiva e colapso por rasgamento.
    if e.n_t_sd_kN > 0:
        a_n = bc.area_liquida(barra.area_mm2, 1, d_h, barra.t, norma, broca=e.furo_de_broca)
        l_c = (n - 1) * e.passo_mm
        c_t = bc.coef_Ct(barra.x_barra, l_c, norma) if e.peca == PECA_CANTONEIRA else 1.0
        n_t = max(e.n_t_sd_kN, n_total if e.minimo_45kN else 0.0)
        linhas.append(
            Verificacao(
                "Barra: escoamento da seção bruta",
                n_t,
                pecas * barra.area_mm2 * fy_p / 1.10 / 1000,
                "kN",
                _ref(e, "5.2.2 a)"),
                f"A_g·f_y/γ_a1, A_g = {_n(barra.area_mm2, 0)} mm² por peça ({barra.nome})",
            )
        )
        if c_t is None:
            linhas.append(
                Verificacao(
                    "Barra: ruptura da seção líquida efetiva",
                    None,
                    None,
                    "kN",
                    _ref(e, "5.2.5 c)"),
                    "um só parafuso na linha: C_t fica indefinido (ℓ_c = 0); use ao menos dois "
                    "parafusos na direção da força",
                    status="NÃO OK",
                )
            )
        else:
            a_e = c_t * a_n
            linhas.append(
                Verificacao(
                    "Barra: ruptura da seção líquida efetiva",
                    n_t,
                    pecas * a_e * fu_p / 1.35 / 1000,
                    "kN",
                    _ref(e, "5.2.3 e 5.2.5 c)"),
                    f"A_e·f_u/γ_a2, A_n = A_g − (d_h + folga)·t = {_n(a_n, 0)} mm², "
                    + (
                        f"C_t = 1 − e_c/ℓ_c = 1 − {_n(barra.x_barra, 1)}/{_n(l_c, 0)} = {_n(c_t, 3)}"
                        if e.peca == PECA_CANTONEIRA
                        else "C_t = 1,0 (chapa ligada em toda a largura)"
                    )
                    + f", A_e = {_n(a_e, 0)} mm² por peça",
                )
            )
            if e.peca == PECA_CANTONEIRA and c_t < 0.60:
                linhas.append(
                    Verificacao(
                        "Barra: comprimento da ligação para o C_t",
                        None,
                        None,
                        "-",
                        _ref(e, "5.2.5 c)"),
                        f"C_t = {_n(c_t, 3)} < 0,60: ligação curta para a cantoneira; aumente o "
                        "passo ou o número de parafusos e confira o limite inferior de C_t na norma",
                        status="ALERTA",
                    )
                )
        # Colapso por rasgamento da barra: cisalhamento ao longo da linha até a ponta, tração da
        # linha até a borda livre da aba (o lado oposto ao dorso).
        borda_livre = barra.largura - e.gabarito_mm
        a_gv, a_nv, a_nt = bc.areas_bloco_central(
            e.borda_barra_mm, e.passo_mm, 2 * borda_livre, 2, n, barra.t, d_h, norma,
            broca=e.furo_de_broca,
        )  # fmt: skip
        # areas_bloco_central conta dois planos de cisalhamento; aqui há um só (até a ponta).
        linhas.append(
            Verificacao(
                "Barra: colapso por rasgamento",
                n_t,
                pecas
                * bc.resist_colapso_rasgamento(a_gv / 2, a_nv / 2, a_nt / 2, fy_p, fu_p, norma),
                "kN",
                _ref(e, "6.5.6"),
                f"um plano de cisalhamento ao longo da linha (A_gv = {_n(a_gv / 2, 0)} mm², "
                f"A_nv = {_n(a_nv / 2, 0)} mm²) e a tração até a borda livre "
                f"(A_nt = {_n(a_nt / 2, 0)} mm²), C_ts = 1,0",
            )
        )
    linhas += _chapa_de_no(e, barra, n_total, d_h, norma)
    linhas += bc.disposicoes_construtivas(
        d_b, d_h, e_min, min(barra.t, e.t_no_mm), min(e.borda_barra_mm, e.borda_no_mm),
        e.passo_mm if n > 1 else 0.0, protendido=False,
    )  # fmt: skip
    return linhas


def largura_de_whitmore(e: EntradaBarraParafusada) -> tuple[float, float]:
    """(bruta, adotada) da seção de Whitmore: 30° de cada lado a partir do primeiro parafuso até
    o último, limitada à largura da chapa quando informada."""
    bruta = 2 * (e.n_parafusos - 1) * e.passo_mm * TAN_30
    if e.n_parafusos == 1:
        bruta = 0.0
    adotada = min(bruta, e.largura_no_mm) if e.largura_no_mm > 0 else bruta
    return bruta, adotada


def _chapa_de_no(
    e: EntradaBarraParafusada, barra: _Barra, n_total: float, d_h: float, norma: str
) -> list[Verificacao]:
    fy, fu = bc.ACOS[e.aco_no]
    t = e.t_no_mm
    bruta, bw = largura_de_whitmore(e)
    linhas: list[Verificacao] = []
    texto_w = (
        f"seção de Whitmore b_W = 2·(n − 1)·s·tg 30° = {_n(bruta, 1)} mm"
        + (f", limitada à largura da chapa {_n(bw, 1)} mm" if bw < bruta else "")
        + f", t = {_n(t, 2)} mm"
    )
    if bw <= 0:
        linhas.append(
            Verificacao(
                "Chapa de nó: seção de Whitmore",
                None,
                None,
                "-",
                _ref(e, "6.5.3"),
                "um só parafuso: a força passa por um furo e a seção de Whitmore não se forma; "
                "verifique a chapa como barra e use ao menos dois parafusos",
                status="ALERTA",
            )
        )
        return linhas
    folga = bc.folga_do_furo(norma, e.furo_de_broca)
    area = bw * t
    area_liquida = max((bw - (d_h + folga)) * t, 0.0)
    if e.n_t_sd_kN > 0:
        linhas.append(
            Verificacao(
                "Chapa de nó: tração na seção de Whitmore (escoamento)",
                n_total,
                area * fy / 1.10 / 1000,
                "kN",
                _ref(e, "6.5.3 a)"),
                f"A_g·f_y/γ_a1; {texto_w}",
            )
        )
        linhas.append(
            Verificacao(
                "Chapa de nó: tração na seção de Whitmore (ruptura)",
                n_total,
                area_liquida * fu / 1.35 / 1000,
                "kN",
                _ref(e, "6.5.3 b)"),
                f"A_n·f_u/γ_a2 com o furo do último parafuso na seção, A_n = "
                f"(b_W − d_h − folga)·t = {_n(area_liquida, 0)} mm²; {texto_w}",
            )
        )
        # Numa linha só de parafusos o bloco da chapa de nó não tem plano de tração: o
        # rasgamento entre os furos e até a borda já está no contato (6.3.3.3).
    if e.n_c_sd_kN > 0:
        n_c = max(e.n_c_sd_kN, FORCA_MINIMA_KN if e.minimo_45kN else 0.0)
        raio = t / math.sqrt(12)
        esbeltez = e.k_no * e.l_livre_no_mm / raio
        if esbeltez <= 25:
            resistencia = area * fy / 1.10 / 1000
            texto = f"K·L/r = {_n(esbeltez, 1)} ≤ 25: A_g·f_y/γ_a1 (6.5.4 a)"
            item = "6.5.4 a)"
        else:
            lambda_0 = esbeltez / math.pi * math.sqrt(fy / sd.E_ACO)
            chi = nb.fator_chi(lambda_0)
            resistencia = chi * area * fy / 1.10 / 1000
            texto = (
                f"K·L/r = {_n(esbeltez, 1)} > 25: χ·A_g·f_y/γ_a1 pelo item 5.3, "
                f"λ₀ = {_n(lambda_0, 3)}, χ = {_n(chi, 3)}"
            )
            item = "6.5.4 b) e item 5.3"
        linhas.append(
            Verificacao(
                "Chapa de nó: compressão na seção de Whitmore",
                n_c,
                resistencia,
                "kN",
                _ref(e, item),
                f"{texto}; K = {_n(e.k_no, 2)}, L = {_n(e.l_livre_no_mm, 0)} mm, r = t/√12; "
                f"{texto_w}",
            )
        )
    return linhas


# ---------------------------------------------------------------------------------------------
# Desenho (o mesmo na página e no memorial)
# ---------------------------------------------------------------------------------------------
LARGURA_DESENHO, ALTURA_DESENHO = 900.0, 560.0
_COR_CHAPA = "#f2d17a"
_COR_CONTORNO_CHAPA = "#8a6d1a"
_COR_BARRA = "#cfd6de"
_COR_DORSO = "#7b8794"
_COR_PARAFUSO = "#2b2f36"
_COR_WHITMORE = "#1d4ed8"
_COR_FORCA = "#b45309"
_COR_COTA = "#475569"
_COR_APOIO = "#e2e8f0"
_COR_SOLDA = "#b91c1c"


def _envoltoria(pontos: list[tuple[float, float]]) -> list[tuple[float, float]]:
    pts = sorted(set(pontos))
    if len(pts) <= 2:
        return pts

    def giro(o: tuple[float, float], a: tuple[float, float], b: tuple[float, float]) -> float:
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    baixo: list[tuple[float, float]] = []
    for q in pts:
        while len(baixo) >= 2 and giro(baixo[-2], baixo[-1], q) <= 0:
            baixo.pop()
        baixo.append(q)
    cima: list[tuple[float, float]] = []
    for q in reversed(pts):
        while len(cima) >= 2 and giro(cima[-2], cima[-1], q) <= 0:
            cima.pop()
        cima.append(q)
    return baixo[:-1] + cima[:-1]


Item = c3.Poligono2D | c3.Linha2D | c3.Seta2D | c3.Etiqueta2D


def desenho(e: EntradaBarraParafusada) -> c3.Desenho2D:
    """A barra sobre a chapa de nó, o apoio à esquerda (vertical), a linha de parafusos no
    gabarito, a seção de Whitmore, as cotas (pontas, passo e gabarito) e o quadro dos dados."""
    barra = _barra(e)
    norma = NORMAS.get(e.norma, "NBR8800_2024")
    d_b = bc.PARAFUSOS[e.parafuso][0]
    n = max(e.n_parafusos, 1)
    theta = math.radians(min(max(e.theta_graus, 20.0), 90.0))
    u = (math.sin(theta), -math.cos(theta))  # eixo da barra: para baixo e para a direita
    v = (math.cos(theta), math.sin(theta))
    # Na direção v: a linha de parafusos em 0, o dorso em +g e a borda livre em g − b.
    v_dorso, v_borda = e.gabarito_mm, e.gabarito_mm - barra.largura
    d0 = (20.0 + max(abs(v_dorso), abs(v_borda)) * math.cos(theta)) / math.sin(theta)

    def p(uu: float, vv: float) -> tuple[float, float]:
        return (uu * u[0] + vv * v[0], uu * u[1] + vv * v[1])

    furos = [d0 + e.borda_barra_mm + k * e.passo_mm for k in range(n)]
    u_borda_no = furos[-1] + e.borda_no_mm
    u_fim = u_borda_no + max(160.0, 1.2 * (furos[-1] - furos[0] + 60.0))
    _, bw = largura_de_whitmore(e)
    margem = 18.0
    pontos_chapa = [
        p(u_borda_no, v_dorso + margem),
        p(u_borda_no, v_borda - margem),
        p(furos[0], bw / 2 + margem),
        p(furos[0], -bw / 2 - margem),
        p(d0 - 10, v_dorso + margem),
        p(d0 - 10, v_borda - margem),
    ]
    pontos_chapa += [(0.0, y) for _, y in pontos_chapa]
    chapa = _envoltoria(pontos_chapa)
    ys = [y for _, y in chapa] + [p(u_fim, 0)[1]]
    xs = [x for x, _ in chapa] + [p(u_fim, v_dorso)[0], p(u_fim, v_borda)[0]]
    apoio_esp = max(12.0, 0.03 * (max(ys) - min(ys)))
    xmin, xmax = -apoio_esp - 70, max(xs) + 60
    ymin, ymax = min(ys) - 60, max(ys) + 40
    esquerda, direita, topo, base = 30.0, 300.0, 50.0, 30.0
    escala = min(
        (LARGURA_DESENHO - esquerda - direita) / (xmax - xmin),
        (ALTURA_DESENHO - topo - base) / (ymax - ymin),
    )

    def t(q: tuple[float, float]) -> tuple[float, float]:
        return (esquerda + (q[0] - xmin) * escala, topo + (ymax - q[1]) * escala)

    itens: list[Item] = []
    y0, y1 = min(y for _, y in chapa) - 30, max(y for _, y in chapa) + 30
    itens.append(
        c3.Poligono2D(
            (t((-apoio_esp, y0)), t((0, y0)), t((0, y1)), t((-apoio_esp, y1))),
            _COR_APOIO,
            "#475569",
            1.5,
        )
    )
    xa_, ya_ = t((-apoio_esp / 2, y1))
    itens.append(c3.Etiqueta2D(xa_, ya_ - 12, "apoio", "#475569", 11.0, fundo=False))
    itens.append(c3.Poligono2D(tuple(t(q) for q in chapa), _COR_CHAPA, _COR_CONTORNO_CHAPA, 1.8))
    ys_chapa = [y for x, y in chapa if abs(x) < 1e-6]
    if len(ys_chapa) >= 2:
        itens.append(c3.Linha2D(t((0, min(ys_chapa))), t((0, max(ys_chapa))), _COR_SOLDA, 4.0))
    contorno = [
        p(d0, v_dorso),
        p(u_fim, v_dorso),
        p(u_fim - 12, (v_dorso + v_borda) / 2),
        p(u_fim, v_borda),
        p(d0, v_borda),
    ]
    itens.append(c3.Poligono2D(tuple(t(q) for q in contorno), _COR_BARRA, "#1f2328", 1.4))
    if e.peca == PECA_CANTONEIRA:
        itens.append(c3.Linha2D(t(p(d0, v_dorso)), t(p(u_fim, v_dorso)), _COR_DORSO, 5.0))
    eixo = v_dorso - barra.x_barra if e.peca == PECA_CANTONEIRA else (v_dorso + v_borda) / 2
    itens.append(
        c3.Linha2D(t(p(d0 - 30, eixo)), t(p(u_fim + 30, eixo)), "#64748b", 1.0, "10 4 2 4")
    )
    itens.append(c3.Seta2D(t(p(u_fim + 20, eixo)), t(p(u_fim + 110, eixo)), _COR_FORCA, 2.6, 12.0))
    forca = []
    if e.n_t_sd_kN > 0:
        forca.append(f"N_t = {_n(e.n_t_sd_kN, 1)} kN")
    if e.n_c_sd_kN > 0:
        forca.append(f"N_c = {_n(e.n_c_sd_kN, 1)} kN")
    xf, yf = t(p(u_fim + 110, eixo))
    itens.append(
        c3.Etiqueta2D(xf - 4, yf + 16, " · ".join(forca), _COR_FORCA, 11.0, "bold", False, "end")
    )
    if bw > 0:
        for lado in (-1.0, 1.0):
            itens.append(
                c3.Linha2D(
                    t(p(furos[-1], 0)), t(p(furos[0], lado * bw / 2)), _COR_WHITMORE, 1.6, "6 4"
                )
            )
        itens.append(
            c3.Linha2D(t(p(furos[0], -bw / 2)), t(p(furos[0], bw / 2)), _COR_WHITMORE, 2.4)
        )
    raio = max(3.0, d_b / 2 * escala)
    for uu in furos:
        itens.append(
            c3.circulo(
                t(p(uu, 0)), raio, preenchimento=_COR_PARAFUSO, contorno=_COR_PARAFUSO, lados=20
            )
        )
    giro_texto = math.degrees(math.atan2(-u[1], u[0]))  # o texto acompanha a barra
    v_cota = v_borda - margem - 26

    def cota(a: float, b: float, texto: str) -> None:
        itens.append(c3.Linha2D(t(p(a, v_cota)), t(p(b, v_cota)), _COR_COTA, 1.0))
        for q in (a, b):
            itens.append(c3.Linha2D(t(p(q, v_cota - 5)), t(p(q, v_cota + 5)), _COR_COTA, 1.0))
        meio = t(p((a + b) / 2, v_cota - 12))
        itens.append(
            c3.Etiqueta2D(
                meio[0], meio[1], texto, _COR_COTA, 10.0, "normal", True, "middle", giro_texto
            )  # fmt: skip
        )

    cota(d0, furos[0], _n(e.borda_barra_mm, 0))
    if n > 1:
        cota(furos[0], furos[-1], f"{n - 1} × {_n(e.passo_mm, 0)}")
    cota(furos[-1], u_borda_no, _n(e.borda_no_mm, 0))
    u_g = u_borda_no + 40
    itens.append(c3.Linha2D(t(p(u_g, 0)), t(p(u_g, v_dorso)), _COR_COTA, 1.0))
    for vv in (0.0, v_dorso):
        itens.append(c3.Linha2D(t(p(u_g - 5, vv)), t(p(u_g + 5, vv)), _COR_COTA, 1.0))
    gx, gy = t(p(u_g + 18, v_dorso / 2))
    itens.append(c3.Etiqueta2D(gx, gy, f"g = {_n(e.gabarito_mm, 0)}", _COR_COTA, 10.0))
    xa, ya = t((0, 0))
    itens.append(
        c3.Etiqueta2D(
            xa - apoio_esp * escala - 8,
            ya,
            f"θ = {_n(math.degrees(theta), 0)}°",
            "#334155",
            10.0,
            "normal",
            False,
            "end",
        )  # fmt: skip
    )
    pecas = "2 × " if e.duas_pecas and e.peca == PECA_CANTONEIRA else ""
    furo = bc.dimensoes_do_furo(e.parafuso, bc.FURO_PADRAO, norma)[0]
    quadro = [
        ("Dados da ligação", True),
        (f"{pecas}{barra.nome} ({e.aco_peca})", False),
        (f"{n} parafuso(s) {e.parafuso} {e.grau}", False),
        (f"furo {_n(furo, 1)} mm; passo {_n(e.passo_mm, 0)} mm", False),
        (f"chapa de nó t = {_n(e.t_no_mm, 1)} mm ({e.aco_no})", False),
        (f"Whitmore b_W = {_n(bw, 0)} mm" if bw > 0 else "Whitmore: um só parafuso", False),
        (" · ".join(forca), False),
    ]
    xq, yq = LARGURA_DESENHO - direita + 24, topo + 6
    for texto, negrito in quadro:
        itens.append(
            c3.Etiqueta2D(
                xq,
                yq,
                texto,
                "#1f2328",
                11.5 if negrito else 11.0,
                "bold" if negrito else "normal",
                False,
                "start",
            )  # fmt: skip
        )
        yq += 20
    yq += 8
    legendas = [
        (_COR_WHITMORE, "6 4", "seção de Whitmore (30°)"),
        (_COR_SOLDA, "", "solda da chapa de nó no apoio"),
    ]
    if e.peca == PECA_CANTONEIRA:
        legendas.append((_COR_DORSO, "", "dorso da cantoneira"))
    for cor, tracejado, texto in legendas:
        itens.append(c3.Linha2D((xq, yq), (xq + 24, yq), cor, 3.0, tracejado))
        itens.append(c3.Etiqueta2D(xq + 30, yq, texto, "#334155", 10.5, "normal", False, "start"))
        yq += 18
    itens.append(
        c3.Etiqueta2D(
            16,
            22,
            "Barra parafusada na chapa de nó (em escala, cotas em mm)",
            "#1f2328",
            14.0,
            "bold",
            False,
            "start",
        )  # fmt: skip
    )
    return c3.Desenho2D(LARGURA_DESENHO, ALTURA_DESENHO, tuple(itens))


def figura(e: EntradaBarraParafusada) -> ImagemDiagrama:
    """O desenho em PNG, para o memorial (a página mostra o mesmo desenho em SVG)."""
    from core import cena_3d_png

    d = desenho(e)
    return ImagemDiagrama(
        "Barra parafusada na chapa de nó",
        "Barra parafusada na chapa de nó em escala: parafusos, pontas, passo, gabarito, seção de "
        "Whitmore e a força de cálculo.",
        cena_3d_png.png_da_cena(d, escala=2.0),
        round(d.largura * 2),
        round(d.altura * 2),
    )
