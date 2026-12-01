"""Placa de base flexível por elementos finitos — comparação com a placa rígida da 6.7.

O método da NBR 8800 (6.7) supõe a placa rígida: a pressão no concreto é um bloco (ou um plano) e
as forças nos chumbadores saem do equilíbrio de corpo rígido. Este módulo resolve a mesma base com a
placa deformável, para mostrar quando a hipótese pesa (a pressão que se concentra junto do perfil,
o efeito alavanca, a redistribuição entre os chumbadores):

* **Placa** de Kirchhoff em retângulos ACM (Adini-Clough-Melosh, 12 graus de liberdade: w, θ_x =
  ∂w/∂y e θ_y = −∂w/∂x em cada nó), com a malha passando pelos chumbadores e pelas faces do perfil;
* **Concreto e graute**: molas que só comprimem, distribuídas na placa, com o módulo de reação
  E_cs/(1,275·√(ℓx·ℓy)) — a rigidez do componente "concreto em compressão" da EN 1993-1-8
  (Tabela 6.11, k₁₃), espalhada na área da placa; E_cs pela NBR 6118 (8.2.8);
* **Chumbadores**: molas que só tracionam, E·A_se/L_b, com o comprimento de alongamento da
  EN 1993-1-8 (6.2.6.12): L_b = 8·d_b + e_n + t_p + t_arruela + meia porca;
* **Pilar**: rígido — os nós sob a seção de aço (mesas e alma) seguem w = w₀ + θ₁·y − θ₂·x, onde
  entram N, M e M_y (M > 0 comprime x > 0; M_y > 0 comprime y > 0, como no resto do programa).

As molas unilaterais se acertam por iteração (as que descolam saem, as que encostam entram) até o
conjunto não mudar. É um modelo de **comparação**: as rigidezes do concreto e do chumbador são
estimativas da EN 1993-1-8, e a verificação da base continua sendo a da norma (placa rígida).
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from functools import lru_cache

import numpy as np
from scipy.sparse import coo_matrix, csr_matrix, diags
from scipy.sparse.linalg import spsolve

from core import base_de_pilar as bp

E_ACO = 200_000.0  # MPa
NU_ACO = 0.3
ELEMENTOS_NO_LADO_MAIOR = 28
ITERACOES_MAXIMAS = 60

_GAUSS = (
    (-math.sqrt(3 / 5), 5 / 9),
    (0.0, 8 / 9),
    (math.sqrt(3 / 5), 5 / 9),
)


def _base(x: float, y: float) -> np.ndarray:
    return np.array(
        [1, x, y, x * x, x * y, y * y, x**3, x * x * y, x * y * y, y**3, x**3 * y, x * y**3]
    )


def _dx(x: float, y: float) -> np.ndarray:
    return np.array([0, 1, 0, 2 * x, y, 0, 3 * x * x, 2 * x * y, y * y, 0, 3 * x * x * y, y**3])


def _dy(x: float, y: float) -> np.ndarray:
    return np.array([0, 0, 1, 0, x, 2 * y, 0, x * x, 2 * x * y, 3 * y * y, x**3, 3 * x * y * y])


def _curvaturas(x: float, y: float) -> np.ndarray:
    """[∂²/∂x²; ∂²/∂y²; 2·∂²/∂x∂y] da base polinomial (3 × 12)."""
    dxx = [0, 0, 0, 2, 0, 0, 6 * x, 2 * y, 0, 0, 6 * x * y, 0]
    dyy = [0, 0, 0, 0, 0, 2, 0, 0, 2 * x, 6 * y, 0, 6 * x * y]
    dxy = [0, 0, 0, 0, 1, 0, 0, 2 * x, 2 * y, 0, 3 * x * x, 3 * y * y]
    return np.array([dxx, dyy, [2 * v for v in dxy]], dtype=float)


@lru_cache(maxsize=64)
def _matrizes_do_elemento(a: float, b: float) -> tuple[np.ndarray, np.ndarray]:
    """(A⁻¹, K/D) do retângulo ACM a × b: A leva os coeficientes da base aos 12 graus de
    liberdade; K/D é a rigidez para D = 1 e ν = NU_ACO (multiplicar por D)."""
    nos = ((0.0, 0.0), (a, 0.0), (a, b), (0.0, b))
    linhas = []
    for x, y in nos:
        linhas += [_base(x, y), _dy(x, y), -_dx(x, y)]
    inversa = np.linalg.inv(np.array(linhas, dtype=float))
    nu = NU_ACO
    material = np.array([[1, nu, 0], [nu, 1, 0], [0, 0, (1 - nu) / 2]])
    rigidez = np.zeros((12, 12))
    for xi, wi in _GAUSS:
        for eta, wj in _GAUSS:
            x, y = (xi + 1) * a / 2, (eta + 1) * b / 2
            b_mat = -_curvaturas(x, y) @ inversa
            rigidez += b_mat.T @ material @ b_mat * wi * wj * a * b / 4
    return inversa, rigidez


def _linhas_da_malha(extremos: float, obrigatorias: Sequence[float], passo: float) -> list[float]:
    """As coordenadas da malha de −extremos a +extremos, passando pelas obrigatórias."""
    pontos = sorted({-extremos, extremos, *(v for v in obrigatorias if -extremos < v < extremos)})
    saida = [pontos[0]]
    for a, b in zip(pontos, pontos[1:], strict=False):
        n = max(1, math.ceil((b - a) / passo - 1e-9))
        saida += [a + (b - a) * k / n for k in range(1, n + 1)]
    return saida


def _dentro(
    ponto: tuple[float, float], poligono: Sequence[tuple[float, float]], tol: float = 1e-6
) -> bool:
    """Ponto no polígono (as bordas contam)."""
    x, y = ponto
    n = len(poligono)
    for i in range(n):  # na borda
        (x1, y1), (x2, y2) = poligono[i], poligono[(i + 1) % n]
        cruz = (x2 - x1) * (y - y1) - (y2 - y1) * (x - x1)
        if (
            abs(cruz) <= tol * max(1.0, math.dist((x1, y1), (x2, y2)))
            and min(x1, x2) - tol <= x <= max(x1, x2) + tol
            and min(y1, y2) - tol <= y <= max(y1, y2) + tol
        ):
            return True
    dentro = False
    for i in range(n):
        (x1, y1), (x2, y2) = poligono[i], poligono[(i + 1) % n]
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            dentro = not dentro
    return dentro


@dataclass(frozen=True)
class PlacaFlexivel:
    """O resultado da placa deformável (N, mm, MPa)."""

    forcas_nos_chumbadores: tuple[float, ...]  # N, na ordem das posições da geometria
    pressao_maxima: float  # MPa
    onde_pressao_maxima: tuple[float, float]
    area_comprimida: float  # mm²
    tensao_maxima_na_placa: float  # MPa, 6·m/t² (o maior momento principal)
    onde_tensao_maxima: tuple[float, float]
    rigidez_do_concreto: float  # N/mm³ (módulo de reação)
    rigidez_do_chumbador: float  # N/mm
    comprimento_de_alongamento: float  # mm
    elementos: int
    iteracoes: int
    convergiu: bool
    residuos: tuple[float, float, float]  # N, N·mm, N·mm
    # a malha e o resultado nos nós, para o desenho do mapa de pressões
    xs: tuple[float, ...] = ()
    ys: tuple[float, ...] = ()
    pressoes: tuple[tuple[float, ...], ...] = ()


def placa_flexivel(
    r: bp.ResultadoBase,
    *,
    elementos: int = ELEMENTOS_NO_LADO_MAIOR,
    espessura_mm: float | None = None,
    modulo_de_reacao: float | None = None,
    rigidez_do_chumbador: float | None = None,
) -> PlacaFlexivel:
    """A base de ``r`` com a placa deformável (os mesmos N, M e M_y, com o binário da placa de
    cisalhamento). Ver o módulo. ``espessura_mm``, ``modulo_de_reacao`` (N/mm³) e
    ``rigidez_do_chumbador`` (N/mm) trocam os valores da base e das estimativas da EN 1993-1-8
    (para estudar a sensibilidade e para os testes)."""
    e, g = r.entrada, r.geometria
    tab = r.linha
    t = espessura_mm or e.t_placa_mm
    dm, dm_y = r.momento_do_binario
    axial = e.n_sd_kN * 1e3
    momento = (e.m_sd_kNm + dm) * 1e6
    momento_y = (e.m_sd_y_kNm + dm_y) * 1e6
    perfil = bp.contorno_do_perfil(g)
    passo = max(g.lx, g.ly) / elementos
    xs = _linhas_da_malha(g.lx / 2, [x for x, _ in g.posicoes] + [p[0] for p in perfil], passo)
    ys = _linhas_da_malha(g.ly / 2, [y for _, y in g.posicoes] + [p[1] for p in perfil], passo)
    nx, ny = len(xs), len(ys)

    def no(i: int, j: int) -> int:
        return j * nx + i

    n_nos = nx * ny
    n_gl = 3 * n_nos
    d_placa = E_ACO * t**3 / (12 * (1 - NU_ACO**2))
    linhas_k: list[np.ndarray] = []
    colunas_k: list[np.ndarray] = []
    valores_k: list[np.ndarray] = []
    area_no = np.zeros(n_nos)
    for j in range(ny - 1):
        for i in range(nx - 1):
            a, b = xs[i + 1] - xs[i], ys[j + 1] - ys[j]
            _, k_unit = _matrizes_do_elemento(round(a, 9), round(b, 9))
            nos = (no(i, j), no(i + 1, j), no(i + 1, j + 1), no(i, j + 1))
            graus = np.array([3 * n + k for n in nos for k in range(3)])
            linhas_k.append(np.repeat(graus, 12))
            colunas_k.append(np.tile(graus, 12))
            valores_k.append((k_unit * d_placa).ravel())
            for n in nos:
                area_no[n] += a * b / 4
    rigidez = coo_matrix(
        (np.concatenate(valores_k), (np.concatenate(linhas_k), np.concatenate(colunas_k))),
        shape=(n_gl, n_gl),
    ).tocsr()
    # molas: o concreto (só comprime) em todos os nós e os chumbadores (só tracionam)
    e_cs = bp.modulo_do_concreto(e.fck_MPa)
    k_concreto = modulo_de_reacao or e_cs / (1.275 * math.sqrt(g.lx * g.ly))
    a_se = bp.area_resistente(e, tab)
    altura_da_porca = 0.9 * tab.d_b
    l_b = 8 * tab.d_b + g.e_n + t + g.t_arruela + altura_da_porca / 2
    k_chumbador = rigidez_do_chumbador or E_ACO * a_se / l_b
    nos_dos_chumbadores = [
        no(
            min(range(nx), key=lambda i: abs(xs[i] - x)),
            min(range(ny), key=lambda j: abs(ys[j] - y)),
        )
        for x, y in g.posicoes
    ]
    # o pilar rígido: os nós sob a seção de aço seguem o corpo rígido (w₀, θ₁, θ₂)
    rigidos = [no(i, j) for j in range(ny) for i in range(nx) if _dentro((xs[i], ys[j]), perfil)]
    rigido = set(rigidos)
    livres = [gl for n in range(n_nos) if n not in rigido for gl in (3 * n, 3 * n + 1, 3 * n + 2)]
    indice = {gl: k for k, gl in enumerate(livres)}
    mestre = len(livres)
    t_lin: list[int] = []
    t_col: list[int] = []
    t_val: list[float] = []
    for grau, k in indice.items():
        t_lin.append(grau)
        t_col.append(k)
        t_val.append(1.0)
    for n in rigidos:
        x, y = xs[n % nx], ys[n // nx]
        for grau, coef in (
            (3 * n, (1.0, y, -x)),
            (3 * n + 1, (0.0, 1.0, 0.0)),
            (3 * n + 2, (0.0, 0.0, 1.0)),
        ):
            for m, c in enumerate(coef):
                if c:
                    t_lin.append(grau)
                    t_col.append(mestre + m)
                    t_val.append(c)
    transf = csr_matrix((t_val, (t_lin, t_col)), shape=(n_gl, mestre + 3))
    carga = np.zeros(mestre + 3)
    carga[mestre] = -axial  # N comprime: para baixo
    carga[mestre + 1] = -momento_y  # M_y > 0 abaixa o lado +y
    carga[mestre + 2] = momento  # M > 0 abaixa o lado +x
    base = (transf.T @ rigidez @ transf).tocsr()
    molas_c = k_concreto * area_no
    ativo_c = np.ones(n_nos, dtype=bool)
    ativo_a = np.ones(len(nos_dos_chumbadores), dtype=bool)
    w = np.zeros(n_nos)
    convergiu = False
    iteracoes = 0
    for tentativa in range(1, ITERACOES_MAXIMAS + 1):
        iteracoes = tentativa
        molas = np.zeros(n_gl)
        molas[0::3] = np.where(ativo_c, molas_c, 0.0)
        for k, n in enumerate(nos_dos_chumbadores):
            if ativo_a[k]:
                molas[3 * n] += k_chumbador
        sistema = base + (transf.T @ diags(molas) @ transf)
        u = transf @ spsolve(sistema.tocsc(), carga)
        w = u[0::3]
        novo_c = w < 0
        novo_a = np.array([w[n] > 0 for n in nos_dos_chumbadores])
        if np.array_equal(novo_c, ativo_c) and np.array_equal(novo_a, ativo_a):
            convergiu = True
            break
        ativo_c, ativo_a = novo_c, novo_a
    pressoes = np.where(ativo_c, -w * k_concreto, 0.0)  # MPa
    forcas = tuple(
        float(k_chumbador * max(w[n], 0.0)) if ativo_a[k] else 0.0
        for k, n in enumerate(nos_dos_chumbadores)
    )
    # equilíbrio (conferência): reações do concreto e dos chumbadores contra as cargas
    reacao_c = pressoes * area_no
    xs_nos = np.array([xs[n % nx] for n in range(n_nos)])
    ys_nos = np.array([ys[n // nx] for n in range(n_nos)])
    soma_f = reacao_c.sum() - sum(forcas)
    soma_mx = (reacao_c * xs_nos).sum() - sum(
        f * x for f, (x, _) in zip(forcas, g.posicoes, strict=True)
    )
    soma_my = (reacao_c * ys_nos).sum() - sum(
        f * y for f, (_, y) in zip(forcas, g.posicoes, strict=True)
    )
    residuos = (soma_f - axial, soma_mx - momento, soma_my - momento_y)
    # o maior momento principal na placa, no centro de cada elemento
    tensao, onde_t = 0.0, (0.0, 0.0)
    nu = NU_ACO
    for j in range(ny - 1):
        for i in range(nx - 1):
            a, b = xs[i + 1] - xs[i], ys[j + 1] - ys[j]
            inversa, _ = _matrizes_do_elemento(round(a, 9), round(b, 9))
            nos = (no(i, j), no(i + 1, j), no(i + 1, j + 1), no(i, j + 1))
            ue = np.array([u[3 * n + k] for n in nos for k in range(3)])
            kappa = -_curvaturas(a / 2, b / 2) @ inversa @ ue  # [κx, κy, 2κxy]
            mx = d_placa * (kappa[0] + nu * kappa[1])
            my = d_placa * (nu * kappa[0] + kappa[1])
            mxy = d_placa * (1 - nu) / 2 * kappa[2]
            principal = abs((mx + my) / 2) + math.hypot((mx - my) / 2, mxy)
            sigma = 6 * principal / t**2
            if sigma > tensao:
                tensao, onde_t = sigma, ((xs[i] + xs[i + 1]) / 2, (ys[j] + ys[j + 1]) / 2)
    k_max = int(np.argmax(pressoes))
    return PlacaFlexivel(
        forcas_nos_chumbadores=forcas,
        pressao_maxima=float(pressoes[k_max]),
        onde_pressao_maxima=(float(xs_nos[k_max]), float(ys_nos[k_max])),
        area_comprimida=float(area_no[ativo_c].sum()),
        tensao_maxima_na_placa=tensao,
        onde_tensao_maxima=onde_t,
        rigidez_do_concreto=k_concreto,
        rigidez_do_chumbador=k_chumbador,
        comprimento_de_alongamento=l_b,
        elementos=(nx - 1) * (ny - 1),
        iteracoes=iteracoes,
        convergiu=convergiu,
        residuos=(float(residuos[0]), float(residuos[1]), float(residuos[2])),
        xs=tuple(xs),
        ys=tuple(ys),
        pressoes=tuple(tuple(float(pressoes[no(i, j)]) for i in range(nx)) for j in range(ny)),
    )


def comparacao_com_a_rigida(r: bp.ResultadoBase, flex: PlacaFlexivel) -> list[dict[str, object]]:
    """A tabela placa rígida × placa flexível: a força em cada chumbador e a pressão máxima."""
    linhas: list[dict[str, object]] = []
    for i, (rigida, flexivel) in enumerate(
        zip(r.forcas_nos_chumbadores, flex.forcas_nos_chumbadores, strict=True), 1
    ):
        linhas.append(
            {
                "Grandeza": f"Tração no chumbador {i} (kN)",
                "Placa rígida (norma)": round(rigida / 1e3, 2),
                "Placa flexível": round(flexivel / 1e3, 2),
            }
        )
    pico = bp.pressao_maxima(r)
    linhas.append(
        {
            "Grandeza": "Pressão máxima no concreto (MPa)",
            "Placa rígida (norma)": round(pico[0], 2) if pico else 0.0,
            "Placa flexível": round(flex.pressao_maxima, 2),
        }
    )
    return linhas
