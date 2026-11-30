"""Ligação flexível por chapa de cabeça: a chapa soldada na ponta da viga (perfil W, I ou U) e
parafusada no apoio (alma de outra viga, mesa ou alma do pilar).

A viga entrega só a cortante (ligação rotulada). A chapa cobre:

* **só a alma** — a chapa curta, soldada só na alma (se for mais alta que o vão entre as mesas,
  ela só encosta na ponta delas, sem solda: inútil, mas não é problema);
* **alma e mesas** — a chapa na altura toda, com a viga soldada em todo o contorno. A chapa pode
  ser **do tamanho do perfil** (rente às costas da alma, às mesas e às pontas: nas bordas rentes
  não há assento para o filete, que fica só por dentro) ou **maior que o perfil** (com as sobras
  acima, abaixo e dos lados, e os filetes também por fora).

Os parafusos:

* **W e I** — duas linhas verticais, simétricas em relação à alma (gabarito g);
* **U, por dentro e por fora** — uma linha dentro do U e uma atrás da alma, à mesma distância da
  face da alma (a força fica no eixo da alma);
* **U, só por dentro** — uma linha dentro do U: o momento V·e da distância ao eixo da alma entra
  nos parafusos, na chapa e na solda.

Pela ABNT NBR 8800 (2008 ou 2025, com os coeficientes de cada versão em
:mod:`core.bolted_connection`): parafusos ao corte (6.3.3.2) e ao contato com rasgamento na chapa
(força para baixo: o furo de cima rasga até o topo) e no apoio (6.3.3.3); chapa ao cisalhamento
pelas linhas de furos (6.5.5), ao colapso por rasgamento até a borda lateral mais próxima (6.5.6)
e, com a linha fora da alma, à flexão no plano; solda da alma na chapa (tabela das soldas; a
cortante vai toda pela alma), metal-base da alma e da chapa junto à solda (6.5.5) e limites do
filete (6.2.6); a porca (ou a cabeça) sextavada que cabe entre a alma, as mesas e as soldas, e as
disposições (6.3.9 a 6.3.12) com a borda lateral que a chapa tem de fato.

No U a reação não passa pelo centro de cisalhamento: a torção da viga fica com a verificação da
viga. A tração (chapa de cabeça com alavanca) e o momento na ligação são de outras páginas
(Projeto de parafusos, Ligação rígida). Unidades: mm, MPa, kN. Sem Streamlit.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from core import bolted_connection as bc
from core import cena_3d as c3
from core import section_catalog as sc
from core import soldas as sd
from core.beam_charts import ImagemDiagrama
from core.verificacao import Verificacao

CHAPA_DE_CABECA = "chapa_de_cabeca"
APOIO_VIGA = "viga"
APOIO_PILAR_MESA = "pilar_mesa"
APOIO_PILAR_ALMA = "pilar_alma"
APOIOS = {
    APOIO_VIGA: "Alma de outra viga (viga–viga)",
    APOIO_PILAR_MESA: "Mesa do pilar (viga–pilar)",
    APOIO_PILAR_ALMA: "Alma do pilar (viga–pilar)",
}
FAMILIAS = ("W (mesa larga)", "I duplamente simétrico", "U (canal laminado)")
#: O que a chapa cobre: só a alma (a chapa curta, soldada só na alma) ou a seção inteira (alma e
#: mesas, na altura toda da viga, soldada em todo o contorno).
COBRE_ALMA = "alma"
COBRE_SECAO = "secao"
COBERTURAS = {
    COBRE_ALMA: "Só a alma (chapa curta, solda só na alma)",
    COBRE_SECAO: "Alma e mesas (chapa na altura toda, solda em todo o contorno)",
}
#: Alma e mesas: a chapa do tamanho do perfil ou maior que ele.
TAMANHO_PERFIL = "perfil"
TAMANHO_MAIOR = "maior"
TAMANHOS = {
    TAMANHO_PERFIL: "Do tamanho do perfil (rente à alma e às mesas)",
    TAMANHO_MAIOR: "Maior que o perfil (com sobras)",
}
#: Os arranjos dos parafusos na viga U.
U_DOIS_LADOS = "dois_lados"
U_INTERNO = "interno"
ARRANJOS_U = {
    U_INTERNO: "Só por dentro do U (uma linha)",
    U_DOIS_LADOS: "Por dentro e por fora do U (uma linha de cada lado da alma)",
}
GAMMA_A1, GAMMA_A2 = 1.10, 1.35
ESPESSURA_USUAL_MAX_MM = 10.0  # AISC Manual, Parte 10: chapa de 1/4" a 3/8"
GABARITO_USUAL_MIN_MM = 90.0  # AISC Manual, Parte 10: gabarito de 3½" a 5½" (vigas W)
#: Porca e cabeça sextavadas pesadas, medida entre faces (mm). Polegada: s = 1,5·d + 1/8"
#: (ASTM A563 DH e A325/A490; AISC Manual, Tabela 7-14); métrico: EN 14399-4 (HR).
_SEXTAVADO_METRICO = {"M16": 27.0, "M20": 32.0, "M22": 36.0, "M24": 41.0, "M27": 46.0,
                      "M30": 50.0}  # fmt: skip


class LigacaoInvalida(ValueError):
    """Dado que a verificação não aceita; a mensagem diz o que corrigir."""


@dataclass(frozen=True)
class EntradaChapaDeCabeca:
    norma: str = "NBR8800_2024"
    perfil: str = "W 250 x 17,9"  # viga apoiada (W, I ou U)
    aco_viga: str = "ASTM A572 Gr 50"
    apoio: str = APOIO_PILAR_MESA
    t_apoio_mm: float = 9.8
    aco_apoio: str = "ASTM A572 Gr 50"
    t_chapa_mm: float = 8.0
    aco_chapa: str = "ASTM A36"
    parafuso: str = '3/4"'
    grau: str = "A325"
    rosca_no_plano: bool = True
    furo_com_broca: bool = False
    n_por_linha: int = 3  # parafusos em cada linha vertical
    passo_mm: float = 70.0
    borda_vertical_mm: float = 35.0  # do furo de cima ao topo da chapa
    gabarito_mm: float = 100.0  # W e I: entre as duas linhas de parafusos
    borda_horizontal_mm: float = 35.0  # a borda lateral mínima que a chapa dá aos furos
    perna_solda_mm: float = 5.0
    eletrodo: str = "E70"
    v_sd_kN: float = 60.0
    cobertura: str = COBRE_ALMA
    extensao_mm: float = 0.0  # alma e mesas, chapa maior: a sobra acima e abaixo das mesas
    perna_mesa_mm: float = 5.0  # alma e mesas: os filetes das mesas na chapa
    arranjo_u: str = U_DOIS_LADOS  # viga U: só por dentro ou por dentro e por fora
    distancia_alma_mm: float = 30.0  # viga U: da face da alma ao centro do furo
    tamanho: str = TAMANHO_MAIOR  # alma e mesas: do tamanho do perfil ou maior
    sobra_lateral_mm: float = 0.0  # alma e mesas, chapa maior: além das pontas e das costas

    @property
    def altura_mm(self) -> float:
        """A altura da chapa: pela disposição dos parafusos (só a alma) ou a altura da viga mais
        as sobras (alma e mesas)."""
        if self.cobertura == COBRE_SECAO:
            try:
                d = sc.obter_perfil(self.perfil).altura_mm
            except (KeyError, ValueError):
                d = 0.0
            return d + 2 * _sobras(self)[0]
        return 2 * self.borda_vertical_mm + (self.n_por_linha - 1) * self.passo_mm

    @property
    def largura_mm(self) -> float:
        try:
            g = geometria(self)
        except LigacaoInvalida:
            return self.gabarito_mm + 2 * self.borda_horizontal_mm
        return g.x_dir - g.x_esq


@dataclass(frozen=True)
class Geometria:
    """A chapa e as linhas de parafusos, com x medido do eixo da alma (no U, positivo para o
    lado das mesas)."""

    linhas_x: tuple[float, ...]
    x_esq: float
    x_dir: float
    excentricidade: float  # da linha de solda (alma) ao centro do grupo de parafusos
    gabarito: float | None  # entre as linhas (None com uma linha só)
    u: bool
    bordas: tuple[float, ...] = ()  # de cada linha à borda lateral mais próxima da chapa


@dataclass(frozen=True)
class Soldas:
    """Onde há filete entre a viga e a chapa."""

    filetes_alma: int  # 2 (W, I; U com a chapa atrás da alma) ou 1 (U rente às costas)
    alma_ini: float  # trecho soldado da alma (y do topo da viga)
    alma_fim: float
    costas: bool  # U: filete nas costas da alma (a chapa passa delas pelo menos uma perna)
    mesas_dentro: bool
    mesas_fora: bool  # a chapa passa das mesas (acima e abaixo) pelo menos uma perna
    pontas: bool  # a chapa passa das pontas das mesas pelo menos uma perna

    @property
    def todo_contorno(self) -> bool:
        return self.mesas_dentro and self.mesas_fora and self.pontas and self.filetes_alma == 2


def _n(valor: float, casas: int = 2) -> str:
    return f"{valor + 0.0:.{casas}f}".replace(".", ",")


def perfis_de_viga() -> list[str]:
    return [n for n, p in sc.listar_perfis().items() if p.familia in FAMILIAS]


def _perfil(e: EntradaChapaDeCabeca) -> sc.PerfilAco:
    try:
        perfil = sc.obter_perfil(e.perfil)
    except (KeyError, ValueError) as erro:
        raise LigacaoInvalida(f"Perfil desconhecido: {e.perfil!r}.") from erro
    if perfil.familia not in FAMILIAS:
        raise LigacaoInvalida("A chapa de cabeça é para viga de perfil W, I ou U.")
    return perfil


def e_perfil_u(e: EntradaChapaDeCabeca) -> bool:
    return _perfil(e).familia.startswith("U")


def _sobras(e: EntradaChapaDeCabeca) -> tuple[float, float]:
    """(acima e abaixo das mesas, dos lados): zero na chapa só da alma e na do tamanho do perfil."""
    if e.cobertura != COBRE_SECAO or e.tamanho == TAMANHO_PERFIL:
        return 0.0, 0.0
    return max(e.extensao_mm, 0.0), max(e.sobra_lateral_mm, 0.0)


def sextavado_mm(parafuso: str) -> float:
    """A porca (e a cabeça) sextavada pesada, medida entre faces (mm)."""
    if parafuso in _SEXTAVADO_METRICO:
        return _SEXTAVADO_METRICO[parafuso]
    return 1.5 * float(bc.dados_parafuso(parafuso)["d_b"]) + 25.4 / 8


def raio_da_porca(parafuso: str) -> float:
    """O raio do círculo que a porca varre ao girar: metade da medida entre cantos, s/√3."""
    return sextavado_mm(parafuso) / math.sqrt(3)


def mesas_x(e: EntradaChapaDeCabeca) -> tuple[float, float]:
    """A largura das mesas (x do eixo da alma): no U, das costas da alma até a ponta."""
    perfil = _perfil(e)
    tw, bf = perfil.espessura_alma_mm, perfil.largura_mm
    return (-tw / 2, bf - tw / 2) if perfil.familia.startswith("U") else (-bf / 2, bf / 2)


def geometria(e: EntradaChapaDeCabeca) -> Geometria:
    """As linhas de parafusos e as bordas da chapa pelo perfil, pelo arranjo e pela cobertura."""
    perfil = _perfil(e)
    tw = perfil.espessura_alma_mm
    secao = e.cobertura == COBRE_SECAO
    justa = secao and e.tamanho == TAMANHO_PERFIL
    _, lateral = _sobras(e)
    m0, m1 = mesas_x(e)
    u = perfil.familia.startswith("U")
    gab: float | None
    if not u:
        meio = e.gabarito_mm / 2
        linhas: tuple[float, ...] = (-meio, meio)
        if justa:
            lado = m1
        elif secao:
            lado = max(m1 + lateral, meio + e.borda_horizontal_mm)
        else:
            lado = meio + e.borda_horizontal_mm
        x_esq, x_dir, exc, gab = -lado, lado, 0.0, e.gabarito_mm
    else:
        dentro = tw / 2 + e.distancia_alma_mm
        interno = e.arranjo_u == U_INTERNO
        linhas = (dentro,) if interno else (-dentro, dentro)
        exc, gab = (dentro, None) if interno else (0.0, 2 * dentro)
        if justa:
            x_esq, x_dir = m0, m1
        elif secao:
            x_dir = max(m1 + lateral, dentro + e.borda_horizontal_mm)
            x_esq = m0 - lateral
            if not interno:
                x_esq = min(x_esq, -dentro - e.borda_horizontal_mm)
        else:
            x_dir = dentro + e.borda_horizontal_mm
            # só a alma, só por dentro: a chapa passa das costas o assento do filete (2 pernas)
            x_esq = (
                -(tw / 2 + 2 * e.perna_solda_mm) if interno else -(dentro + e.borda_horizontal_mm)
            )
    bordas = tuple(min(x - x_esq, x_dir - x) for x in linhas)
    return Geometria(linhas, x_esq, x_dir, exc, gab, u, bordas)


def topo_da_chapa(e: EntradaChapaDeCabeca) -> float:
    """O topo da chapa medido do topo da viga (mm, para baixo): centrada na altura da viga (só a
    alma) ou a sobra acima da mesa (alma e mesas, negativo ou zero)."""
    perfil = _perfil(e)
    if e.cobertura == COBRE_SECAO:
        return -_sobras(e)[0]
    return (perfil.altura_mm - e.altura_mm) / 2


def soldas(e: EntradaChapaDeCabeca) -> Soldas:
    """Os filetes que a chapa recebe: só onde ela dá assento (sobra pelo menos uma perna)."""
    perfil = _perfil(e)
    d, tw, tf = perfil.altura_mm, perfil.espessura_alma_mm, perfil.espessura_mesa_mm
    g = geometria(e)
    secao = e.cobertura == COBRE_SECAO
    costas = g.u and g.x_esq <= -tw / 2 - e.perna_solda_mm + 1e-9
    filetes = 2 if (not g.u or costas) else 1
    if secao:
        ini, fim = tf, d - tf
    else:
        y0 = topo_da_chapa(e)
        ini, fim = max(y0, tf), min(y0 + e.altura_mm, d - tf)
    extensao, _ = _sobras(e)
    m1 = mesas_x(e)[1]
    fora = secao and extensao >= e.perna_mesa_mm - 1e-9
    pontas = secao and g.x_dir >= m1 + e.perna_mesa_mm - 1e-9
    if not g.u:
        pontas = pontas and -g.x_esq >= m1 + e.perna_mesa_mm - 1e-9
    return Soldas(filetes, ini, fim, costas, secao, fora, pontas)


def faces_das_mesas(e: EntradaChapaDeCabeca) -> tuple[float, ...]:
    """As faces das mesas (y do topo da viga) que levam filete na chapa: as de dentro sempre (alma
    e mesas); as de fora só quando a chapa sobra além da mesa o bastante para o filete assentar."""
    perfil = _perfil(e)
    d, tf = perfil.altura_mm, perfil.espessura_mesa_mm
    s = soldas(e)
    if not s.mesas_dentro:
        return ()
    return (0.0, tf, d - tf, d) if s.mesas_fora else (tf, d - tf)


def furos(e: EntradaChapaDeCabeca) -> list[tuple[float, float]]:
    """O centro de cada furo (x do eixo da alma, y do topo da viga)."""
    g = geometria(e)
    y0 = topo_da_chapa(e) + e.borda_vertical_mm
    return [(x, y0 + k * e.passo_mm) for x in g.linhas_x for k in range(e.n_por_linha)]


def obstaculos(e: EntradaChapaDeCabeca) -> list[tuple[str, tuple[float, float, float, float]]]:
    """O que fica do lado da viga, na face da chapa: a alma, as mesas e os filetes, como
    retângulos (x0, y0, x1, y1) com as pernas das soldas somadas às faces soldadas."""
    perfil = _perfil(e)
    d, tw, tf = perfil.altura_mm, perfil.espessura_alma_mm, perfil.espessura_mesa_mm
    s = soldas(e)
    a, am = e.perna_solda_mm, e.perna_mesa_mm
    m0, m1 = mesas_x(e)
    u = perfil.familia.startswith("U")
    costas = a if (u and s.costas and s.mesas_dentro) else 0.0  # o filete das costas, inteiro
    alma_x0 = -tw / 2 - (a if (not u or s.costas) else 0.0)
    alma = (alma_x0, s.alma_ini, tw / 2 + a, s.alma_fim)
    nua = (-tw / 2 - (costas if u else 0.0), tf, tw / 2, d - tf)
    ponta = am if s.pontas else 0.0
    fora = am if s.mesas_fora else 0.0
    dentro = am if s.mesas_dentro else 0.0
    x0 = m0 - (costas if u else ponta)
    x1 = m1 + ponta
    return [
        ("a alma e o filete da alma", alma),
        ("a alma", nua),
        ("a mesa de cima e os filetes dela", (x0, -fora, x1, tf + dentro)),
        ("a mesa de baixo e os filetes dela", (x0, d - tf - dentro, x1, d + fora)),
    ]


def _distancia(p: tuple[float, float], r: tuple[float, float, float, float]) -> float:
    dx = max(r[0] - p[0], 0.0, p[0] - r[2])
    dy = max(r[1] - p[1], 0.0, p[1] - r[3])
    return math.hypot(dx, dy)


def folga_da_porca(e: EntradaChapaDeCabeca, linha_x: float) -> tuple[float, str]:
    """Do centro do furo mais apertado da linha até o obstáculo mais perto (mm) e qual é."""
    melhor, nome = math.inf, ""
    for p in furos(e):
        if abs(p[0] - linha_x) > 1e-9:
            continue
        for rotulo, ret in obstaculos(e):
            dist = _distancia(p, ret)
            if dist < melhor:
                melhor, nome = dist, rotulo
    return melhor, nome


def validar(e: EntradaChapaDeCabeca) -> None:
    if e.norma not in ("NBR8800_2024", "NBR8800_2008"):
        raise LigacaoInvalida("Escolha a ABNT NBR 8800:2008 ou a 2025.")
    _perfil(e)
    for aco in (e.aco_viga, e.aco_apoio, e.aco_chapa):
        if aco not in bc.ACOS:
            raise LigacaoInvalida(f"Aço desconhecido: {aco!r}.")
    if e.apoio not in APOIOS:
        raise LigacaoInvalida(f"Apoio desconhecido: {e.apoio!r}.")
    if e.parafuso not in bc.PARAFUSOS or e.grau not in bc.GRAUS:
        raise LigacaoInvalida("Escolha o parafuso e o grau da lista.")
    if e.eletrodo not in sd.ELETRODOS:
        raise LigacaoInvalida(f"Eletrodo desconhecido: {e.eletrodo!r}.")
    if e.n_por_linha < 1:
        raise LigacaoInvalida("Cada linha precisa de pelo menos um parafuso.")
    for nome, valor in (
        ("espessura da chapa", e.t_chapa_mm),
        ("espessura do apoio", e.t_apoio_mm),
        ("perna da solda", e.perna_solda_mm),
        ("distância à borda vertical", e.borda_vertical_mm),
        ("gabarito", e.gabarito_mm),
        ("distância à borda lateral", e.borda_horizontal_mm),
        ("distância da alma ao furo", e.distancia_alma_mm),
        ("passo", e.passo_mm if e.n_por_linha > 1 else 1.0),
    ):
        if not valor > 0:
            raise LigacaoInvalida(f"A {nome} precisa ser maior que zero.")
    if e.v_sd_kN <= 0:
        raise LigacaoInvalida("Informe a força cortante de cálculo (positiva).")
    if e.cobertura not in COBERTURAS:
        raise LigacaoInvalida(f"Cobertura desconhecida: {e.cobertura!r}.")
    if e.arranjo_u not in ARRANJOS_U:
        raise LigacaoInvalida(f"Arranjo desconhecido: {e.arranjo_u!r}.")
    if e.tamanho not in TAMANHOS:
        raise LigacaoInvalida(f"Tamanho da chapa desconhecido: {e.tamanho!r}.")
    if e.cobertura == COBRE_SECAO:
        if e.extensao_mm < 0 or e.sobra_lateral_mm < 0 or e.perna_mesa_mm <= 0:
            raise LigacaoInvalida("Informe as sobras da chapa (≥ 0) e a perna da solda das mesas.")
        grupo = 2 * e.borda_vertical_mm + (e.n_por_linha - 1) * e.passo_mm
        if grupo > e.altura_mm + 1e-9:
            raise LigacaoInvalida(
                "Os parafusos não cabem na altura da chapa: diminua o passo, o número de "
                "parafusos ou a borda vertical."
            )
    g = geometria(e)
    if any(not g.x_esq < x < g.x_dir for x in g.linhas_x):
        if g.u and e.tamanho == TAMANHO_PERFIL:
            raise LigacaoInvalida(
                "Na chapa do tamanho do perfil não há chapa atrás da alma para a linha de fora: "
                "use os parafusos só por dentro do U ou a chapa maior que o perfil."
            )
        raise LigacaoInvalida(
            "Os parafusos ficam fora da chapa do tamanho do perfil: diminua o gabarito (ou a "
            "distância da alma ao furo) ou use a chapa maior que o perfil."
        )


def _cabe(nome: str, exigido: float, adotado: float, texto: str) -> Verificacao:
    status = "OK" if adotado >= exigido - 1e-9 else "NÃO OK"
    return Verificacao(nome, exigido, adotado, "mm", "detalhamento", texto, status=status,
                       tipo="limite")  # fmt: skip


def calcular(e: EntradaChapaDeCabeca) -> list[Verificacao]:
    """As verificações, na ordem do memorial (parafusos, chapa, solda, geometria)."""
    from core import ligacoes as lg

    validar(e)
    perfil = _perfil(e)
    g = geometria(e)
    sold = soldas(e)
    d, tw, tf = perfil.altura_mm, perfil.espessura_alma_mm, perfil.espessura_mesa_mm
    bf = perfil.largura_mm
    fy_v, fu_v = bc.ACOS[e.aco_viga]
    fy_c, fu_c = bc.ACOS[e.aco_chapa]
    _, fu_a = bc.ACOS[e.aco_apoio]
    par = bc.dados_parafuso(e.parafuso)
    db, dh, emin = float(par["d_b"]), float(par["d_h"]), float(par["e_min"])
    dhl = dh + bc.folga_do_furo(e.norma, e.furo_com_broca)
    n, s, tp = e.n_por_linha, e.passo_mm, e.t_chapa_mm
    hp, v = e.altura_mm, e.v_sd_kN
    secao = e.cobertura == COBRE_SECAO
    linhas_de_furos = len(g.linhas_x)
    total = linhas_de_furos * n
    excentrico = g.excentricidade > 0
    m_kNmm = v * g.excentricidade
    borda_inferior = hp - e.borda_vertical_mm - (n - 1) * s
    linhas: list[Verificacao] = []
    # ------------------------------------------------------------------ parafusos
    fv = bc.resist_corte(db, e.grau, e.norma, e.rosca_no_plano, 1)
    if excentrico:
        coords = [(0.0, k * s) for k in range(n)]
        f_max = bc.grupo_excentrico_elastico(coords, V=v, M=m_kNmm / 1000)["R_max"]
        texto_corte = (
            f"{total} parafusos {e.parafuso} {e.grau} numa linha dentro do U, a e = "
            f"{_n(g.excentricidade, 1)} mm do eixo da alma: M = V·e = {_n(m_kNmm / 1000, 3)} kN·m "
            "no grupo (método elástico), parafuso mais solicitado"
        )
    else:
        f_max = v / total
        texto_corte = (
            f"{total} parafusos {e.parafuso} {e.grau} ({linhas_de_furos} linhas × {n}), V/n = "
            f"{_n(v)}/{total}"
        )
    linhas.append(
        Verificacao(
            "Parafusos: corte",
            f_max,
            fv,
            "kN",
            "NBR 8800 6.3.3.2",
            f"{texto_corte}; um plano de corte, rosca "
            f"{'no' if e.rosca_no_plano else 'fora do'} plano",
        )
    )
    topo = bc.resist_contato(db, tp, fu_c, bc.lf_borda(e.borda_vertical_mm, dh), e.norma)
    internos = bc.resist_contato(db, tp, fu_c, bc.lf_entre_furos(s, dh), e.norma) if n > 1 else 0.0
    no_apoio = bc.resist_contato(db, e.t_apoio_mm, fu_a, None, e.norma)
    if excentrico:
        linhas.append(
            Verificacao(
                "Contato e rasgamento na chapa",
                f_max,
                min(topo, internos) if n > 1 else topo,
                "kN",
                "NBR 8800 6.3.3.3",
                "o parafuso mais solicitado contra o menor contato da linha (o de cima rasga até o "
                f"topo, ℓ_f = {_n(bc.lf_borda(e.borda_vertical_mm, dh), 1)} mm); t = {_n(tp)} mm",
            )
        )
        linhas.append(
            Verificacao(
                "Contato no apoio",
                f_max,
                no_apoio,
                "kN",
                "NBR 8800 6.3.3.3",
                f"t = {_n(e.t_apoio_mm)} mm, sem borda na direção da força: 2,4·d_b·t·f_u/γ_a2",
            )
        )
    else:
        linhas.append(
            Verificacao(
                "Contato e rasgamento na chapa",
                v,
                linhas_de_furos * (topo + (n - 1) * internos),
                "kN",
                "NBR 8800 6.3.3.3",
                f"força para baixo: o furo de cima rasga até o topo da chapa (ℓ_f = "
                f"{_n(bc.lf_borda(e.borda_vertical_mm, dh), 1)} mm), os outros até o furo de cima "
                f"(ℓ_f = {_n(s - dh, 1)} mm); t = {_n(tp)} mm; somados nas {linhas_de_furos} linhas",
            )
        )
        linhas.append(
            Verificacao(
                "Contato no apoio",
                v,
                total * no_apoio,
                "kN",
                "NBR 8800 6.3.3.3",
                f"t = {_n(e.t_apoio_mm)} mm ({APOIOS[e.apoio].split(' (')[0].lower()}), sem borda "
                "na direção da força: 2,4·d_b·t·f_u/γ_a2 por furo",
            )
        )
    # ------------------------------------------------------------------ chapa
    ag = linhas_de_furos * hp * tp
    anv = linhas_de_furos * (hp - n * dhl) * tp
    secoes = "a seção vertical pela linha" if linhas_de_furos == 1 else "as duas seções verticais"
    linhas.append(
        Verificacao(
            "Chapa: escoamento por cisalhamento",
            v,
            0.60 * fy_c * ag / GAMMA_A1 / 1000,
            "kN",
            "NBR 8800 6.5.5 a)",
            f"{secoes} de furos, A_g = {linhas_de_furos}·{_n(hp, 0)}·{_n(tp)} mm²",
        )
    )
    linhas.append(
        Verificacao(
            "Chapa: ruptura por cisalhamento",
            v,
            0.60 * fu_c * anv / GAMMA_A2 / 1000,
            "kN",
            "NBR 8800 6.5.5 b)",
            f"A_nv = {linhas_de_furos}·({_n(hp, 0)} − {n}·{_n(dhl, 1)})·{_n(tp)} = "
            f"{_n(anv, 0)} mm²",
        )
    )
    agv = (e.borda_vertical_mm + (n - 1) * s) * tp
    anv_b = agv - (n - 0.5) * dhl * tp
    blocos = 0.0
    for borda in g.bordas:
        ant = max(borda - 0.5 * dhl, 0.0) * tp
        blocos += bc.resist_colapso_rasgamento(agv, anv_b, ant, fy_c, fu_c, e.norma)
    linhas.append(
        Verificacao(
            "Chapa: colapso por rasgamento",
            v,
            blocos,
            "kN",
            "NBR 8800 6.5.6",
            f"{linhas_de_furos} bloco(s), um por linha, até a borda lateral mais próxima ("
            + "; ".join(f"{_n(b, 1)} mm" for b in g.bordas)
            + f"): A_gv = {_n(agv, 0)}, A_nv = {_n(anv_b, 0)} mm² cada; C_ts = 1,0",
        )
    )
    if excentrico:
        linhas.append(
            Verificacao(
                "Chapa: flexão no plano (M = V·e)",
                m_kNmm / 1000,
                fy_c * tp * hp**2 / 4 / GAMMA_A1 / 1e6,
                "kN·m",
                "NBR 8800 5.4.2 (seção retangular, Z = t·h²/4)",
                f"a chapa entre a alma e a linha de parafusos, e = {_n(g.excentricidade, 1)} mm",
            )
        )
    # ------------------------------------------------------------------ solda da alma na chapa
    nf = sold.filetes_alma
    comprimento = sold.alma_fim - sold.alma_ini - 2 * e.perna_solda_mm
    if comprimento <= 0:
        raise LigacaoInvalida("A chapa é baixa demais para a solda na alma.")
    f_v = v / (nf * comprimento)
    f_m = 6 * m_kNmm / (nf * comprimento**2) if excentrico else 0.0
    f_mm = math.hypot(f_v, f_m)
    r_mm = lg.resistencia_filete_por_mm(e.perna_solda_mm, e.eletrodo)
    if nf == 2:
        nome_solda = "Solda da alma na chapa (dois filetes)"
        lados = "dos dois lados da alma"
        formula = "√((V/2ℓ_w)² + (3·M/ℓ_w²)²) com M = V·e" if excentrico else "V/(2·ℓ_w)"
    else:
        nome_solda = "Solda da alma na chapa (um filete, por dentro do U)"
        lados = (
            "só por dentro do U (a chapa rente às costas da alma não dá assento para o filete de "
            "fora)"
        )
        formula = "√((V/ℓ_w)² + (6·M/ℓ_w²)²) com M = V·e" if excentrico else "V/ℓ_w"
    linhas.append(
        Verificacao(
            nome_solda,
            f_mm * 10,
            r_mm * 10,
            "kN/cm",
            lg._ref_metal_da_solda(e.norma),
            f"filete de {_n(e.perna_solda_mm, 0)} mm {lados}, comprimento efetivo ℓ_w = "
            f"{_n(comprimento, 0)} mm (a altura soldada menos 2 pernas), {e.eletrodo}; "
            + formula
            + (
                "; a cortante vai toda pela alma (os filetes das mesas não contam)" if secao else ""
            ),
        )
    )
    linhas.append(
        Verificacao(
            "Alma da viga junto à solda: escoamento por cisalhamento",
            v,
            0.60 * fy_v * tw * comprimento / GAMMA_A1 / 1000,
            "kN",
            "NBR 8800 6.5.5 a)",
            f"0,60·f_y·t_w·ℓ_w/γ_a1, t_w = {_n(tw)} mm, ℓ_w = {_n(comprimento, 0)} mm",
        )
    )
    linhas.append(
        Verificacao(
            "Alma da viga junto à solda: ruptura por cisalhamento",
            v,
            0.60 * fu_v * tw * comprimento / GAMMA_A2 / 1000,
            "kN",
            "NBR 8800 6.5.5 b)",
            "0,60·f_u·t_w·ℓ_w/γ_a2",
        )
    )
    linhas.append(
        Verificacao(
            "Metal-base da chapa junto à solda",
            nf * f_mm * 10,
            0.60 * fy_c * tp / GAMMA_A1 / 1000 * 10,
            "kN/cm",
            "NBR 8800 6.5.5 a)",
            (f"os {nf} filetes descarregam na chapa: {nf}·f" if nf > 1 else "f")
            + f" ≤ 0,60·f_y·t_p/γ_a1, t_p = {_n(tp)} mm",
        )
    )
    linhas.extend(
        lg._limites_do_filete(e.perna_solda_mm, min(tw, tp), None, comprimento, norma=e.norma)
    )
    if secao:
        linhas.extend(
            lg._limites_do_filete(e.perna_mesa_mm, min(tf, tp), None, bf, "das mesas", e.norma)
        )
    # ------------------------------------------------------------------ geometria
    alma_livre = d - 2 * tf
    if not secao:
        usual = hp >= 0.5 * alma_livre
        linhas.append(
            Verificacao(
                "Altura da chapa ≥ metade da alma",
                0.5 * alma_livre,
                hp,
                "mm",
                "AISC Manual, Parte 10 (ligação flexível por chapa de cabeça)",
                "a chapa pega pelo menos metade da altura livre da alma (estabilidade da ponta da "
                "viga)"
                if usual
                else "chapa curta: a ponta da viga pode girar ou flambar; aumente a altura da chapa",
                status="OK" if usual else "ALERTA",
                tipo="limite",
            )
        )
    # a porca (ou a cabeça) do lado da viga: gira num círculo de raio s/√3, sem folga para a chave
    sext = sextavado_mm(e.parafuso)
    raio = raio_da_porca(e.parafuso)
    medida = (
        f"porca/cabeça sextavada pesada de {_n(sext, 1)} mm entre faces: ao girar, varre um "
        f"círculo de raio {_n(raio, 1)} mm (metade da medida entre cantos, sem folga para a chave)"
    )
    grupos: list[tuple[str, list[float]]]
    if g.u:
        grupos = [("Parafuso dentro do U: a porca cabe", [x for x in g.linhas_x if x > 0])]
        grupos.append(("Parafuso por fora do U: a porca cabe", [x for x in g.linhas_x if x < 0]))
    else:
        grupos = [("Parafusos entre as mesas: a porca cabe", list(g.linhas_x))]
    for nome, xs in grupos:
        if not xs:
            continue
        folga, obst = min(folga_da_porca(e, x) for x in xs)
        linhas.append(
            _cabe(
                nome,
                raio,
                folga,
                f"{medida}; do centro do furo mais apertado até {obst}: {_n(folga, 1)} mm",
            )
        )
    linhas.extend(
        Verificacao(
            v_.nome,
            v_.solicitante,
            v_.resistente,
            v_.unidade,
            v_.referencia,
            v_.formula,
            status=v_.status,
            tipo="limite",
        )
        for v_ in bc.disposicoes_construtivas(
            db,
            dh,
            emin,
            tp,
            min(e.borda_vertical_mm, borda_inferior),
            s if n > 1 else 0.0,
            g=g.gabarito,
            e_v=min(g.bordas),
        )
    )
    if secao:
        linhas.append(
            Verificacao(
                "Rotação: chapa soldada também nas mesas",
                None,
                None,
                "-",
                "NBR 8800 6.1.2 (classificação das ligações)",
                "com as mesas soldadas na chapa, a ponta da viga quase não gira: a ligação fica "
                "semirrígida ou rígida e passa momento ao apoio. Esta verificação considera só a "
                "cortante; se a viga foi calculada rotulada, prefira a chapa só na alma; se o "
                "momento existe, verifique em Ligação rígida",
                status="ALERTA",
                tipo="limite",
            )
        )
    fina = tp <= ESPESSURA_USUAL_MAX_MM + 1e-9
    largo = g.u or (g.gabarito or 0.0) >= GABARITO_USUAL_MIN_MM
    criterio = "t_p até 10 mm" + ("" if g.u else ", g a partir de 90 mm")
    linhas.append(
        Verificacao(
            "Flexibilidade: chapa fina" + ("" if g.u else " e gabarito largo"),
            None,
            None,
            "-",
            "AISC Manual, Parte 10 (ligação flexível por chapa de cabeça)",
            f"t_p = {_n(tp, 1)} mm"
            + ("" if g.u else f" e g = {_n(e.gabarito_mm, 0)} mm")
            + (
                f" dentro da faixa usual ({criterio}): a chapa deforma e a ligação gira como "
                "rotulada"
                if fina and largo
                else f" fora da faixa usual ({criterio}): a ligação fica rígida demais para "
                "rotulada; confira a rotação ou afine a chapa"
            ),
            status="OK" if fina and largo else "ALERTA",
            tipo="limite",
        )
    )
    return linhas


# ---------------------------------------------------------------------------------------------
# Desenho (o mesmo na página e no memorial): vista lateral, vista frontal (corte A-A) e vista
# superior, as três na mesma escala e alinhadas (a lateral e a frontal pela altura, a superior
# embaixo da lateral pelo comprimento).
# ---------------------------------------------------------------------------------------------
LARGURA_DESENHO, ALTURA_DESENHO = 980.0, 560.0
_LINHA = "#1e293b"
_ALMA = "#f1f5f9"
_SECAO = "#94a3b8"
_CHAPA = "#bfdbfe"
_APOIO = "#e2e8f0"
_SOLDA = "#b91c1c"
_PARAFUSO = "#334155"
_COTA = "#475569"
_FORCA = "#b45309"
_EIXO = "#64748b"
Item = c3.Poligono2D | c3.Linha2D | c3.Seta2D | c3.Etiqueta2D
Ponto = tuple[float, float]


def _retangulo(x0: float, y0: float, x1: float, y1: float, cor: str, contorno: str = _LINHA,
               largura: float = 1.6, opacidade: float = 1.0) -> c3.Poligono2D:  # fmt: skip
    return c3.Poligono2D(((x0, y0), (x1, y0), (x1, y1), (x0, y1)), cor, contorno, largura,
                         opacidade)  # fmt: skip


def _hachura(x0: float, y0: float, x1: float, y1: float, passo: float = 7.0) -> list[c3.Linha2D]:
    """Linhas a 45° dentro do retângulo (em pixels): a seção cortada."""
    x0, x1 = min(x0, x1), max(x0, x1)
    y0, y1 = min(y0, y1), max(y0, y1)
    saida: list[c3.Linha2D] = []
    c = x0 - (y1 - y0)
    while c < x1:
        # a reta x − y = c − y0 ... no retângulo: x = c + (y − y0)
        pontos: list[Ponto] = []
        for y in (y0, y1):
            x = c + (y - y0)
            if x0 - 1e-9 <= x <= x1 + 1e-9:
                pontos.append((x, y))
        for x in (x0, x1):
            y = y0 + (x - c)
            if y0 - 1e-9 <= y <= y1 + 1e-9:
                pontos.append((x, y))
        if len(pontos) >= 2:
            pontos.sort()
            saida.append(c3.Linha2D(pontos[0], pontos[-1], "#64748b", 0.6))
        c += passo
    return saida


def _hexagono(centro: Ponto, raio: float, cor: str) -> c3.Poligono2D:
    pontos = tuple(
        (centro[0] + raio * math.cos(math.pi / 3 * k), centro[1] + raio * math.sin(math.pi / 3 * k))
        for k in range(6)
    )
    return c3.Poligono2D(pontos, cor, cor, 1.2, 0.35)


def _triangulo(a: Ponto, b: Ponto, c: Ponto) -> c3.Poligono2D:
    return c3.Poligono2D((a, b, c), _SOLDA, _SOLDA, 0.8)


def _texto_do_quadro(e: EntradaChapaDeCabeca, g: Geometria, s: Soldas) -> list[str]:
    secao = e.cobertura == COBRE_SECAO
    total = len(g.linhas_x) * e.n_por_linha
    if secao:
        cobre = "alma e mesas · chapa " + (
            "do tamanho do perfil" if e.tamanho == TAMANHO_PERFIL else "maior que o perfil"
        )
    else:
        cobre = "só a alma"
    arranjo = ""
    if g.u:
        arranjo = " · dentro do U" if e.arranjo_u == U_INTERNO else " · por dentro e por fora do U"
    chapa = (
        f"{cobre}{arranjo} · chapa {_n(e.t_chapa_mm, 1)} × {_n(g.x_dir - g.x_esq, 0)} × "
        f"{_n(e.altura_mm, 0)} mm ({e.aco_chapa}) · {total} parafusos {e.parafuso} {e.grau}"
    )
    if s.todo_contorno:
        solda = (
            f"solda em todo o contorno: filetes de {_n(e.perna_solda_mm, 0)} mm na alma e de "
            f"{_n(e.perna_mesa_mm, 0)} mm nas mesas e nas pontas ({e.eletrodo})"
        )
    else:
        alma = "nos dois lados da alma" if s.filetes_alma == 2 else "por dentro da alma"
        solda = f"filetes de {_n(e.perna_solda_mm, 0)} mm {alma}"
        if s.mesas_dentro:
            faces = ["por dentro das mesas"]
            if s.mesas_fora:
                faces.append("por fora")
            if s.pontas:
                faces.append("nas pontas")
            solda += f" e de {_n(e.perna_mesa_mm, 0)} mm nas mesas ({', '.join(faces)})"
        solda += f" ({e.eletrodo})"
        if secao and e.tamanho == TAMANHO_PERFIL:
            solda += "; bordas rentes sem filete"
    apoio = f"apoio: {APOIOS[e.apoio].split(' (')[0].lower()}, t = {_n(e.t_apoio_mm, 1)} mm"
    return [chapa, f"{solda} · {apoio}. Cotas em mm."]


def desenho(e: EntradaChapaDeCabeca) -> c3.Desenho2D:
    """À esquerda, a vista lateral (o apoio, a chapa e a ponta da viga com as soldas e os
    parafusos) e, embaixo dela, a vista superior; à direita, a vista frontal da chapa (corte A-A)
    com a seção cortada, as soldas, os furos com a porca, as cotas e o símbolo da solda; o quadro
    dos dados embaixo."""
    perfil = _perfil(e)
    d, tw, tf = perfil.altura_mm, perfil.espessura_alma_mm, perfil.espessura_mesa_mm
    g = geometria(e)
    sold = soldas(e)
    hp, tp = e.altura_mm, e.t_chapa_mm
    db = float(bc.dados_parafuso(e.parafuso)["d_b"])
    dh = float(bc.dados_parafuso(e.parafuso)["d_h"])
    sext = sextavado_mm(e.parafuso)
    raio_porca = raio_da_porca(e.parafuso)
    y_chapa = topo_da_chapa(e)
    secao = e.cobertura == COBRE_SECAO
    a, am = e.perna_solda_mm, e.perna_mesa_mm
    m0, m1 = mesas_x(e)
    itens: list[Item] = []
    # ---- escala única
    y_top, y_bot = min(0.0, y_chapa), max(d, y_chapa + hp)
    x_min, x_max = min(g.x_esq, m0), max(g.x_dir, m1)
    span_y, span_x = y_bot - y_top, x_max - x_min
    esc = min(300 / span_y, 160 / span_x, 3.0)
    t_apoio = max(e.t_apoio_mm, 6.0)
    k_cabeca, k_porca = 0.62 * db, db
    ponta_rosca = 0.35 * db
    comprimento = max(380 / esc - t_apoio - tp - k_porca - ponta_rosca, 0.8 * d)
    x0 = 46.0 + (t_apoio + k_porca + ponta_rosca) * esc
    y0 = 104.0 - y_top * esc  # o topo da viga
    minimo = 3.5 / esc  # o menor filete desenhado (em mm), para aparecer

    def L(x: float, y: float) -> Ponto:  # x da face do apoio (viga para a direita), y do topo
        return (x0 + x * esc, y0 + y * esc)

    # ===================================================================== vista lateral
    itens.append(c3.Etiqueta2D(16, 22, "Ligação flexível por chapa de cabeça", "#1f2328", 14.0,
                               "bold", False, "start"))  # fmt: skip
    itens.append(c3.Etiqueta2D(16, 42, "Vista lateral", "#1f2328", 12.0, "bold", False, "start"))
    itens.append(_retangulo(*L(-t_apoio, y_top - 26 / esc), *L(0, y_bot + 26 / esc), _APOIO))
    itens.append(_retangulo(*L(0, y_chapa), *L(tp, y_chapa + hp), _CHAPA))
    # a viga, com a quebra na ponta direita
    xf = tp + comprimento
    zig = [(xf, 0.0), (xf, 0.38 * d), (xf - 6 / esc, 0.46 * d), (xf + 6 / esc, 0.54 * d),
           (xf, 0.62 * d), (xf, d)]  # fmt: skip
    itens.append(c3.Poligono2D((L(tp, 0), *(L(*p) for p in zig), L(tp, d)), _ALMA, _LINHA, 1.6))
    for y in (tf, d - tf):
        itens.append(c3.Linha2D(L(tp, y), L(xf, y), _LINHA, 1.0))
    # as soldas vistas de lado: o filete da alma (faixa) e os das mesas (triângulos na quina)
    aa, aam = max(a, minimo), max(am, minimo)
    itens.append(c3.Poligono2D((L(tp, sold.alma_ini + a), L(tp + aa, sold.alma_ini + a),
                                L(tp + aa, sold.alma_fim - a), L(tp, sold.alma_fim - a)),
                               _SOLDA, _SOLDA, 0.6, 0.85))  # fmt: skip
    if sold.mesas_dentro:
        for y, sinal in ((tf, 1), (d - tf, -1)):
            itens.append(_triangulo(L(tp, y), L(tp + aam, y), L(tp, y + sinal * aam)))
    if sold.mesas_fora:
        for y, sinal in ((0.0, -1), (d, 1)):
            itens.append(_triangulo(L(tp, y), L(tp + aam, y), L(tp, y + sinal * aam)))
    # os parafusos: a porca do lado do apoio, a cabeça do lado da viga
    for k in range(e.n_por_linha):
        y = y_chapa + e.borda_vertical_mm + k * e.passo_mm
        itens.append(_retangulo(*L(-t_apoio - k_porca - ponta_rosca, y - db / 2),
                                *L(tp + k_cabeca, y + db / 2), _PARAFUSO, _PARAFUSO, 0.5))  # fmt: skip
        itens.append(_retangulo(*L(tp, y - sext / 2), *L(tp + k_cabeca, y + sext / 2), _PARAFUSO,
                                _LINHA, 0.8))  # fmt: skip
        itens.append(_retangulo(*L(-t_apoio - k_porca, y - sext / 2), *L(-t_apoio, y + sext / 2),
                                _PARAFUSO, _LINHA, 0.8))  # fmt: skip
        itens.append(c3.Linha2D(L(-t_apoio - k_porca - ponta_rosca - 4 / esc, y),
                                L(tp + k_cabeca + 4 / esc, y), _EIXO, 0.6, "6 3"))  # fmt: skip
    # a força e o corte A-A
    xa = L(tp + comprimento * 0.6, 0)[0]
    itens.append(c3.Seta2D((xa, L(0, y_top)[1] - 50), (xa, L(0, 0)[1] - 3), _FORCA, 2.6, 12.0))
    itens.append(c3.Etiqueta2D(xa + 8, L(0, y_top)[1] - 30, f"V_Sd = {_n(e.v_sd_kN, 1)} kN",
                               _FORCA, 11.0, "bold", False, "start"))  # fmt: skip
    x_corte = L(tp + max(aa, aam) + 8 / esc + k_cabeca, 0)[0]
    y_c0, y_c1 = L(0, y_top)[1] - 18, L(0, y_bot)[1] + 18
    itens.append(c3.Linha2D((x_corte, y_c0), (x_corte, y_c1), _EIXO, 1.0, "10 3 2 3"))
    for y_ in (y_c0, y_c1):
        itens.append(c3.Seta2D((x_corte, y_), (x_corte - 16, y_), _COTA, 1.4, 7.0))
        itens.append(c3.Etiqueta2D(x_corte + 8, y_ + 4, "A", _COTA, 11.0, "bold", False, "start"))
    itens.append(c3.Etiqueta2D(*L(tp + comprimento / 2, d / 2), e.perfil, _COTA, 11.0,
                               fundo=False))  # fmt: skip
    base_lateral = L(0, y_bot)[1] + 26
    # os nomes: o do apoio em cima dele; o da chapa embaixo, com chamada
    y_nome = base_lateral + 16
    topo_apoio = L(-t_apoio, y_top - 26 / esc)
    itens.append(c3.Etiqueta2D(topo_apoio[0], topo_apoio[1] - 10,
                               "apoio: " + APOIOS[e.apoio].split(" (")[0].lower(), _COTA, 10.0,
                               "normal", False, "start"))  # fmt: skip
    pe_chapa = L(tp / 2, y_chapa + hp)
    itens.append(c3.Linha2D(pe_chapa, (pe_chapa[0], y_nome - 11), _COTA, 0.8))
    itens.append(c3.Etiqueta2D(pe_chapa[0] + 4, y_nome, f"chapa t = {_n(tp, 1)} mm", _COTA, 10.0,
                               "normal", False, "start"))  # fmt: skip

    # ===================================================================== vista superior
    yp_titulo = base_lateral + 46
    itens.append(c3.Etiqueta2D(16, yp_titulo, "Vista superior", "#1f2328", 12.0, "bold", False,
                               "start"))  # fmt: skip
    zp0 = yp_titulo + 22 + 14

    def P(x: float, z: float) -> Ponto:  # x da face do apoio, z como o x da vista frontal
        return (x0 + x * esc, zp0 + (z - x_min) * esc)

    itens.append(_retangulo(*P(-t_apoio, x_min - 14 / esc), *P(0, x_max + 14 / esc), _APOIO))
    itens.append(_retangulo(*P(0, g.x_esq), *P(tp, g.x_dir), _CHAPA))
    zigp = [(xf, m0), (xf, m0 + 0.38 * (m1 - m0)), (xf - 6 / esc, m0 + 0.46 * (m1 - m0)),
            (xf + 6 / esc, m0 + 0.54 * (m1 - m0)), (xf, m0 + 0.62 * (m1 - m0)), (xf, m1)]  # fmt: skip
    itens.append(c3.Poligono2D((P(tp, m0), *(P(*p) for p in zigp), P(tp, m1)), _ALMA, _LINHA, 1.6))
    for z in (-tw / 2, tw / 2):  # a alma, escondida embaixo da mesa
        if abs(z - m0) > 1e-6:
            itens.append(c3.Linha2D(P(tp, z), P(xf, z), _COTA, 0.9, "6 4"))
    if sold.mesas_fora:  # o filete de cima da mesa, visto de cima
        itens.append(c3.Poligono2D((P(tp, m0), P(tp + aam, m0), P(tp + aam, m1), P(tp, m1)),
                                   _SOLDA, _SOLDA, 0.6, 0.85))  # fmt: skip
    if sold.pontas:
        itens.append(_triangulo(P(tp, m1), P(tp + aam, m1), P(tp, m1 + aam)))
        if not g.u:
            itens.append(_triangulo(P(tp, m0), P(tp + aam, m0), P(tp, m0 - aam)))
    if g.u and sold.costas:
        itens.append(_triangulo(P(tp, m0), P(tp + aa, m0), P(tp, m0 - aa)))
    for x in g.linhas_x:
        itens.append(_retangulo(*P(-t_apoio - k_porca - ponta_rosca, x - db / 2),
                                *P(tp + k_cabeca, x + db / 2), _PARAFUSO, _PARAFUSO, 0.5))  # fmt: skip
        escondido = m0 < x < m1
        itens.append(_retangulo(*P(tp, x - sext / 2), *P(tp + k_cabeca, x + sext / 2), _PARAFUSO,
                                _LINHA, 0.8, 0.45 if escondido else 1.0))  # fmt: skip
        itens.append(_retangulo(*P(-t_apoio - k_porca, x - sext / 2), *P(-t_apoio, x + sext / 2),
                                _PARAFUSO, _LINHA, 0.8))  # fmt: skip
        itens.append(c3.Linha2D(P(-t_apoio - k_porca - ponta_rosca - 4 / esc, x),
                                P(tp + k_cabeca + 4 / esc, x), _EIXO, 0.6, "6 3"))  # fmt: skip
    if g.u:
        itens.append(c3.Etiqueta2D(P(xf, m0)[0] + 10, P(0, m0)[1] + 4, "costas da alma", _COTA,
                                   9.5, "normal", False, "start"))  # fmt: skip
        itens.append(c3.Etiqueta2D(P(xf, m1)[0] + 10, P(0, m1)[1] + 4, "ponta das mesas", _COTA,
                                   9.5, "normal", False, "start"))  # fmt: skip
    base_planta = P(0, x_max + 14 / esc)[1]

    # ===================================================================== vista frontal
    centro_f = 765.0
    xf0 = centro_f - (x_min + x_max) / 2 * esc

    def F(x: float, y: float) -> Ponto:  # x do eixo da alma, y do topo da viga
        return (xf0 + x * esc, y0 + y * esc)

    itens.append(c3.Etiqueta2D(centro_f, 42, "Vista frontal (corte A-A)", "#1f2328", 12.0, "bold",
                               False, "middle"))  # fmt: skip
    itens.append(_retangulo(*F(g.x_esq, y_chapa), *F(g.x_dir, y_chapa + hp), _CHAPA))
    pecas = [(m0, 0.0, m1, tf), (m0, d - tf, m1, d), (-tw / 2, tf, tw / 2, d - tf)]
    for x_a, y_a, x_b, y_b in pecas:
        p0, p1 = F(x_a, y_a), F(x_b, y_b)
        itens.append(_retangulo(*p0, *p1, _SECAO, _LINHA, 0.4))
        itens.extend(_hachura(*p0, *p1))
    contorno = [F(m0, 0), F(m1, 0), F(m1, tf)]
    if g.u:
        contorno += [F(tw / 2, tf), F(tw / 2, d - tf), F(m1, d - tf), F(m1, d), F(m0, d)]
    else:
        contorno += [F(tw / 2, tf), F(tw / 2, d - tf), F(m1, d - tf), F(m1, d), F(m0, d),
                     F(m0, d - tf), F(-tw / 2, d - tf), F(-tw / 2, tf), F(m0, tf)]  # fmt: skip
    for p, q in zip(contorno, contorno[1:] + contorno[:1], strict=False):
        itens.append(c3.Linha2D(p, q, _LINHA, 1.4))
    # as soldas (faixas da largura da perna)
    faixas: list[tuple[float, float, float, float]] = []
    yi, yf_ = sold.alma_ini + 0.0, sold.alma_fim + 0.0
    faixas.append((tw / 2, yi, tw / 2 + aa, yf_))
    if not g.u:
        faixas.append((-tw / 2 - aa, yi, -tw / 2, yf_))
    elif sold.costas:
        alto = (0.0, d) if secao else (yi, yf_)
        faixas.append((-tw / 2 - aa, alto[0], -tw / 2, alto[1]))
    if sold.mesas_dentro:
        trechos = [(tw / 2, m1)] if g.u else [(m0, -tw / 2), (tw / 2, m1)]
        for xa_, xb_ in trechos:
            faixas.append((xa_, tf, xb_, tf + aam))
            faixas.append((xa_, d - tf - aam, xb_, d - tf))
    if sold.mesas_fora:
        faixas.append((m0, -aam, m1, 0.0))
        faixas.append((m0, d, m1, d + aam))
    if sold.pontas:
        for y_a, y_b in ((0.0, tf), (d - tf, d)):
            faixas.append((m1, y_a, m1 + aam, y_b))
            if not g.u:
                faixas.append((m0 - aam, y_a, m0, y_b))
    for x_a, y_a, x_b, y_b in faixas:
        itens.append(_retangulo(*F(x_a, y_a), *F(x_b, y_b), _SOLDA, _SOLDA, 0.5, 0.9))
    # os furos e a porca que gira em volta
    obst = obstaculos(e)
    for p in furos(e):
        cabe = min(_distancia(p, r) for _, r in obst) >= raio_porca - 1e-9
        itens.append(_hexagono(F(*p), sext / 2 / math.cos(math.pi / 6) * esc,
                               _PARAFUSO if cabe else _SOLDA))  # fmt: skip
        itens.append(c3.circulo(F(*p), max(3.0, dh / 2 * esc), preenchimento="#ffffff",
                                contorno=_LINHA, largura=1.4, lados=20))  # fmt: skip
    # o símbolo da solda: a seta no filete da alma, a linha de referência e a perna
    y_ref = y0 + y_top * esc - 26
    x_quebra = F(x_min, 0)[0] - 18

    def _perto(r: tuple[float, float, float, float]) -> Ponto:
        p0, p1 = F(r[0], r[1]), F(r[2], r[3])
        return (min(max(x_quebra, p0[0]), p1[0]), min(max(y_ref, p0[1]), p1[1]))

    alvo = min((_perto(r) for r in faixas), key=lambda q: math.hypot(q[0] - x_quebra, q[1] - y_ref))
    itens.append(c3.Seta2D((x_quebra, y_ref), alvo, _COTA, 1.2, 8.0))
    x_ref0 = x_quebra - 74
    itens.append(c3.Linha2D((x_ref0, y_ref), (x_quebra, y_ref), _COTA, 1.2))
    m_t = x_ref0 + 30
    itens.append(c3.Poligono2D(((m_t, y_ref), (m_t, y_ref + 10), (m_t + 10, y_ref)), "#ffffff",
                               _COTA, 1.2))  # fmt: skip
    if sold.filetes_alma == 2:  # filete dos dois lados da alma
        itens.append(c3.Poligono2D(((m_t, y_ref), (m_t, y_ref - 10), (m_t + 10, y_ref)),
                                   "#ffffff", _COTA, 1.2))  # fmt: skip
    itens.append(c3.Etiqueta2D(m_t - 4, y_ref + 9, _n(a, 0), _COTA, 10.0, "normal", False, "end"))
    if sold.todo_contorno:
        itens.append(c3.circulo((x_quebra, y_ref), 4.5, preenchimento="#ffffff", contorno=_COTA,
                                largura=1.2, lados=16))  # fmt: skip
        nota = "todo o contorno"
    elif secao:
        nota = "alma e mesas"
    else:
        nota = "alma"
    if secao and abs(am - a) > 1e-9:
        nota += f" · mesas {_n(am, 0)}"
    itens.append(c3.Etiqueta2D(x_ref0, y_ref - 14, nota, _COTA, 9.5, "normal", False, "start"))

    # cotas horizontais: 1ª linha, a chapa e os furos (no U, as faces da alma também); 2ª linha,
    # a largura das mesas e as sobras da chapa
    def _linha_de_cotas(xs: list[float], y: float, nomes: dict[tuple[float, float], str]) -> None:
        pts = sorted({round(x, 6) for x in xs})
        for x_a, x_b in zip(pts, pts[1:], strict=False):
            itens.append(c3.Linha2D((F(x_a, 0)[0], y), (F(x_b, 0)[0], y), _COTA, 1.0))
            if (x_b - x_a) * esc < 15:  # a espessura da alma: pequena demais para o número
                continue
            rotulo = nomes.get((x_a, x_b), _n(x_b - x_a, 0))
            itens.append(c3.Etiqueta2D((F(x_a, 0)[0] + F(x_b, 0)[0]) / 2, y + 12, rotulo, _COTA,
                                       10.0))  # fmt: skip
        for x in pts:
            itens.append(c3.Linha2D((F(x, 0)[0], y - 5), (F(x, 0)[0], y + 5), _COTA, 1.0))

    y_ch = F(0, y_bot)[1] + 24
    faces_u = (-tw / 2, tw / 2) if g.u else ()
    nomes: dict[tuple[float, float], str] = {}
    if not g.u:
        nomes[(round(min(g.linhas_x), 6), round(max(g.linhas_x), 6))] = (
            f"g = {_n(g.gabarito or 0, 0)}"
        )
    _linha_de_cotas([g.x_esq, g.x_dir, *g.linhas_x, *faces_u], y_ch, nomes)
    y_leg = y_ch + 24
    if g.u:
        itens.append(c3.Etiqueta2D(F(0, 0)[0], y_ch + 26, f"t_w = {_n(tw, 1)}", _COTA, 9.5))
        y_leg += 10
    if g.x_esq < m0 - 0.5 or g.x_dir > m1 + 0.5:  # a chapa passa do perfil: as mesas e as sobras
        y_m = y_leg + 8
        _linha_de_cotas([g.x_esq, m0, m1, g.x_dir], y_m,
                        {(round(m0, 6), round(m1, 6)): f"b_f = {_n(m1 - m0, 0)}"})  # fmt: skip
        y_leg = y_m + 22
    # cotas verticais à direita: a chapa e os furos; à esquerda: a viga na chapa
    x_cd = F(x_max, 0)[0] + 22
    marcas = [y_chapa, y_chapa + e.borda_vertical_mm]
    marcas += [y_chapa + e.borda_vertical_mm + k * e.passo_mm for k in range(1, e.n_por_linha)]
    marcas.append(y_chapa + hp)
    for y_a, y_b in zip(marcas, marcas[1:], strict=False):
        itens.append(c3.Linha2D((x_cd, F(0, y_a)[1]), (x_cd, F(0, y_b)[1]), _COTA, 1.0))
        itens.append(c3.Etiqueta2D(x_cd + 6, (F(0, y_a)[1] + F(0, y_b)[1]) / 2, _n(y_b - y_a, 0),
                                   _COTA, 10.0, "normal", True, "start"))  # fmt: skip
    for y in marcas:
        itens.append(c3.Linha2D((x_cd - 5, F(0, y)[1]), (x_cd + 5, F(0, y)[1]), _COTA, 1.0))
    viga = sorted({round(y, 6) for y in (y_chapa, y_chapa + hp, 0.0, d)})
    if len(viga) > 2:  # a viga não tem a altura da chapa: a altura d e as diferenças
        x_ce = F(x_min, 0)[0] - 16
        for y_a, y_b in zip(viga, viga[1:], strict=False):
            itens.append(c3.Linha2D((x_ce, F(0, y_a)[1]), (x_ce, F(0, y_b)[1]), _COTA, 1.0))
            if (y_b - y_a) * esc >= 9:
                rotulo = f"d = {_n(d, 0)}" if (y_a, y_b) == (0.0, round(d, 6)) else _n(y_b - y_a, 0)
                itens.append(c3.Etiqueta2D(x_ce - 5, (F(0, y_a)[1] + F(0, y_b)[1]) / 2, rotulo,
                                           _COTA, 9.5, "normal", True, "end"))  # fmt: skip
        for y in viga:
            itens.append(c3.Linha2D((x_ce - 5, F(0, y)[1]), (x_ce + 5, F(0, y)[1]), _COTA, 1.0))
    # a legenda da porca
    y_leg += 20
    itens.append(_hexagono((F(x_min, 0)[0] + 6, y_leg - 4), 6.0, _PARAFUSO))
    itens.append(c3.Etiqueta2D(F(x_min, 0)[0] + 18, y_leg, f"porca/cabeça {_n(sext, 0)} mm entre "
                               "faces (vermelha: não cabe)", _COTA, 9.5, "normal", False,
                               "start"))  # fmt: skip
    # ===================================================================== quadro
    linhas_do_quadro = _texto_do_quadro(e, g, sold)
    topo_quadro = max(base_planta, y_leg) + 30
    for k, texto in enumerate(linhas_do_quadro):
        itens.append(c3.Etiqueta2D(16, topo_quadro + 16 * k, texto, _COTA, 10.5, "normal", False,
                                   "start"))  # fmt: skip
    altura = topo_quadro + 16 * (len(linhas_do_quadro) - 1) + 18
    return c3.Desenho2D(LARGURA_DESENHO, altura, tuple(itens))


def figura(e: EntradaChapaDeCabeca) -> ImagemDiagrama:
    """O desenho em PNG, para o memorial (a página mostra o mesmo)."""
    from core import cena_3d_png

    d = desenho(e)
    return ImagemDiagrama(
        "Ligação flexível por chapa de cabeça",
        f"Chapa de cabeça soldada na ponta da {e.perfil} e parafusada no apoio: vista lateral, "
        "vista superior e vista frontal (corte A-A) com as soldas, os furos, a porca e as cotas.",
        cena_3d_png.png_da_cena(d, escala=2.0),
        round(d.largura * 2),
        round(d.altura * 2),
    )
