"""Ligação flexível por chapa de cabeça: a chapa soldada na ponta da viga (perfil W, I ou U) e
parafusada no apoio (alma de outra viga, mesa ou alma do pilar).

A viga entrega só a cortante (ligação rotulada). A chapa cobre só a alma (curta, entre as mesas)
ou a seção inteira (alma e mesas, na altura toda da viga). Os parafusos:

* **W e I** — duas linhas verticais, simétricas em relação à alma (gabarito g);
* **U, dois lados da alma** — uma linha por fora e uma por dentro do U, à mesma distância da face
  da alma (o arranjo de 4 parafusos, com 2 por linha);
* **U, dentro do U** — uma linha só, entre a alma e a ponta das mesas (o arranjo de 2 parafusos
  internos); a chapa passa das costas da alma só o assento do filete de fora (2 pernas). A linha fica fora do eixo da alma: o momento V·e entra nos parafusos, na chapa e na
  solda, a favor da segurança.

Na viga U a chapa vai da face externa da alma até a linha de parafusos de dentro (mais a borda) e,
cobrindo as mesas, até a ponta delas: não fica simétrica, porque as mesas saem de um lado só.

Pela ABNT NBR 8800 (2008 ou 2025, com os coeficientes de cada versão em
:mod:`core.bolted_connection`): parafusos ao corte (6.3.3.2) e ao contato com rasgamento na chapa
(força para baixo: o furo de cima rasga até o topo) e no apoio (6.3.3.3); chapa ao cisalhamento
pelas linhas de furos (6.5.5), ao colapso por rasgamento (6.5.6) e, com a linha fora da alma, à
flexão no plano; solda da alma na chapa (tabela das soldas), metal-base da alma e da chapa junto à
solda (6.5.5) e limites do filete (6.2.6); geometria, folgas e disposições (6.3.9 a 6.3.12).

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
#: O que a chapa cobre: só a alma (a chapa curta, entre as mesas) ou a seção inteira (alma e
#: mesas, na altura toda da viga, soldada também nas mesas).
COBRE_ALMA = "alma"
COBRE_SECAO = "secao"
COBERTURAS = {
    COBRE_ALMA: "Só a alma (chapa entre as mesas)",
    COBRE_SECAO: "Alma e mesas (chapa na altura toda da viga)",
}
#: Os arranjos dos parafusos na viga U.
U_DOIS_LADOS = "dois_lados"
U_INTERNO = "interno"
ARRANJOS_U = {
    U_DOIS_LADOS: "Dois lados da alma (4 parafusos: uma linha por fora, uma por dentro do U)",
    U_INTERNO: "Dentro do U (2 parafusos internos, uma linha só)",
}
GAMMA_A1, GAMMA_A2 = 1.10, 1.35
ESPESSURA_USUAL_MAX_MM = 10.0  # AISC Manual, Parte 10: chapa de 1/4" a 3/8"
GABARITO_USUAL_MIN_MM = 90.0  # AISC Manual, Parte 10: gabarito de 3½" a 5½" (vigas W)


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
    borda_horizontal_mm: float = 35.0  # do furo à borda lateral da chapa
    perna_solda_mm: float = 5.0
    eletrodo: str = "E70"
    v_sd_kN: float = 60.0
    cobertura: str = COBRE_ALMA
    extensao_mm: float = 0.0  # alma e mesas: a chapa além de cada mesa (acima e abaixo)
    perna_mesa_mm: float = 5.0  # alma e mesas: os filetes das mesas na chapa
    arranjo_u: str = U_DOIS_LADOS  # viga U: dois lados da alma ou dentro do U
    distancia_alma_mm: float = 30.0  # viga U: da face da alma ao centro do furo

    @property
    def altura_mm(self) -> float:
        """A altura da chapa: pela disposição dos parafusos (só a alma) ou a altura da viga mais
        as sobras (alma e mesas)."""
        if self.cobertura == COBRE_SECAO:
            try:
                d = sc.obter_perfil(self.perfil).altura_mm
            except (KeyError, ValueError):
                d = 0.0
            return d + 2 * self.extensao_mm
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


def _n(valor: float, casas: int = 2) -> str:
    return f"{valor:.{casas}f}".replace(".", ",")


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


def geometria(e: EntradaChapaDeCabeca) -> Geometria:
    """As linhas de parafusos e as bordas da chapa pelo perfil, pelo arranjo e pela cobertura."""
    perfil = _perfil(e)
    tw, bf = perfil.espessura_alma_mm, perfil.largura_mm
    secao = e.cobertura == COBRE_SECAO
    if not perfil.familia.startswith("U"):
        meio = e.gabarito_mm / 2
        lado = meio + e.borda_horizontal_mm
        return Geometria((-meio, meio), -lado, lado, 0.0, e.gabarito_mm, False)
    ponta_das_mesas = bf - tw / 2
    dentro = tw / 2 + e.distancia_alma_mm
    x_dir = dentro + e.borda_horizontal_mm
    if secao:
        x_dir = max(x_dir, ponta_das_mesas)
    if e.arranjo_u == U_INTERNO:
        costas = -(tw / 2 + 2 * e.perna_solda_mm)  # só o assento do filete de fora da alma
        return Geometria((dentro,), costas, x_dir, dentro, None, True)
    fora = -(dentro + e.borda_horizontal_mm)
    return Geometria((-dentro, dentro), fora, x_dir, 0.0, 2 * dentro, True)


def topo_da_chapa(e: EntradaChapaDeCabeca) -> float:
    """O topo da chapa medido do topo da viga (mm, para baixo): centrada entre as mesas (só a
    alma) ou a sobra acima da mesa (alma e mesas, negativo)."""
    perfil = _perfil(e)
    if e.cobertura == COBRE_SECAO:
        return -e.extensao_mm
    return max((perfil.altura_mm - e.altura_mm) / 2, perfil.espessura_mesa_mm)


def faces_das_mesas(e: EntradaChapaDeCabeca) -> tuple[float, ...]:
    """As faces das mesas (y do topo da viga) que levam filete na chapa: as de dentro sempre; as
    de fora só quando a chapa sobra além da mesa o bastante para o filete assentar."""
    perfil = _perfil(e)
    d, tf = perfil.altura_mm, perfil.espessura_mesa_mm
    if e.extensao_mm >= e.perna_mesa_mm - 1e-9:
        return (0.0, tf, d - tf, d)
    return (tf, d - tf)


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
    if e.cobertura == COBRE_SECAO:
        if e.extensao_mm < 0 or e.perna_mesa_mm <= 0:
            raise LigacaoInvalida("Informe a sobra da chapa (≥ 0) e a perna da solda das mesas.")
        grupo = 2 * e.borda_vertical_mm + (e.n_por_linha - 1) * e.passo_mm
        if grupo > e.altura_mm + 1e-9:
            raise LigacaoInvalida(
                "Os parafusos não cabem na altura da chapa: diminua o passo, o número de "
                "parafusos ou a borda vertical."
            )


def _limite(nome: str, exigido: float, adotado: float, ref: str, texto: str) -> Verificacao:
    return Verificacao(nome, exigido, adotado, "mm", ref, texto,
                       status="OK" if adotado >= exigido - 1e-9 else "ALERTA", tipo="limite")  # fmt: skip


def calcular(e: EntradaChapaDeCabeca) -> list[Verificacao]:
    """As verificações, na ordem do memorial (parafusos, chapa, solda, geometria)."""
    from core import ligacoes as lg

    validar(e)
    perfil = _perfil(e)
    g = geometria(e)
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
    ant = (e.borda_horizontal_mm - 0.5 * dhl) * tp
    linhas.append(
        Verificacao(
            "Chapa: colapso por rasgamento",
            v,
            linhas_de_furos * bc.resist_colapso_rasgamento(agv, anv_b, ant, fy_c, fu_c, e.norma),
            "kN",
            "NBR 8800 6.5.6",
            f"{linhas_de_furos} bloco(s), um por linha: A_gv = {_n(agv, 0)}, A_nv = "
            f"{_n(anv_b, 0)}, A_nt = {_n(ant, 0)} mm² cada; C_ts = 1,0",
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
    alma_livre = d - 2 * tf
    comprimento = (alma_livre if secao else min(hp, alma_livre)) - 2 * e.perna_solda_mm
    if comprimento <= 0:
        raise LigacaoInvalida("A chapa é baixa demais para a solda na alma.")
    f_v = v / (2 * comprimento)
    f_m = 3 * m_kNmm / comprimento**2 if excentrico else 0.0
    f_mm = math.hypot(f_v, f_m)
    r_mm = lg.resistencia_filete_por_mm(e.perna_solda_mm, e.eletrodo)
    linhas.append(
        Verificacao(
            "Solda da alma na chapa (dois filetes)",
            f_mm * 10,
            r_mm * 10,
            "kN/cm",
            lg._ref_metal_da_solda(e.norma),
            f"filetes de {_n(e.perna_solda_mm, 0)} mm dos dois lados da alma, comprimento "
            f"efetivo ℓ_w = {_n(comprimento, 0)} mm (a altura soldada menos 2 pernas), "
            f"{e.eletrodo}; "
            + ("√((V/2ℓ_w)² + (3·M/ℓ_w²)²) com M = V·e" if excentrico else "V/(2·ℓ_w)")
            + ("; a cortante vai toda pela alma (as mesas não contam)" if secao else ""),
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
            2 * f_mm * 10,
            0.60 * fy_c * tp / GAMMA_A1 / 1000 * 10,
            "kN/cm",
            "NBR 8800 6.5.5 a)",
            f"os dois filetes descarregam na chapa: 2·f ≤ 0,60·f_y·t_p/γ_a1, t_p = {_n(tp)} mm",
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
    if secao and not g.u:
        linhas.append(
            lg._minimo(
                "Chapa cobre as mesas na largura",
                bf,
                g.x_dir - g.x_esq,
                "mm",
                "geometria",
                f"largura da chapa {_n(g.x_dir - g.x_esq, 0)} mm ≥ b_f = {_n(bf, 0)} mm",
            )
        )
    if not secao:
        linhas.append(
            lg._maximo(
                "Chapa entre as mesas da viga",
                hp,
                alma_livre,
                "mm",
                "geometria",
                f"altura da chapa {_n(hp, 0)} mm ≤ d − 2·t_f = {_n(alma_livre, 0)} mm",
            )
        )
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
    # folga para a chave entre o parafuso e a solda da alma
    distancia = min(abs(x) for x in g.linhas_x) - tw / 2
    folga = distancia - e.perna_solda_mm
    linhas.append(
        _limite(
            "Folga para apertar os parafusos junto à alma",
            db,
            folga,
            "detalhamento",
            f"da face da alma ao furo {_n(distancia, 1)} mm, menos a perna: {_n(folga, 1)} mm, pelo "
            f"menos d_b = {_n(db, 1)} mm até a solda (a cabeça e a chave precisam caber)",
        )
    )
    # parafusos na largura das mesas: entre elas, com folga para a chave
    if g.u:
        nas_mesas = [x for x in g.linhas_x if x > 0]
        ponta = bf - tw / 2
        for x in nas_mesas:
            linhas.append(
                _limite(
                    "Parafuso dentro do U",
                    x + db / 2,
                    ponta,
                    "detalhamento",
                    f"a linha de dentro a {_n(x, 1)} mm do eixo da alma: o parafuso (com a cabeça) "
                    f"fica dentro das mesas, que vão até {_n(ponta, 1)} mm",
                )
            )
    else:
        nas_mesas = [x for x in g.linhas_x if abs(x) < bf / 2]
    if nas_mesas:
        topo = topo_da_chapa(e)
        primeiro = topo + e.borda_vertical_mm
        ultimo = primeiro + (n - 1) * s
        solda_mesa = e.perna_mesa_mm if secao else 0.0
        livre = min(primeiro - (tf + solda_mesa), (d - tf - solda_mesa) - ultimo)
        linhas.append(
            _limite(
                "Parafusos entre as mesas, com folga para a chave",
                db,
                livre,
                "detalhamento",
                f"parafusos na largura das mesas: do furo à mesa{' (com a solda)' if secao else ''} "
                f"{_n(livre, 1)} mm, pelo menos d_b = {_n(db, 1)} mm",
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
            e_v=e.borda_horizontal_mm,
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
# Desenho (o mesmo na página e no memorial)
# ---------------------------------------------------------------------------------------------
LARGURA_DESENHO, ALTURA_DESENHO = 980.0, 560.0
_LINHA = "#1e293b"
_ALMA = "#f1f5f9"
_CHAPA = "#bfdbfe"
_APOIO = "#e2e8f0"
_SOLDA = "#b91c1c"
_PARAFUSO = "#334155"
_COTA = "#475569"
_FORCA = "#b45309"
Item = c3.Poligono2D | c3.Linha2D | c3.Seta2D | c3.Etiqueta2D


def _retangulo(x0: float, y0: float, x1: float, y1: float, cor: str, contorno: str = _LINHA,
               largura: float = 1.6) -> c3.Poligono2D:  # fmt: skip
    return c3.Poligono2D(((x0, y0), (x1, y0), (x1, y1), (x0, y1)), cor, contorno, largura)


def desenho(e: EntradaChapaDeCabeca) -> c3.Desenho2D:
    """À esquerda, a vista lateral (o apoio, a chapa e a ponta da viga com a solda e os
    parafusos); à direita, a vista frontal da chapa (corte A-A) com a seção da viga, as linhas de
    parafusos e as cotas; o quadro dos dados embaixo."""
    perfil = _perfil(e)
    d, bf = perfil.altura_mm, perfil.largura_mm
    tw, tf = perfil.espessura_alma_mm, perfil.espessura_mesa_mm
    g = geometria(e)
    hp, tp = e.altura_mm, e.t_chapa_mm
    db = float(bc.dados_parafuso(e.parafuso)["d_b"])
    y_chapa = topo_da_chapa(e)
    secao = e.cobertura == COBRE_SECAO
    itens: list[Item] = []
    # ---- vista lateral
    comprimento_viga = max(1.6 * d, 260.0)
    t_apoio = max(e.t_apoio_mm, 6.0)
    esc_l = min(380 / (t_apoio + tp + comprimento_viga + 40), 400 / (d + 80))
    x0, y0 = 70.0, 90.0

    def L(x: float, y: float) -> tuple[float, float]:  # x da face do apoio, y do topo da viga
        return (x0 + x * esc_l, y0 + y * esc_l)

    itens.append(_retangulo(*L(-t_apoio, -40), *L(0, d + 40), _APOIO))
    itens.append(_retangulo(*L(0, y_chapa), *L(tp, y_chapa + hp), _CHAPA))
    itens.append(_retangulo(*L(tp, 0), *L(tp + comprimento_viga, d), _ALMA))
    for y in (tf, d - tf):
        itens.append(c3.Linha2D(L(tp, y), L(tp + comprimento_viga, y), _LINHA, 1.0))
    alma_ini, alma_fim = (tf, d - tf) if secao else (y_chapa, y_chapa + hp)
    itens.append(c3.Linha2D(L(tp, alma_ini + e.perna_solda_mm), L(tp, alma_fim - e.perna_solda_mm),
                            _SOLDA, 4.0))  # fmt: skip
    if secao:
        for y in faces_das_mesas(e):
            itens.append(c3.Linha2D(L(tp, y - 2), L(tp + 6, y + 2), _SOLDA, 3.0))
    for k in range(e.n_por_linha):
        y = y_chapa + e.borda_vertical_mm + k * e.passo_mm
        itens.append(_retangulo(*L(-t_apoio - 6, y - db / 2), *L(tp + 6, y + db / 2), _PARAFUSO,
                                _PARAFUSO, 0.5))  # fmt: skip
    xa = L(tp + comprimento_viga * 0.55, 0)[0]
    itens.append(c3.Seta2D((xa, L(0, -60)[1]), (xa, L(0, -4)[1]), _FORCA, 2.6, 12.0))
    itens.append(c3.Etiqueta2D(xa + 8, L(0, -36)[1], f"V_Sd = {_n(e.v_sd_kN, 1)} kN", _FORCA, 11.0,
                               "bold", False, "start"))  # fmt: skip
    itens.append(c3.Etiqueta2D(*L(-t_apoio / 2, d + 56), "apoio", _COTA, 10.0, fundo=False))
    itens.append(c3.Etiqueta2D(*L(tp + comprimento_viga / 2, d / 2), e.perfil, _COTA, 11.0,
                               fundo=False))  # fmt: skip
    itens.append(c3.Etiqueta2D(16, 22, "Ligação flexível por chapa de cabeça (vista lateral)",
                               "#1f2328", 14.0, "bold", False, "start"))  # fmt: skip
    # ---- vista frontal (corte A-A): a chapa e a seção na mesma escala, com folga para as cotas
    mesa = (-tw / 2, bf - tw / 2) if g.u else (-bf / 2, bf / 2)
    x_min, x_max = min(g.x_esq, mesa[0]), max(g.x_dir, mesa[1])
    esc_f = min(300 / (x_max - x_min + 60), 400 / (max(d, hp) + 80))
    xf0 = 700.0 - (x_min + x_max) / 2 * esc_f
    yf0 = 90.0

    def F(x: float, y: float) -> tuple[float, float]:  # x do eixo da alma, y do topo da viga
        return (xf0 + x * esc_f, yf0 + y * esc_f)

    itens.append(_retangulo(*F(g.x_esq, y_chapa), *F(g.x_dir, y_chapa + hp), _CHAPA))
    cor_da_secao = "#94a3b8"
    itens.append(_retangulo(*F(mesa[0], 0), *F(mesa[1], tf), cor_da_secao, _LINHA, 1.0))
    itens.append(_retangulo(*F(mesa[0], d - tf), *F(mesa[1], d), cor_da_secao, _LINHA, 1.0))
    itens.append(_retangulo(*F(-tw / 2, tf), *F(tw / 2, d - tf), cor_da_secao, _LINHA, 1.0))
    for lado in (-1.0, 1.0):  # os filetes dos dois lados da alma
        x = lado * (tw / 2 + e.perna_solda_mm / 2)
        itens.append(c3.Linha2D(F(x, alma_ini + e.perna_solda_mm), F(x, alma_fim - e.perna_solda_mm),
                                _SOLDA, 3.0))  # fmt: skip
    if secao:  # os filetes das mesas: por dentro e, com a chapa sobrando, por fora
        meia = e.perna_mesa_mm / 2
        for y in faces_das_mesas(e):
            y_f = y + (meia if y in (tf, d) else -meia)
            itens.append(c3.Linha2D(F(mesa[0], y_f), F(mesa[1], y_f), _SOLDA, 3.0))
    raio = max(3.0, db / 2 * esc_f)
    for x in g.linhas_x:
        for k in range(e.n_por_linha):
            centro = F(x, y_chapa + e.borda_vertical_mm + k * e.passo_mm)
            itens.append(c3.circulo(centro, raio, preenchimento="#ffffff", contorno=_LINHA,
                                    largura=1.6, lados=20))  # fmt: skip
    # cotas horizontais: das bordas da chapa às linhas e entre elas (no U, a face da alma também)
    y_c = F(0, max(y_chapa + hp, d) + 24)[1]
    faces = (-tw / 2, tw / 2) if g.u else ()
    pontos = sorted({round(x, 6) for x in (g.x_esq, g.x_dir, *g.linhas_x, *faces)})
    for a, b_ in zip(pontos, pontos[1:], strict=False):
        itens.append(c3.Linha2D((F(a, 0)[0], y_c), (F(b_, 0)[0], y_c), _COTA, 1.0))
        if (b_ - a) * esc_f < 14:  # a espessura da alma: pequena demais para o número
            continue
        entre_linhas = not g.u and (a, b_) == (min(g.linhas_x), max(g.linhas_x))
        rotulo = f"g = {_n(b_ - a, 0)}" if entre_linhas else _n(b_ - a, 0)
        itens.append(c3.Etiqueta2D((F(a, 0)[0] + F(b_, 0)[0]) / 2, y_c + 12, rotulo, _COTA, 10.0))
    for x in pontos:
        itens.append(c3.Linha2D((F(x, 0)[0], y_c - 5), (F(x, 0)[0], y_c + 5), _COTA, 1.0))
    x_c = F(max(g.x_dir, mesa[1]) + 26, 0)[0]
    marcas = [y_chapa, y_chapa + e.borda_vertical_mm]
    marcas += [y_chapa + e.borda_vertical_mm + k * e.passo_mm for k in range(1, e.n_por_linha)]
    marcas.append(y_chapa + hp)
    for a, b_ in zip(marcas, marcas[1:], strict=False):
        itens.append(c3.Linha2D((x_c, F(0, a)[1]), (x_c, F(0, b_)[1]), _COTA, 1.0))
        itens.append(c3.Etiqueta2D(x_c + 6, (F(0, a)[1] + F(0, b_)[1]) / 2, _n(b_ - a, 0), _COTA,
                                   10.0, "normal", True, "start"))  # fmt: skip
    for y in marcas:
        itens.append(c3.Linha2D((x_c - 5, F(0, y)[1]), (x_c + 5, F(0, y)[1]), _COTA, 1.0))
    itens.append(c3.Etiqueta2D(700.0, 40, "Vista frontal (corte A-A)", "#1f2328", 13.0, "bold",
                               False, "middle"))  # fmt: skip
    # ---- quadro dos dados
    total = len(g.linhas_x) * e.n_por_linha
    arranjo = ""
    if g.u:
        arranjo = "dentro do U · " if e.arranjo_u == U_INTERNO else "dois lados da alma · "
    quadro = (
        ("alma e mesas · " if secao else "só a alma · ")
        + arranjo
        + f"chapa {_n(tp, 1)} × {_n(g.x_dir - g.x_esq, 0)} × {_n(hp, 0)} mm ({e.aco_chapa}) · "
        f"{total} parafusos {e.parafuso} {e.grau} · filetes de "
        f"{_n(e.perna_solda_mm, 0)} mm ({e.eletrodo}) nos dois lados da alma"
        + (f" e de {_n(e.perna_mesa_mm, 0)} mm nas mesas" if secao else "")
        + " · apoio: "
        f"{APOIOS[e.apoio].split(' (')[0].lower()}, t = {_n(e.t_apoio_mm, 1)} mm. Cotas em mm."
    )
    linhas_do_quadro = [quadro]
    if len(quadro) > 140:  # duas linhas: a chapa e os parafusos; a solda e o apoio
        corte = quadro.index(" · filetes")
        linhas_do_quadro = [quadro[:corte], quadro[corte + 3 :]]
    extra = 16 * (len(linhas_do_quadro) - 1)
    altura = min(ALTURA_DESENHO, max(L(0, d + 64)[1], y_c + 26) + 34) + extra
    for k, texto in enumerate(linhas_do_quadro):
        itens.append(c3.Etiqueta2D(16, altura - 18 - extra + 16 * k, texto, _COTA, 10.5,
                                   "normal", False, "start"))  # fmt: skip
    return c3.Desenho2D(LARGURA_DESENHO, altura, tuple(itens))


def figura(e: EntradaChapaDeCabeca) -> ImagemDiagrama:
    """O desenho em PNG, para o memorial (a página mostra o mesmo)."""
    from core import cena_3d_png

    d = desenho(e)
    return ImagemDiagrama(
        "Ligação flexível por chapa de cabeça",
        f"Chapa de cabeça soldada na alma da {e.perfil} e parafusada no apoio: vista lateral e "
        "vista frontal com as linhas de parafusos, a solda e as cotas.",
        cena_3d_png.png_da_cena(d, escala=2.0),
        round(d.largura * 2),
        round(d.altura * 2),
    )
