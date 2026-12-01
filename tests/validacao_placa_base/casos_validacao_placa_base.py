"""Casos da validação independente da placa de base (homologação do motor).

Cada caso calcula o valor esperado **à mão**, pelas fórmulas da norma escritas aqui de novo, sem
usar as funções do motor para gerar o esperado, e compara com o que o motor
(:mod:`core.base_de_pilar`) devolve. Os casos seguem a auditoria de 01/12/2026: compressão
centrada, compressão excêntrica, tração pura, torção, transições de contato, flexão biaxial,
inversão de sinais, simetria, bordas, grupo, graute, folga do furo, placa de cisalhamento,
químico, perfil U, esforços muito pequenos e base sem equilíbrio, mais a conversão das fórmulas
da ACI 318-19 de in-lb para N e mm, o efeito alavanca, a interação 17.8 e o memorial.

Tolerâncias (critério interno, não da norma):

* conta fechada com as mesmas entradas: 1e-5 relativo (0,001 %);
* equilíbrio: 1e-4 relativo, com folga absoluta para os valores perto de zero;
* integração numérica feita aqui (malha): 1e-3 relativo;
* coeficiente da ACI 318M (SI) contra o original em in-lb: 1 % (o arredondamento da norma).

O mesmo módulo alimenta os testes (:mod:`test_validacao_placa_base`) e o relatório de
homologação (``scripts/relatorio_validacao_placa_base.py``, que escreve
``docs/validacao_placa_base.md``).
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass, replace

from core import base_de_pilar as bp

# --------------------------------------------------------------------------- tolerâncias
FECHADA = 1e-5
EQUILIBRIO = 1e-4
INTEGRACAO = 1e-3
NORMA_ARREDONDADA = 1e-2
#: Os coeficientes SI da ACI 318M-19 (7, 3,7 e 13) são os in-lb (17, 9 e 160) arredondados para
#: baixo: até 2,1 % menores que a conversão exata — a favor da segurança. O critério aceita até
#: 2,5 % e exige, à parte, que o SI nunca passe da conversão.
COEFICIENTE_SI = 2.5e-2

# --------------------------------------------------------------------------- unidades (ACI in-lb)
POL = 25.4  # mm
LBF = 4.4482216152605  # N
PSI = 6.894757293168e-3  # MPa


@dataclass(frozen=True)
class Comparacao:
    """Uma grandeza: o esperado (à mão), o obtido (motor) e a tolerância."""

    grandeza: str
    esperado: float
    obtido: float
    unidade: str = ""
    tol_rel: float = FECHADA
    tol_abs: float = 1e-9
    referencia: str = ""

    @property
    def desvio(self) -> float:
        return self.obtido - self.esperado

    @property
    def desvio_relativo(self) -> float | None:
        return None if abs(self.esperado) < 1e-12 else self.desvio / abs(self.esperado)

    @property
    def tolerancia(self) -> float:
        return max(self.tol_abs, self.tol_rel * abs(self.esperado))

    @property
    def passa(self) -> bool:
        return math.isfinite(self.obtido) and abs(self.desvio) <= self.tolerancia


@dataclass(frozen=True)
class Caso:
    numero: str
    titulo: str
    metodo: str
    entradas: str
    comparacoes: tuple[Comparacao, ...]


def condicao(nome: str, verdade: bool, referencia: str = "") -> Comparacao:
    """Uma condição (sim/não) como comparação: esperado 1, obtido 1 ou 0."""
    return Comparacao(nome, 1.0, 1.0 if verdade else 0.0, "", 0.0, 0.0, referencia)


# --------------------------------------------------------------------------- dados à mão
#: A base de referência dos casos: placa 600 × 400 mm, chumbadores a x = ±240 mm e y = ±100 mm
#: (a = 240 e a₂ = 200 informados: as posições não dependem das fórmulas de geometria).
BASE = replace(bp.EntradaBase(), lx_mm=600.0, ly_mm=400.0, a_mm=240.0, a2_mm=200.0)
LX, LY = 600.0, 400.0
POSICOES = ((-240.0, -100.0), (-240.0, 100.0), (240.0, -100.0), (240.0, 100.0))
D_B = 25.4  # Ø 1" nominal
D_B_TABELA = 25.0  # o d_b da Tabela 18 para Ø 1"
FCK = 25.0
GAMA_C = 1.4
E_N = 60.0  # Tabela 18, Ø 1"
H1 = 465.0  # Tabela 18, Ø 1"


def area_resistente_asme(d_pol: float, fios_por_pol: float) -> float:
    """A_se da rosca (ASME B1.1, R17.7.1.2 da ACI 318-19): π/4·(d − 0,9743/n_t)², em mm²."""
    return math.pi / 4 * (d_pol - 0.9743 / fios_por_pol) ** 2 * POL**2


A_SE_1 = area_resistente_asme(1.0, 8.0)  # 1" UNC, 8 fios por polegada


def sigma_c_rd(fck: float = FCK, razao: float = 1.0) -> float:
    """NBR 8800 6.6.5: 0,85·f_ck/γ_c·√(A₂/A₁) ≤ 1,7·f_ck/γ_c."""
    return min(0.85 * fck / GAMA_C * math.sqrt(razao), 1.7 * fck / GAMA_C)


def _linha(r: bp.ResultadoBase, inicio: str) -> bp.Verificacao:
    return next(v for v in r.verificacoes if v.nome.startswith(inicio))


def _forca(r: bp.ResultadoBase, ponto: tuple[float, float]) -> float:
    return dict(zip(r.geometria.posicoes, r.forcas_nos_chumbadores, strict=True))[ponto]


# --------------------------------------------------------------------------- integração própria
def integrar_pressao(
    plano: tuple[float, float, float], lx: float, ly: float, n: int = 600
) -> tuple[float, float, float]:
    """(C, M, M_y) da pressão p = máx(0; w0 + ax·x + ay·y) numa malha n × n da placa (N, N·mm).

    Integração independente da do motor (que é exata no polígono): pontos médios de cada célula.
    """
    w0, ax, ay = plano
    dx, dy = lx / n, ly / n
    c = mx = my = 0.0
    for i in range(n):
        x = -lx / 2 + (i + 0.5) * dx
        base = w0 + ax * x
        for j in range(n):
            y = -ly / 2 + (j + 0.5) * dy
            p = base + ay * y
            if p > 0:
                f = p * dx * dy
                c += f
                mx += f * x
                my += f * y
    return c, mx, my


def area_e_centro(poligono: tuple[tuple[float, float], ...]) -> tuple[float, float, float]:
    """Área e centroide de um polígono pela fórmula do laço (independente do motor)."""
    a = cx = cy = 0.0
    for (x1, y1), (x2, y2) in zip(poligono, poligono[1:] + poligono[:1], strict=True):
        cruz = x1 * y2 - x2 * y1
        a += cruz
        cx += (x1 + x2) * cruz
        cy += (y1 + y2) * cruz
    a /= 2
    return abs(a), cx / (6 * a), cy / (6 * a)


# =========================================================================== os casos
def caso_01() -> Caso:
    """Compressão centrada: pressão uniforme N/A, nenhuma tração."""
    r = bp.calcular(replace(BASE, n_sd_kN=300.0, m_sd_kNm=0.0))
    sigma = 300e3 / (LX * LY)
    return Caso(
        "01",
        "Compressão centrada",
        "NBR 8800:2025 6.7.2.2 a): σ = N/(ℓx·ℓy)",
        "N = 300 kN, placa 600 × 400 mm",
        (
            condicao("caso C1", r.caso == "C1", "6.7.1.4"),
            Comparacao("σ_c,Sd", sigma, r.sigma_c_sd or math.nan, "MPa"),
            Comparacao("pressão do plano", sigma, r.plano_pressao[0], "MPa"),
            Comparacao("Σ tração nos chumbadores", 0.0, sum(r.forcas_nos_chumbadores), "N", tol_abs=1e-6),
            Comparacao("sobra de N", 0.0, r.residuos[0], "kN", tol_abs=1e-6),
        ),
    )  # fmt: skip


def caso_02() -> Caso:
    """Compressão excêntrica com contato integral (distribuição elástica): N/A ± M·c/I."""
    n, m = 240e3, 16e6
    r = bp.calcular(
        replace(BASE, n_sd_kN=240.0, m_sd_kNm=16.0, distribuicao=bp.DISTRIBUICAO_ELASTICA)
    )
    inercia = LY * LX**3 / 12
    maximo = n / (LX * LY) + m * (LX / 2) / inercia
    minimo = n / (LX * LY) - m * (LX / 2) / inercia
    w0, ax, ay = r.plano_pressao
    return Caso(
        "02",
        "Compressão excêntrica com contato integral (elástica)",
        "Placa rígida, pressão linear: σ = N/A ± M·c/I (núcleo central e = 66,7 mm < ℓx/6 = 100 mm)",
        "N = 240 kN, M = 16 kN·m, placa 600 × 400 mm",
        (
            Comparacao("σ máximo", maximo, w0 + ax * LX / 2, "MPa"),
            Comparacao("σ mínimo", minimo, w0 - ax * LX / 2, "MPa"),
            Comparacao("inclinação em y", 0.0, ay, "MPa/mm", tol_abs=1e-12),
            Comparacao("Σ tração nos chumbadores", 0.0, sum(r.forcas_nos_chumbadores), "N", tol_abs=1e-6),
        ),
    )  # fmt: skip


def caso_03() -> Caso:
    """Tração pura: N/n em cada chumbador, sem contato."""
    r = bp.calcular(replace(BASE, n_sd_kN=-80.0, v_sd_kN=0.0))
    return Caso(
        "03",
        "Tração pura",
        "NBR 8800:2025 6.7.2.2 d): F_t = N/n",
        "N = −80 kN, 4 chumbadores",
        (
            condicao("caso T1", r.caso == "T1"),
            *(Comparacao(f"F_t do chumbador {i}", 20e3, f, "N") for i, f in enumerate(r.forcas_nos_chumbadores, 1)),
            Comparacao("compressão no concreto", 0.0, r.sigma_c_sd or 0.0, "MPa", tol_abs=1e-9),
        ),
    )  # fmt: skip


def caso_04() -> Caso:
    """Torção pura no grupo de igual rigidez: V_i = M_z·r_i/Σr²; soma vetorial nula."""
    # o exemplo da auditoria: x = ±150, y = ±100, M_z = 10 kN·m
    auditoria = ((-150.0, -100.0), (-150.0, 100.0), (150.0, -100.0), (150.0, 100.0))
    reacoes = bp.distribuir_cortante_elastico(auditoria, 0.0, 0.0, 10e6)
    esperado = 10e6 * math.hypot(150, 100) / 130_000
    # pela base: arruelas soldadas (todos engatam), M_z = 10 kN·m
    r = bp.calcular(replace(BASE, cortante=bp.CORTANTE_ARRUELAS, vx_kN=0.0, vy_kN=0.0, mz_kNm=10.0))
    polar = sum(x * x + y * y for x, y in POSICOES)
    por_chumbador = 10e6 * math.hypot(240, 100) / polar
    return Caso(
        "04",
        "Cortante com torção (grupo elástico)",
        "V_i = M_z·r_i/Σr² (rigidez igual, contato simultâneo); ACI 318-19 17.2.1",
        "M_z = 10 kN·m; x = ±150, y = ±100 mm (auditoria) e x = ±240, y = ±100 mm (base)",
        (
            *(Comparacao(f"V_i do chumbador {i} (auditoria)", esperado, math.hypot(*v), "N") for i, v in enumerate(reacoes, 1)),
            Comparacao("Σ V_x (auditoria)", 0.0, sum(v[0] for v in reacoes), "N", tol_abs=1e-6),
            Comparacao("Σ V_y (auditoria)", 0.0, sum(v[1] for v in reacoes), "N", tol_abs=1e-6),
            Comparacao("Σ (x·V_y − y·V_x) (auditoria)", 10e6, sum(x * b - y * a for (x, y), (a, b) in zip(auditoria, reacoes, strict=True)), "N·mm", EQUILIBRIO),
            *(Comparacao(f"V_i do chumbador {i} (base)", por_chumbador, v, "N") for i, v in enumerate(r.cortantes_nos_chumbadores, 1)),
        ),
    )  # fmt: skip


def caso_05() -> Caso:
    """Transição C2/C3: a fronteira 2M = N·(ℓx − N/(σ_c,Rd·ℓy)) e a continuidade das forças."""
    n = 300e3
    s = sigma_c_rd()
    m_lim = n * (LX - n / (s * LY)) / 2  # N·mm
    abaixo = bp.calcular(replace(BASE, n_sd_kN=300.0, m_sd_kNm=0.98 * m_lim / 1e6))
    acima = bp.calcular(replace(BASE, n_sd_kN=300.0, m_sd_kNm=1.0001 * m_lim / 1e6))
    e = 0.98 * m_lim / n
    l_c = LX - 2 * e
    return Caso(
        "05",
        "Transição de contato: C2 para C3",
        "NBR 8800:2025 6.7.1.4 e 6.7.2.2 b): ℓ_c = ℓx − 2e, σ = N/(ℓ_c·ℓy); C3 a partir de 2M = N·(ℓx − N/(σ_c,Rd·ℓy))",
        f"N = 300 kN; M = 0,98 e 1,0001 × {m_lim / 1e6:.2f} kN·m".replace(".", ","),
        (
            condicao("abaixo da fronteira: C2", abaixo.caso == "C2"),
            condicao("acima da fronteira: C3", acima.caso == "C3"),
            Comparacao("σ_c,Sd em C2", n / (l_c * LY), abaixo.sigma_c_sd or math.nan, "MPa"),
            Comparacao("σ_c,Rd", s, abaixo.sigma_c_rd, "MPa"),
            Comparacao("F_t logo acima da fronteira (contínuo)", 0.0, acima.f_t_sd, "N", tol_abs=200.0),
        ),
    )  # fmt: skip


def caso_06() -> Caso:
    """Transição T2/T3 (levantamento): F_t = |N|/n + M/(n·a) e a continuidade em e = a."""
    n = 100e3
    a = 240.0
    m = 0.9 * n * a  # e = 0,9·a: T2
    r = bp.calcular(replace(BASE, n_sd_kN=-100.0, m_sd_kNm=m / 1e6, v_sd_kN=0.0))
    na_fronteira = bp.calcular(
        replace(BASE, n_sd_kN=-100.0, m_sd_kNm=1.0001 * n * a / 1e6, v_sd_kN=0.0)
    )
    return Caso(
        "06",
        "Transição para o levantamento: T2 para T3",
        "NBR 8800:2025 6.7.2.2 e): F_t = |N|/n + M/(n·a); o lado oposto F = |N|/n − M/(n·a)",
        "N = −100 kN; e = 0,9·a e 1,0001·a, a = 240 mm",
        (
            condicao("e < a: T2", r.caso == "T2"),
            Comparacao("F_t do lado tracionado", n / 4 + m / (4 * a), max(r.forcas_nos_chumbadores), "N"),
            Comparacao("F do lado oposto", n / 4 - m / (4 * a), min(r.forcas_nos_chumbadores), "N"),
            Comparacao("F_t em e = a (contínuo)", n / 2, max(na_fronteira.forcas_nos_chumbadores), "N", 1e-3),
        ),
    )  # fmt: skip


def caso_07() -> Caso:
    """Flexão biaxial: o equilíbrio de N, M e M_y por integração própria (bloco e elástica)."""
    n, m, my = 300e3, 60e6, 10e6
    r = bp.calcular(replace(BASE, n_sd_kN=300.0, m_sd_kNm=60.0, m_sd_y_kNm=10.0))
    area, cx, cy = area_e_centro(r.zona_comprimida)
    c = r.plano_pressao[0] * area  # bloco uniforme (σ_c,Rd com tração; N/A_c sem) na zona
    t = r.forcas_nos_chumbadores
    pos = r.geometria.posicoes
    el = bp.calcular(
        replace(
            BASE,
            n_sd_kN=300.0,
            m_sd_kNm=60.0,
            m_sd_y_kNm=10.0,
            distribuicao=bp.DISTRIBUICAO_ELASTICA,
        )
    )
    ce, mxe, mye = integrar_pressao(el.plano_pressao, LX, LY)
    te = el.forcas_nos_chumbadores
    return Caso(
        "07",
        "Flexão biaxial (M e M_y simultâneos)",
        "Equilíbrio de forças e momentos: o bloco σ_c,Rd na zona (laço) e a pressão elástica numa malha 600 × 600, menos os chumbadores",
        "N = 300 kN, M = 60 kN·m, M_y = 10 kN·m",
        (
            Comparacao("bloco: C − ΣT = N", n, c - sum(t), "N", EQUILIBRIO, 1.0),
            Comparacao("bloco: C·x̄ − ΣT·x = M", m, c * cx - sum(f * x for f, (x, _) in zip(t, pos, strict=True)), "N·mm", EQUILIBRIO, 1e3),
            Comparacao("bloco: C·ȳ − ΣT·y = M_y", my, c * cy - sum(f * y for f, (_, y) in zip(t, pos, strict=True)), "N·mm", EQUILIBRIO, 1e3),
            Comparacao("elástica: C − ΣT = N", n, ce - sum(te), "N", INTEGRACAO, 50.0),
            Comparacao("elástica: momento em x = M", m, mxe - sum(f * x for f, (x, _) in zip(te, pos, strict=True)), "N·mm", INTEGRACAO, 1e4),
            Comparacao("elástica: momento em y = M_y", my, mye - sum(f * y for f, (_, y) in zip(te, pos, strict=True)), "N·mm", INTEGRACAO, 1e4),
        ),
    )  # fmt: skip


def caso_08() -> Caso:
    """Inversão dos sinais: (M, M_y) → (−M, −M_y) espelha as forças em (x, y) → (−x, −y)."""
    e = replace(BASE, n_sd_kN=50.0, m_sd_kNm=40.0, m_sd_y_kNm=8.0)
    r = bp.calcular(e)
    inv = bp.calcular(replace(e, m_sd_kNm=-40.0, m_sd_y_kNm=-8.0))
    return Caso(
        "08",
        "Inversão dos sinais dos momentos",
        "Simetria: F(x, y) com (M, M_y) = F(−x, −y) com (−M, −M_y)",
        "N = 50 kN, M = ±40 kN·m, M_y = ±8 kN·m",
        tuple(
            Comparacao(f"F em ({x:.0f}; {y:.0f})", _forca(r, (x, y)), _forca(inv, (-x, -y)), "N", FECHADA, 1e-6)
            for x, y in POSICOES
        ),
    )  # fmt: skip


def caso_09() -> Caso:
    """Rotação de 90°: placa quadrada, chumbadores num quadrado; só M e só M_y dão o mesmo."""
    e = replace(
        bp.EntradaBase(), lx_mm=520.0, ly_mm=520.0, a_mm=180.0, a2_mm=360.0, n_sd_kN=60.0,
        distribuicao=bp.DISTRIBUICAO_ELASTICA,
    )  # fmt: skip
    so_m = bp.calcular(replace(e, m_sd_kNm=30.0))
    so_my = bp.calcular(replace(e, m_sd_y_kNm=30.0))
    return Caso(
        "09",
        "Rotação de 90° da geometria e das cargas",
        "Placa 520 × 520 com chumbadores em (±180; ±180): M em x equivale a M_y em y (elástica)",
        "N = 60 kN, M = 30 kN·m (ou M_y = 30 kN·m)",
        (
            Comparacao("maior tração", max(so_m.forcas_nos_chumbadores), max(so_my.forcas_nos_chumbadores), "N", EQUILIBRIO, 1.0),
            Comparacao("pressão central", so_m.plano_pressao[0], so_my.plano_pressao[0], "MPa", EQUILIBRIO, 1e-9),
            Comparacao("inclinação (a_x de M = a_y de M_y)", so_m.plano_pressao[1], so_my.plano_pressao[2], "MPa/mm", EQUILIBRIO, 1e-12),
        ),
    )  # fmt: skip


def _cone_aci(
    pontos: tuple[tuple[float, float], ...],
    h_ef: float,
    limites: tuple[float, float, float, float],
    fc: float,
    phi: float,
) -> float:
    """φ·N_cbg da ACI 318-19 17.6.2 (SI), à mão: A_Nc pela união dos quadrados 3·h_ef recortados,
    h_ef reduzido pela 17.6.2.1.2, ψ_ed,N, ψ_ec,N = 1 (forças iguais), ψ_c,N = 1 (fissurado)."""
    x0, x1, y0, y1 = limites
    xs, ys = [p[0] for p in pontos], [p[1] for p in pontos]
    bordas = (min(xs) - x0, x1 - max(xs), min(ys) - y0, y1 - max(ys))
    perto = [c for c in bordas if c < 1.5 * h_ef]
    if len(perto) >= 3:
        h_ef = min(h_ef, max(max(perto) / 1.5, max(max(xs) - min(xs), max(ys) - min(ys)) / 3))
    raio = 1.5 * h_ef
    # união dos quadrados: com o grupo retangular e regular, o retângulo envolvente recortado
    largura = min(max(xs) + raio, x1) - max(min(xs) - raio, x0)
    altura = min(max(ys) + raio, y1) - max(min(ys) - raio, y0)
    a_nc = largura * altura
    a_nco = 9 * h_ef**2
    c_min = max(min(bordas), 0.0)
    psi_ed = 1.0 if c_min >= 1.5 * h_ef else 0.7 + 0.3 * c_min / (1.5 * h_ef)
    if 280 <= h_ef <= 635:
        n_b = 3.9 * math.sqrt(fc) * h_ef ** (5 / 3)
    else:
        n_b = 10 * math.sqrt(fc) * h_ef**1.5
    return phi * a_nc / a_nco * psi_ed * n_b


def caso_10() -> Caso:
    """Chumbadores perto da borda: o cone com A_Nc recortado, h_ef reduzido e ψ_ed,N."""
    e = replace(
        BASE, n_sd_kN=-200.0, v_sd_kN=0.0, verificar_concreto=True,
        bloco_x_mm=700.0, bloco_y_mm=500.0, bloco_z_mm=900.0,
    )  # fmt: skip
    r = bp.calcular(e)
    esperado = _cone_aci(POSICOES, H1, (-350.0, 350.0, -250.0, 250.0), FCK, 0.70)
    return Caso(
        "10",
        "Chumbadores próximos à borda do concreto",
        "ACI 318-19 17.6.2: φ·(A_Nc/A_Nco)·ψ_ed,N·N_b, h_ef reduzido pela 17.6.2.1.2 (três ou mais bordas a menos de 1,5·h_ef)",
        "N = −200 kN, bloco 700 × 500 × 900 mm, h_ef = 465 mm",
        (Comparacao("φ·N_cbg", esperado, _linha(r, bp.LINHA_DO_CONE).resistente * 1e3, "N"),),
    )  # fmt: skip


def caso_11() -> Caso:
    """Efeito de grupo sem bordas: A_Nc = (s_x + 3·h_ef)·(s_y + 3·h_ef)."""
    e = replace(
        BASE, n_sd_kN=-200.0, v_sd_kN=0.0, verificar_concreto=True,
        bloco_x_mm=2200.0, bloco_y_mm=2000.0, bloco_z_mm=1000.0,
    )  # fmt: skip
    r = bp.calcular(e)
    a_nc = (480 + 3 * H1) * (200 + 3 * H1)
    n_b = 3.9 * math.sqrt(FCK) * H1 ** (5 / 3)  # 280 ≤ h_ef ≤ 635 mm (17.6.2.2.3)
    esperado = 0.70 * a_nc / (9 * H1**2) * n_b
    # a mesma conta em in-lb, com o 16 original: o 3,9 da ACI 318M é o arredondamento dele
    n_b_inlb = 16 * math.sqrt(FCK / PSI) * (H1 / POL) ** (5 / 3) * LBF
    return Caso(
        "11",
        "Redução por efeito de grupo",
        "ACI 318-19 17.6.2.1 e 17.6.2.2.3: A_Nc do grupo 2 × 2 sem bordas; N_b = 3,9·√f′c·h_ef^(5/3) (SI) = 16·√f′c·h_ef^(5/3) (in-lb)",
        "N = −200 kN, bloco 2200 × 2000 × 1000 mm, h_ef = 465 mm",
        (
            Comparacao("φ·N_cbg", esperado, _linha(r, bp.LINHA_DO_CONE).resistente * 1e3, "N"),
            Comparacao("N_b em SI contra o in-lb", n_b_inlb, n_b, "N", NORMA_ARREDONDADA),
        ),
    )  # fmt: skip


def caso_12() -> Caso:
    """Graute fino (só o 0,80 da ACI) e espesso (a flexão do chumbador entra)."""
    fino = bp.calcular(replace(BASE, cortante=bp.CORTANTE_ARRUELAS, v_sd_kN=40.0))
    grosso = bp.calcular(replace(BASE, cortante=bp.CORTANTE_ARRUELAS, v_sd_kN=40.0, e_n_mm=100.0))
    v_i = 40e3 / 4
    t_p, t_a = 25.0, 8.0
    braco = 0.5 * D_B_TABELA + 100.0 + t_p + t_a / 2  # a força no meio da arruela soldada
    momento = v_i * braco / 2  # o topo não gira: α_M = 2
    a_se = bp.ROSCAS['1"'].area_resistente
    d_s = math.sqrt(4 * a_se / math.pi)
    sigma = momento / (1.5 * math.pi * d_s**3 / 32)  # sem tração (compressão de 300 kN)
    phi_v = 0.65 * 0.6 * a_se * 400 * 0.80
    return Caso(
        "12",
        "Graute fino e espesso",
        "ACI 318-19 17.7.1.2.1 (0,80 na camada de graute); acima do padrão da Tabela 18, a flexão do chumbador (EN 1992-4:2018 6.2.2.3, seção pela NBR 8800 5.4.2.2)",
        "V = 40 kN em 4 chumbadores com arruelas soldadas; e_n = 60 (padrão) e 100 mm",
        (
            condicao("graute padrão: sem a flexão", not any(v.nome == bp.LINHA_FLEXAO_NA_ARGAMASSA for v in fino.verificacoes)),
            Comparacao("φ·V_sa com o 0,80", phi_v, _linha(fino, "Chumbador: aço à cortante").resistente * 1e3, "N"),
            Comparacao("graute de 100 mm: σ na rosca", sigma, _linha(grosso, bp.LINHA_FLEXAO_NA_ARGAMASSA).solicitante, "MPa"),
            Comparacao("área A_se do motor contra a ASME", A_SE_1, a_se, "mm²", NORMA_ARREDONDADA),
        ),
    )  # fmt: skip


def caso_13() -> Caso:
    """Chumbadores direto no furo: o deslizamento (d_f − d_b)/2 contra o limite de serviço."""
    folga = (27.0 - D_B_TABELA) / 2
    passa = bp.calcular(replace(BASE, cortante=bp.CORTANTE_DIRETOS, folga_servico_mm=2.0))
    reprova = bp.calcular(replace(BASE, cortante=bp.CORTANTE_DIRETOS, folga_servico_mm=0.5))
    nome = "Chumbadores direto no furo: deslizamento antes do contato"
    return Caso(
        "13",
        "Chumbadores com furo de folga",
        "Deslizamento antes do contato = (d_f − d_b)/2; só metade dos chumbadores engata (AISC Design Guide 1)",
        "d_f = 27 mm, d_b = 25 mm; limite de 2,0 e 0,5 mm",
        (
            condicao(f"folga de {folga:.1f} mm ≤ 2,0 mm passa", _linha(passa, nome).status == "OK"),
            condicao(f"folga de {folga:.1f} mm > 0,5 mm reprova", _linha(reprova, nome).status == "NÃO OK"),
            Comparacao("cortante por chumbador (2 de 4)", 20e3 / 2, _linha(passa, "Chumbador: aço à cortante").solicitante * 1e3, "N"),
        ),
    )  # fmt: skip


def _frente_aci(
    v_face: float,
    t_sl: float,
    b: float,
    h_sl: float,
    meia_l: float,
    meia_t: float,
    h_a: float,
    fc: float,
) -> float:
    """φ·V_cb,sl da ACI 318-19 17.11.3 à mão, para a face larga de uma placa sem enrijecedor."""
    h_ef = min(2 * t_sl, h_sl)
    c1 = meia_l - t_sl / 2
    largura = 2 * min(b / 2 + 1.5 * c1, meia_t)
    a_vc = largura * min(h_ef + 1.5 * c1, h_a) - b * h_ef
    c2 = meia_t - b / 2
    psi_ed = 1.0 if c2 >= 1.5 * c1 else 0.7 + 0.3 * c2 / (1.5 * c1)
    psi_h = max(1.0, math.sqrt(1.5 * c1 / h_a))
    return 0.65 * a_vc / (4.5 * c1**2) * psi_ed * psi_h * 3.7 * math.sqrt(fc) * c1**1.5


def caso_14() -> Caso:
    """Placa de cisalhamento pela ACI 318-19 17.11: esmagamento, binário e ruptura à frente."""
    e = replace(
        BASE, cortante=bp.CORTANTE_PLACA, n_sd_kN=300.0, v_sd_kN=60.0,
        bloco_x_mm=900.0, bloco_y_mm=900.0, bloco_z_mm=800.0,
    )  # fmt: skip
    r = bp.calcular(e)
    t_sl, b, b_v = 19.0, 150.0, 150.0
    h_sl = b_v - E_N
    psi = min(1 + 4 * 300e3 / (LX * LY * FCK), 2.0)  # 17.11.2.2.1 c, compressão
    esmagamento = 0.65 * 1.7 * FCK * b * min(2 * t_sl, h_sl) * psi
    binario = 60.0 * (E_N + min(2 * t_sl, h_sl) / 2) / 1000  # kN·m
    frente = _frente_aci(60e3, t_sl, b, h_sl, 450.0, 450.0, 800.0, FCK)
    # o equilíbrio da placa com M + ΔM é o mesmo de uma base sem a placa de cisalhamento com esse M
    referencia = bp.calcular(replace(BASE, n_sd_kN=300.0, v_sd_kN=0.0, m_sd_kNm=binario))
    return Caso(
        "14",
        "Placa de cisalhamento (shear lug)",
        "ACI 318-19 17.11.2 (0,65·1,7·f′c·A_ef,sl·ψ_brg,sl, faixa de 2·t_sl), 17.11.1.1.9 (binário e_n + h_ef,sl/2) e 17.11.3 (φ = 0,65)",
        "N = 300 kN, V = 60 kN sem direção; placa 150 × 19 mm, b_v = 150 mm; bloco 900 × 900 × 800 mm",
        (
            Comparacao("φ·V_brg,sl", esmagamento, r.v_rd, "N"),
            Comparacao("ΔM do binário", binario, r.momento_do_binario[0], "kN·m"),
            Comparacao("σ_c,Sd com M + ΔM", referencia.sigma_c_sd or math.nan, r.sigma_c_sd or math.nan, "MPa", EQUILIBRIO),
            Comparacao("φ·V_cb,sl à frente", frente, _linha(r, bp.LINHA_FRENTE_DA_PLACA).resistente * 1e3, "N"),
        ),
    )  # fmt: skip


def caso_15() -> Caso:
    """Chumbador químico: N_ba = τ_cr·π·d_a·h_ef e c_Na = 10·d_a·√(τ_uncr/7,6) (SI)."""
    e = replace(
        BASE, ancoragem=bp.ANCORAGEM_QUIMICO, n_sd_kN=-60.0, v_sd_kN=0.0, h_ef_mm=200.0,
        tau_cr_MPa=8.0, tau_uncr_MPa=12.0, verificar_concreto=True,
        bloco_x_mm=2000.0, bloco_y_mm=2000.0, bloco_z_mm=900.0,
    )  # fmt: skip
    r = bp.calcular(e)
    resultado = bp.aderencia(e, r.geometria, r.linha, r.forcas_nos_chumbadores)
    assert resultado is not None
    n_ba = 8.0 * math.pi * D_B_TABELA * 200.0
    c_na = 10 * D_B_TABELA * math.sqrt(12.0 / 7.6)
    # o c_Na em in-lb: 10·d_a·√(τ_uncr/1100), τ em psi
    c_na_inlb = 10 * (D_B_TABELA / POL) * math.sqrt((12.0 / PSI) / 1100) * POL
    return Caso(
        "15",
        "Chumbador químico (aderência)",
        "ACI 318-19 17.6.5: N_ba = λ_a·τ_cr·π·d_a·h_ef; c_Na = 10·d_a·√(τ_uncr/7,6) (SI) = 10·d_a·√(τ_uncr/1100) (in-lb)",
        "τ_cr = 8 MPa, τ_uncr = 12 MPa, h_ef = 200 mm, Ø 1\"",
        (
            Comparacao("N_ba", n_ba, resultado[0], "N"),
            Comparacao("c_Na em SI contra o in-lb", c_na_inlb, c_na, "mm", NORMA_ARREDONDADA),
        ),
    )  # fmt: skip


def caso_16() -> Caso:
    """Perfil U: o centro geométrico a partir do dorso da alma."""
    d, b_f, t_w, t_f = 152.4, 48.8, 5.08, 8.71  # U 6" × 12,20 (catálogo)
    area = 2 * b_f * t_f + (d - 2 * t_f) * t_w
    momento = 2 * b_f * t_f * b_f / 2 + (d - 2 * t_f) * t_w * t_w / 2
    return Caso(
        "16",
        "Perfil U com geometria assimétrica",
        "x̄ = Σ(A·x)/ΣA das duas mesas e da alma, do dorso da alma",
        'U 6" × 12,20: d = 152,4, b_f = 48,8, t_w = 5,08, t_f = 8,71 mm',
        (Comparacao("x̄", momento / area, bp.centroide_do_u(d, b_f, t_w, t_f), "mm"),),
    )  # fmt: skip


def caso_17() -> Caso:
    """Esforços muito pequenos: nada de divisão por zero, nada de NaN, equilíbrio absoluto."""
    r = bp.calcular(replace(BASE, n_sd_kN=0.01, m_sd_kNm=0.001, v_sd_kN=0.001))
    numeros = [x for v in r.verificacoes for x in (v.solicitante, v.resistente) if x is not None]
    return Caso(
        "17",
        "Estrutura com esforços muito pequenos",
        "Tolerâncias absolutas: os resíduos ficam perto de zero e todo número é finito",
        "N = 0,01 kN, M = 0,001 kN·m, V = 0,001 kN",
        (
            condicao("todos os números finitos", all(math.isfinite(x) for x in numeros)),
            Comparacao("sobra de N", 0.0, r.residuos[0], "kN", tol_abs=1e-9),
            Comparacao("sobra de M", 0.0, r.residuos[1], "kN·m", tol_abs=1e-9),
            condicao("aproveitamento finito e pequeno", r.aproveitamento_maximo < 1.0),
        ),
    )  # fmt: skip


def caso_18() -> Caso:
    """Sem solução de equilíbrio: a espessura e as forças não valem e a base reprova."""
    r = bp.calcular(replace(bp.EntradaBase(), n_sd_kN=300.0, m_sd_kNm=2000.0))
    dependentes = [v for v in r.verificacoes if bp.SEM_EQUILIBRIO in (v.formula or "")]
    return Caso(
        "18",
        "Estrutura sem solução de equilíbrio",
        "A pressão σ_c,Rd e os chumbadores não equilibram N e M: nenhuma conta que dependa deles vale",
        "N = 300 kN, M = 2000 kN·m, placa padrão",
        (
            condicao("equilíbrio inválido", not r.equilibrio_valido),
            condicao("status NÃO OK", r.status == "NÃO OK"),
            condicao("as linhas dependentes saem sem número", bool(dependentes) and all(v.solicitante is None for v in dependentes)),
        ),
    )  # fmt: skip


def caso_a1() -> Caso:
    """Os coeficientes das fórmulas da ACI 318-19 em SI contra os originais em in-lb."""
    fc, c1, h, a_brg = 25.0, 200.0, 400.0, 900.0

    def em_n(lb: float) -> float:
        return lb * LBF

    raiz_psi = math.sqrt(fc / PSI)
    pares = (
        ("N_b concretado: 10 (SI) × 24 (in-lb)", em_n(24 * raiz_psi * (h / POL) ** 1.5), 10 * math.sqrt(fc) * h**1.5),
        ("N_b pós-instalado: 7 × 17", em_n(17 * raiz_psi * (h / POL) ** 1.5), 7 * math.sqrt(fc) * h**1.5),
        ("V_b: 3,7 × 9", em_n(9 * raiz_psi * (c1 / POL) ** 1.5), 3.7 * math.sqrt(fc) * c1**1.5),
        ("N_sb: 13 × 160", em_n(160 * (c1 / POL) * math.sqrt(a_brg / POL**2) * raiz_psi), 13 * c1 * math.sqrt(a_brg) * math.sqrt(fc)),
    )  # fmt: skip
    return Caso(
        "A1",
        "Unidades: ACI 318-19 (in-lb) e o programa (N, mm, MPa)",
        "A mesma conta nas duas unidades; o coeficiente SI da ACI 318M é o in-lb arredondado para baixo (até 2,1 %)",
        "f′c = 25 MPa, c_a1 = 200 mm, h_ef = 400 mm, A_brg = 900 mm²",
        (
            *(Comparacao(nome, inlb, si, "N", COEFICIENTE_SI) for nome, inlb, si in pares),
            condicao("SI nunca acima da conversão exata", all(si <= inlb * (1 + 1e-3) for _, inlb, si in pares)),
            Comparacao("N_p: 8·A_brg·f′c (homogênea)", em_n(8 * (a_brg / POL**2) * (fc / PSI)), 8 * a_brg * fc, "N", FECHADA),
            Comparacao("f_uta ≤ 862 MPa = 125 ksi", 125_000 * PSI, bp.FU_TETO_ACI, "MPa", 1e-3),
            Comparacao("f′c ≤ 69 MPa = 10 000 psi (concretado)", 10_000 * PSI, bp.FC_MAXIMO_ACI_CONCRETADO, "MPa", NORMA_ARREDONDADA),
            Comparacao("d_a ≤ 101,6 mm = 4 in", 4 * POL, bp.D_A_MAXIMO_ACI, "mm"),
        ),
    )  # fmt: skip


def caso_a2() -> Caso:
    """Efeito alavanca: a espessura da placa rígida pela NBR 8800:2025 6.3.5, à mão."""
    r = bp.calcular(replace(BASE, n_sd_kN=-60.0, m_sd_kNm=40.0, v_sd_kN=0.0))
    linha = _linha(r, bp.LINHA_ALAVANCA_NA_PLACA)
    # o chumbador externo mais tracionado: b = |x| − d/2 até a face da mesa, p = b_eff a 45°
    d = r.geometria.d
    melhor = 0.0
    for (x, y), f in zip(r.geometria.posicoes, r.forcas_nos_chumbadores, strict=True):
        if f <= 0:
            continue
        m = abs(x) - d / 2
        vizinhos = [abs(y2 - y) for x2, y2 in r.geometria.posicoes if x2 == x and y2 != y]
        meio = min(vizinhos) / 2 if vizinhos else math.inf
        p = min(m, LY / 2 - y, meio) + min(m, y + LY / 2, meio)
        t = math.sqrt(4 * (m - D_B_TABELA / 2) * (f / 1e3) * 1000 * 1.10 / (p * 400))
        melhor = max(melhor, t)
    return Caso(
        "A2",
        "Efeito alavanca na placa (placa rígida)",
        "NBR 8800:2025 6.3.5: t_rígida = √[4·(b − 0,5·d_b)·F_t·γ_a1/(p·f_u)]",
        "N = −60 kN, M = 40 kN·m",
        (
            Comparacao("t_rígida", melhor, linha.solicitante, "mm"),
            condicao("t_p ≥ t_rígida quando a espessura passa", linha.status == "OK"),
        ),
    )  # fmt: skip


def caso_a3() -> Caso:
    """A interação 17.8: dispensa até 0,2, soma ≤ 1,2 acima, as individuais ≤ 1,0."""
    dispensa = bp.interacao_tracao_cortante(0.15, 0.9, "aço", "17.7.2")
    atende = bp.interacao_tracao_cortante(0.65, 0.45, "aço", "17.7.2")
    reprova = bp.interacao_tracao_cortante(0.70, 0.60, "aço", "17.7.2")
    return Caso(
        "A3",
        "Interação tração × cortante",
        "ACI 318-19 17.8.1 a 17.8.3",
        "(0,15; 0,90), (0,65; 0,45) e (0,70; 0,60)",
        (
            condicao("0,15 ≤ 0,2: dispensada", dispensa.status == "OK" and dispensa.aproveitamento is None),
            Comparacao("0,65 + 0,45", 1.10, atende.solicitante or math.nan),
            condicao("1,10 ≤ 1,2 atende", atende.status == "OK"),
            condicao("1,30 > 1,2 reprova", reprova.status == "NÃO OK"),
        ),
    )  # fmt: skip


def caso_a4() -> Caso:
    """A ductilidade pelo aço (ACI 318-19, 2.3), não pelo tipo de instalação."""
    quimico_a36 = bp.calcular(replace(BASE, ancoragem=bp.ANCORAGEM_QUIMICO, n_sd_kN=-40.0))
    return Caso(
        "A4",
        "Ductilidade do aço do chumbador",
        "ACI 318-19, 2.3: alongamento ≥ 14 % e redução de área ≥ 30 %; φ 0,75/0,65 dúctil e 0,65/0,60 frágil (Tabela 17.5.3a)",
        "A36, F1554 Gr 105, ISO 8.8 e SAE 1020",
        (
            condicao("A36 dúctil", bp.ductilidade_do_catalogo("ASTM A36")),
            condicao("F1554 Gr 105 dúctil", bp.ductilidade_do_catalogo("ASTM F1554 Gr 105")),
            condicao("ISO 8.8 frágil (12 %)", not bp.ductilidade_do_catalogo("ISO 898-1 classe 8.8")),
            condicao("SAE 1020 não comprovado (frágil)", not bp.ductilidade_do_catalogo("SAE 1020")),
            condicao("químico com A36 usa o φ dúctil", quimico_a36.entrada.aco_ductil is True),
        ),
    )  # fmt: skip


def caso_a5() -> Caso:
    """O memorial traz os mesmos números da tela."""
    r = bp.calcular(
        replace(BASE, n_sd_kN=-60.0, m_sd_kNm=40.0, v_sd_kN=20.0, cortante=bp.CORTANTE_ARRUELAS)
    )
    registro = bp.registro_base(r)
    linhas = {lin["verificação"]: lin for lin in registro["resultados"]["verificações"]}
    comparacoes = []
    for v in r.verificacoes:
        if v.solicitante is None or v.nome not in linhas:
            continue
        gravado = linhas[v.nome]
        comparacoes.append(
            Comparacao(
                f"{v.nome}: solicitante",
                v.solicitante,
                float(gravado["solicitante"]),
                v.unidade,
                1e-3,
                1e-3,
            )
        )
    return Caso(
        "A5",
        "Memorial e interface",
        "Os valores do registro técnico (que o memorial usa) são os da tela, na precisão gravada",
        "N = −60 kN, M = 40 kN·m, V = 20 kN, arruelas soldadas",
        tuple(comparacoes[:12]),
    )  # fmt: skip


CASOS: tuple[Callable[[], Caso], ...] = (
    caso_01, caso_02, caso_03, caso_04, caso_05, caso_06, caso_07, caso_08, caso_09,
    caso_10, caso_11, caso_12, caso_13, caso_14, caso_15, caso_16, caso_17, caso_18,
    caso_a1, caso_a2, caso_a3, caso_a4, caso_a5,
)  # fmt: skip
