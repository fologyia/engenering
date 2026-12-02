"""Cargas do piso pelo esqueleto do modelo: a carga por área de cada chapa vai às vigas que a apoiam.

O esqueleto da macro do SolidWorks (:mod:`core.leitura_do_modelo`) traz as chapas (forma CHAPA):
com a macro v5, o contorno da face maior e as aberturas; com a v4, só a caixa — e então só a chapa
que enche a caixa (retangular, sem recorte) é distribuída, porque a caixa de uma chapa recortada
mandaria carga para vigas embaixo de um buraco.

Para cada chapa de piso (até 60° com a horizontal):

* **vigas que a apoiam**: barras quase paralelas ao plano da chapa, logo abaixo dela (a linha de
  centro entre a face de baixo da chapa e uma altura de seção abaixo), cuja projeção cai na chapa;
* **área de influência**: cada pedaço da chapa (amostras a cada 2–10 cm) vai para a viga mais
  perto, no plano da chapa — numa chapa sobre vigas paralelas, metade do vão para cada lado; nos
  cantos de uma malha, as bissetrizes (o método das charneiras, a favor da prática usual);
* **carga**: q (kN/m², na projeção horizontal, como a NBR 6120 dá a sobrecarga) × área de influência
  × cos(inclinação) → total na viga; dividido pelo comprimento da viga, a carga distribuída
  uniforme para aplicar no Simulation (a viga inteira). O trecho carregado fica dito: carga só numa
  parte da viga é aviso.

A conferência fecha por construção: a soma das cargas nas vigas é q × a área projetada das chapas
distribuídas. Ponto da chapa a mais de 0,60 m da viga mais perto (balanço da chapa) é aviso.

Sem Streamlit.
"""

from __future__ import annotations

import functools
import math
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace

from core import leitura_do_modelo as ld
from core import paineis_do_piso as pp
from core import papel_pelo_nome as pn
from core import plano_de_cargas as pc
from core import travamentos as tv

ORIGEM = "Esqueleto do modelo"
#: Linhas do peso do guarda-corpo nas bordas (core.guarda_corpo_do_modelo): o envio do piso as mantém.
MARCA_GUARDA_CORPO = "Guarda-corpo nas bordas"
VERTICAL = "Z (vertical)"  # valor positivo = para baixo (como em Cargas do esqueleto)
COS_PISO = 0.5  # chapa até 60° com a horizontal é piso (degrau, rampa, escada)
#: A faixa de inclinação de escada (a norma: de 30° a 60°); abaixo é rampa, acima, marinheiro.
ESCADA_MINIMA_GRAUS = 30.0
ESCADA_MAXIMA_GRAUS = 60.0
TOLERANCIA_DA_ESCADA_GRAUS = 2.0  # medida do modelo (pontas cortadas, arredondamento)
#: Lance sem chapa: duas longarinas paralelas lado a lado, a esta distância uma da outra.
LARGURA_MINIMA_DA_ESCADA_M = 0.50
LARGURA_MAXIMA_DA_ESCADA_M = 1.60
COMPRIMENTO_MINIMO_DA_LONGARINA_M = 1.0
#: Ponta a mais que isto das pontas de um pilar está no meio dele (onde a mão-francesa morre).
MEIO_DO_PILAR_M = 0.20
#: As duas longarinas de um lance começam e terminam na mesma altura (com esta folga).
MESMO_NIVEL_DO_LANCE_M = 0.20
PREFIXO_DO_LANCE = "Lance entre "
COS_PARALELA = 0.1  # viga quase paralela ao plano da chapa
FOLGA_M = 0.06  # entre a linha de centro da viga e a chapa, além da altura da seção
ALTURA_PADRAO_M = 0.30  # sem a seção medida (esqueleto antigo)
PREENCHIMENTO_MINIMO = 0.93  # volume ÷ caixa: abaixo disso a chapa tem recorte
AREA_MINIMA_M2 = 0.10  # menor que isso não é piso (chapa de ligação, nervura)
BALANCO_SUSPEITO_M = 0.60
TRECHO_PARCIAL = 0.90  # carga em menos de 90 % da viga: só no trecho
AMOSTRAS_POR_LADO = 60
#: Como a chapa leva a carga às vigas. Dois sentidos: cada pedaço vai para a viga mais perto (as
#: charneiras; chapa presa em todo o contorno). Um sentido: só as vigas de uma direção apoiam (a
#: grade de piso, que só trabalha ao longo das barras portantes; a chapa presa em duas bordas).
SENTIDO_DOIS = "Dois sentidos"
SENTIDO_UM = "Um sentido"
SENTIDO_UM_OUTRO = "Um sentido (outra direção)"
SENTIDOS = (SENTIDO_DOIS, SENTIDO_UM, SENTIDO_UM_OUTRO)
COS_MESMA_DIRECAO = 0.94  # vigas a até 20° uma da outra são da mesma direção
FOLGA_DA_PONTA_M = 0.05  # a viga apoia a faixa que passa até 5 cm além da ponta dela

Ponto2 = tuple[float, float]
Ponto3 = tuple[float, float, float]


def _n(valor: float, casas: int = 2) -> str:
    return f"{valor:,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")


# ---------------------------------------------------------------------------------------------
# Geometria plana
# ---------------------------------------------------------------------------------------------
def area_do_poligono(pontos: Sequence[Ponto2]) -> float:
    soma = 0.0
    for (x1, y1), (x2, y2) in zip(pontos, [*pontos[1:], pontos[0]], strict=True):
        soma += x1 * y2 - x2 * y1
    return abs(soma) / 2


def dentro(ponto: Ponto2, poligono: Sequence[Ponto2]) -> bool:
    """Ponto dentro do polígono (paridade do raio horizontal)."""
    x, y = ponto
    resultado = False
    n = len(poligono)
    for i in range(n):
        x1, y1 = poligono[i]
        x2, y2 = poligono[(i + 1) % n]
        if (y1 > y) != (y2 > y):
            cruza = x1 + (y - y1) * (x2 - x1) / (y2 - y1)
            if x < cruza:
                resultado = not resultado
    return resultado


def distancia_ao_segmento(ponto: Ponto2, a: Ponto2, b: Ponto2) -> tuple[float, float]:
    """(distância, parâmetro em [0, 1] ao longo de ab)."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    comprimento2 = dx * dx + dy * dy
    t = 0.0
    if comprimento2 > 0:
        t = max(0.0, min(1.0, ((ponto[0] - a[0]) * dx + (ponto[1] - a[1]) * dy) / comprimento2))
    return math.hypot(ponto[0] - a[0] - t * dx, ponto[1] - a[1] - t * dy), t


def envoltoria_convexa(pontos: Sequence[Ponto2]) -> list[Ponto2]:
    """A envoltória convexa (cadeia monótona), no sentido anti-horário."""
    unicos = sorted(set(pontos))
    if len(unicos) <= 2:
        return unicos

    def giro(o: Ponto2, a: Ponto2, b: Ponto2) -> float:
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    baixo: list[Ponto2] = []
    for p in unicos:
        while len(baixo) >= 2 and giro(baixo[-2], baixo[-1], p) <= 0:
            baixo.pop()
        baixo.append(p)
    cima: list[Ponto2] = []
    for p in reversed(unicos):
        while len(cima) >= 2 and giro(cima[-2], cima[-1], p) <= 0:
            cima.pop()
        cima.append(p)
    return baixo[:-1] + cima[:-1]


def fora_da_envoltoria(ponto: Ponto2, envoltoria: Sequence[Ponto2]) -> float:
    """Quanto o ponto fica fora da envoltória convexa (m); 0 dentro dela."""
    if len(envoltoria) >= 3 and dentro(ponto, envoltoria):
        return 0.0
    if len(envoltoria) == 1:
        return math.dist(ponto, envoltoria[0])
    lados = list(zip(envoltoria, [*envoltoria[1:], envoltoria[0]], strict=True))
    return min(distancia_ao_segmento(ponto, a, b)[0] for a, b in lados)


def _normal_de_newell(pontos: Sequence[Ponto3]) -> Ponto3 | None:
    nx = ny = nz = 0.0
    for (x1, y1, z1), (x2, y2, z2) in zip(pontos, [*pontos[1:], pontos[0]], strict=True):
        nx += (y1 - y2) * (z1 + z2)
        ny += (z1 - z2) * (x1 + x2)
        nz += (x1 - x2) * (y1 + y2)
    return tv._unitario((nx, ny, nz))


# ---------------------------------------------------------------------------------------------
# Chapas de piso
# ---------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class ChapaDoPiso:
    corpo: ld.CorpoDoModelo
    origem: Ponto3
    e1: Ponto3  # no plano da chapa
    e2: Ponto3
    normal: Ponto3  # para cima
    poligono: tuple[Ponto2, ...]  # m, nos eixos e1 e e2
    aberturas: tuple[tuple[Ponto2, ...], ...]
    fonte: str  # "contorno" (macro v5) ou "retângulo" (chapa que enche a caixa)
    inclinacao_graus: float

    @property
    def nome(self) -> str:
        return self.corpo.nome

    @property
    def area_m2(self) -> float:
        return area_do_poligono(self.poligono) - sum(area_do_poligono(a) for a in self.aberturas)

    @property
    def area_projetada_m2(self) -> float:
        return self.area_m2 * math.cos(math.radians(self.inclinacao_graus))

    def no_plano(self, ponto: Sequence[float]) -> Ponto2:
        d = tv._sub(ponto, self.origem)
        return (tv._dot(d, self.e1), tv._dot(d, self.e2))

    def altura(self, ponto: Sequence[float]) -> float:
        """Distância (m) do ponto ao plano da chapa, positiva para cima."""
        return tv._dot(tv._sub(ponto, self.origem), self.normal)


#: Diferença relativa de área entre a grade de eixos e o piso do esqueleto que trava o envio.
DIFERENCA_DE_AREA_DA_GRADE = 0.15


def grade_confere_com_o_modelo(
    area_da_grade_m2: float, niveis: int, chapas: Sequence[ChapaDoPiso]
) -> str:
    """Vazio quando a grade de eixos da página tem a área do piso do esqueleto; senão, o motivo.

    Com o esqueleto do SolidWorks no projeto, as cargas da grade (eixos e níveis) só valem se a
    grade for a mesma planta: uma grade de exemplo (12 × 3 m) mandava 24 vezes a sobrecarga de
    uma plataforma de 1,5 × 1,0 m ao plano de cargas.
    """
    area_do_modelo = sum(c.area_projetada_m2 for c in chapas)
    if area_do_modelo <= 0:
        return ""
    area_da_grade = area_da_grade_m2 * max(niveis, 1)
    if abs(area_da_grade - area_do_modelo) <= DIFERENCA_DE_AREA_DA_GRADE * area_do_modelo:
        return ""
    return (
        f"A grade de eixos desta seção tem {area_da_grade:.2f} m² de piso".replace(".", ",")
        + f" e as chapas de piso do esqueleto, {area_do_modelo:.2f} m²".replace(".", ",")
        + ": as cargas da grade não são as do seu modelo. Use as cargas pelas chapas do "
        "esqueleto (no alto da página) ou ajuste os eixos e os níveis para a planta do modelo."
    )


#: Nome que a grade de eixos dá às barras ("N1 · eixo A · 1–2"): não é corpo do esqueleto.
_NOME_DA_GRADE = re.compile(r"^N\d+ · ")


def cargas_da_grade_no_plano(plano: pc.PlanoDeCargas) -> list[tuple[str, pc.CargaDoModelo]]:
    """As linhas do plano que vieram da grade de eixos (barras "N1 · eixo A…" que o esqueleto
    do SolidWorks não tem). Com o esqueleto no projeto, elas sobram de um envio antigo e somam
    carga que o modelo não recebe — no caso do usuário, 21,6 kN de PE numa plataforma de 1,5 m²."""
    return [
        (a.codigo, c)
        for a in plano.acoes
        for c in a.cargas
        if _NOME_DA_GRADE.match(c.elemento.strip())
    ]


def sem_cargas_da_grade(plano: pc.PlanoDeCargas) -> pc.PlanoDeCargas:
    """O plano sem as linhas da grade de eixos (as outras linhas e as ações ficam)."""
    for acao in plano.acoes:
        restantes = [c for c in acao.cargas if not _NOME_DA_GRADE.match(c.elemento.strip())]
        if len(restantes) != len(acao.cargas):
            plano = pc.com_acao(plano, replace(acao, cargas=tuple(restantes)))
    return plano


@dataclass(frozen=True)
class ChapaFora:
    """Chapa que não entra na distribuição, e por quê."""

    nome: str
    motivo: str


def _base(normal: Ponto3, preferida: Ponto3 | None) -> tuple[Ponto3, Ponto3]:
    e1 = None
    if preferida is not None:
        e1 = tv._unitario(tv._sub(preferida, tuple(tv._dot(preferida, normal) * c for c in normal)))
    if e1 is None:
        auxiliar = (1.0, 0.0, 0.0) if abs(normal[0]) < 0.9 else (0.0, 0.0, 1.0)
        e1 = tv._unitario(tv._cross(normal, auxiliar)) or (1.0, 0.0, 0.0)
    e2 = tv._unitario(tv._cross(normal, e1)) or (0.0, 1.0, 0.0)
    return e1, e2


def chapas_do_piso(
    g: ld.GeometriaDoModelo, eixo_vertical: str, *, com_lances: bool = False
) -> tuple[list[ChapaDoPiso], list[ChapaFora]]:
    """As chapas de piso do esqueleto, e as chapas que ficam de fora (com o motivo). A chapa que o
    nome diz sem carga (``CH-…``: ligação, base, enrijecedor) fica de fora sem mais conta.

    ``com_lances``: acrescenta os lances modelados só com as longarinas (:func:`lances_sem_chapa`),
    para a carga da escada (o guarda-corpo trata as longarinas por conta própria)."""
    cima = tv.vertical(eixo_vertical)
    chapas: list[ChapaDoPiso] = []
    fora: list[ChapaFora] = []
    for corpo in g.corpos:
        if corpo.forma != ld.FORMA_CHAPA:
            continue
        lido = pn.papel_do_nome(corpo.nome)
        if lido is not None and lido.papel is pn.CHAPA:
            fora.append(ChapaFora(corpo.nome, "chapa sem carga pelo nome no SolidWorks"))
            continue
        if len(corpo.contorno) >= 3:
            normal = _normal_de_newell(corpo.contorno)
            if normal is None:
                fora.append(ChapaFora(corpo.nome, "contorno sem área"))
                continue
            if tv._dot(normal, cima) < 0:
                normal = (-normal[0], -normal[1], -normal[2])
            if tv._dot(normal, cima) < COS_PISO:
                continue  # chapa em pé (ligação, nervura): não é piso
            origem = corpo.contorno[0]
            e1, e2 = _base(normal, tv._sub(corpo.contorno[1], corpo.contorno[0]))

            def plano(
                p: Sequence[float], o: Ponto3 = origem, a: Ponto3 = e1, b: Ponto3 = e2
            ) -> Ponto2:
                d = tv._sub(p, o)
                return (tv._dot(d, a), tv._dot(d, b))

            poligono = tuple(plano(p) for p in corpo.contorno)
            aberturas = tuple(tuple(plano(p) for p in a) for a in corpo.aberturas if len(a) >= 3)
            fonte = "contorno"
        else:
            eixo = tv._unitario(corpo.vetor)
            if eixo is None or corpo.secao_mm is None:
                fora.append(ChapaFora(corpo.nome, "sem as medidas da chapa"))
                continue
            largura = None
            if corpo.direcao_secao is not None:
                largura = tv._unitario(corpo.direcao_secao)
            if largura is None:
                # Sem a orientação (macro v4): a largura na horizontal, perpendicular ao eixo.
                largura = tv._unitario(tv._cross(cima, eixo))
            if largura is None:
                continue
            normal = tv._unitario(tv._cross(eixo, largura))
            if normal is None:
                continue
            if tv._dot(normal, cima) < 0:
                normal = (-normal[0], -normal[1], -normal[2])
            if tv._dot(normal, cima) < COS_PISO:
                continue
            comprimento, larg = corpo.comprimento_m, corpo.secao_mm[0] / 1e3
            if comprimento * larg < AREA_MINIMA_M2:
                continue
            espessura = corpo.secao_mm[1] / 1e3
            if corpo.volume_m3 is None or espessura <= 0:
                fora.append(
                    ChapaFora(corpo.nome, "sem o volume: não dá para saber se é retangular")
                )
                continue
            preenchimento = corpo.volume_m3 / (comprimento * larg * espessura)
            if preenchimento < PREENCHIMENTO_MINIMO:
                fora.append(
                    ChapaFora(
                        corpo.nome,
                        f"recortada (a chapa ocupa {_n(100 * preenchimento, 0)} % da caixa "
                        f"{_n(comprimento)} × {_n(larg)} m): sem o contorno da macro v5, a carga "
                        "não é distribuída",
                    )
                )
                continue
            origem = (
                (corpo.inicio[0] + corpo.fim[0]) / 2,
                (corpo.inicio[1] + corpo.fim[1]) / 2,
                (corpo.inicio[2] + corpo.fim[2]) / 2,
            )
            e1, e2 = eixo, tv._unitario(tv._cross(normal, eixo)) or largura
            meio_c, meio_l = comprimento / 2, larg / 2
            poligono = ((-meio_c, -meio_l), (meio_c, -meio_l), (meio_c, meio_l), (-meio_c, meio_l))
            aberturas = ()
            fonte = "retângulo"
        if area_do_poligono(poligono) < AREA_MINIMA_M2:
            continue
        inclinacao = math.degrees(math.acos(max(-1.0, min(1.0, tv._dot(normal, cima)))))
        chapas.append(
            ChapaDoPiso(corpo, origem, e1, e2, normal, poligono, aberturas, fonte, inclinacao)
        )
    if com_lances:
        chapas.extend(lances_sem_chapa(g, eixo_vertical, chapas))
    return chapas, fora


def e_escada(inclinacao_graus: float) -> bool:
    """A inclinação está na faixa de escada da norma (30° a 60°, com a tolerância)?"""
    return (
        ESCADA_MINIMA_GRAUS - TOLERANCIA_DA_ESCADA_GRAUS
        <= inclinacao_graus
        <= ESCADA_MAXIMA_GRAUS + TOLERANCIA_DA_ESCADA_GRAUS
    )


def lance_sem_chapa(chapa: ChapaDoPiso) -> bool:
    """A chapa é um lance que o programa montou entre duas longarinas (não está no modelo)."""
    return chapa.nome.startswith(PREFIXO_DO_LANCE)


def _cantoneira(corpo: ld.CorpoDoModelo) -> bool:
    texto = f"{corpo.perfil_declarado} {corpo.descricao} {corpo.item}".strip().upper()
    return bool(re.match(r"^(L\s*\d|2L|PERFIL L|CANTONEIRA)", texto)) or "ABAS IGUAIS" in texto


def _morre_num_pilar(
    g: ld.GeometriaDoModelo,
    corpo: ld.CorpoDoModelo,
    ligacoes: Mapping[str, Mapping[str, Sequence[str]]],
    eixo_vertical: str,
) -> bool:
    """Uma das pontas morre no meio de um pilar, sem viga nem chapa ali: é o jeito da
    mão-francesa (do pilar até a viga, dentro do pórtico). A longarina se apoia em viga, piso,
    patamar ou na base; nunca só no meio de um pilar."""
    for rotulo, ponta in zip(("início", "fim"), ld._pontas_na_ordem(corpo), strict=True):
        tocadas = [g.corpo(n) for n in ligacoes.get(corpo.nome, {}).get(rotulo, ())]
        no_meio_do_pilar = False
        apoio_de_verdade = False
        for outro in tocadas:
            if outro is None:
                continue
            if not outro.e_barra:
                apoio_de_verdade = True  # chapa (piso, patamar)
                continue
            tipo = ld.tipo_pela_geometria(outro, eixo_vertical)[0]
            if tipo == ld.TIPO_PILAR:
                a, b = ld._pontas_na_ordem(outro)
                if min(math.dist(ponta, a), math.dist(ponta, b)) > MEIO_DO_PILAR_M:
                    no_meio_do_pilar = True
                else:
                    apoio_de_verdade = True  # no nó do pilar com a viga
            elif tipo == ld.TIPO_VIGA:
                apoio_de_verdade = True
        if no_meio_do_pilar and not apoio_de_verdade:
            return True
    return False


def _pode_ser_longarina(
    corpo: ld.CorpoDoModelo,
    eixo_vertical: str,
    g: ld.GeometriaDoModelo | None = None,
    ligacoes: Mapping[str, Mapping[str, Sequence[str]]] | None = None,
) -> bool:
    if not corpo.e_barra or corpo.comprimento_m < COMPRIMENTO_MINIMO_DA_LONGARINA_M:
        return False
    eixo = tv._unitario(corpo.vetor)
    if eixo is None:
        return False
    angulo = math.degrees(math.asin(min(1.0, abs(tv._dot(eixo, tv.vertical(eixo_vertical))))))
    if not e_escada(angulo):
        return False
    declarado = ld.papel_declarado(corpo, eixo_vertical)
    if declarado is not None and declarado.vale and declarado.papel.tipo:
        return declarado.papel is pn.LONGARINA  # o nome diz (LG- sim; C-, MF- não)
    if _cantoneira(corpo):
        return False  # diagonal de cantoneira não é longarina
    if (
        g is not None
        and ligacoes is not None
        and _morre_num_pilar(g, corpo, ligacoes, eixo_vertical)
    ):
        return False  # mão-francesa: sai do meio de um pilar
    return True


def _alturas(corpo: ld.CorpoDoModelo, iv: int) -> tuple[float, float]:
    a, b = ld._pontas_na_ordem(corpo)
    return min(a[iv], b[iv]), max(a[iv], b[iv])


def _meio(a: Ponto3, b: Ponto3) -> Ponto3:
    return ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, (a[2] + b[2]) / 2)


def lances_sem_chapa(
    g: ld.GeometriaDoModelo, eixo_vertical: str, chapas: Sequence[ChapaDoPiso]
) -> list[ChapaDoPiso]:
    """Os lances de escada modelados só com as longarinas (sem a chapa ou a grade dos degraus):
    duas barras de perfil U, I ou W paralelas, lado a lado (0,50 a 1,60 m), inclinadas de 30° a
    60°. Cada par vira uma chapa de lance (sem peso: o dos degraus é informado), apoiada nas
    duas, para a carga da escada chegar a elas."""
    cima = tv.vertical(eixo_vertical)
    ja_com_chapa = {
        corpo.nome
        for c in chapas
        if e_escada(c.inclinacao_graus)
        for corpo, _, _ in vigas_que_apoiam(g, c)
    }
    todas_as_ligacoes = ld.ligacoes(g)
    iv = ld._indice_vertical(eixo_vertical)
    candidatas = [
        c
        for c in g.corpos
        if c.nome not in ja_com_chapa
        and _pode_ser_longarina(c, eixo_vertical, g, todas_as_ligacoes)
    ]
    pares: list[tuple[float, ld.CorpoDoModelo, ld.CorpoDoModelo]] = []
    for i, a in enumerate(candidatas):
        ua = tv._unitario(a.vetor)
        for b in candidatas[i + 1 :]:
            ub = tv._unitario(b.vetor)
            if ua is None or ub is None or abs(tv._dot(ua, ub)) < 0.995:
                continue
            w = tv._sub(b.inicio, a.inicio)
            perpendicular = tv._sub(w, tuple(tv._dot(w, ua) * x for x in ua))
            largura = math.hypot(*perpendicular)
            if not LARGURA_MINIMA_DA_ESCADA_M <= largura <= LARGURA_MAXIMA_DA_ESCADA_M:
                continue
            if abs(tv._dot(perpendicular, cima)) > 0.15 * largura:
                continue  # uma em cima da outra: não é lance
            (baixo_a, alto_a), (baixo_b, alto_b) = _alturas(a, iv), _alturas(b, iv)
            if (
                abs(baixo_a - baixo_b) > MESMO_NIVEL_DO_LANCE_M
                or abs(alto_a - alto_b) > MESMO_NIVEL_DO_LANCE_M
            ):
                continue  # o lance liga os mesmos dois níveis nas duas longarinas
            sentido = 1.0 if tv._dot(ua, ub) > 0 else -1.0
            ta = (0.0, a.comprimento_m)
            tb = sorted(tv._dot(tv._sub(p, a.inicio), ua) for p in (b.inicio, b.fim))
            junto = min(ta[1], tb[1]) - max(ta[0], tb[0])
            if junto < 0.6 * min(a.comprimento_m, b.comprimento_m):
                continue
            pares.append((largura, a, b if sentido > 0 else replace(b, inicio=b.fim, fim=b.inicio)))
    usadas: set[str] = set()
    lances: list[ChapaDoPiso] = []
    for largura, a, b in sorted(pares, key=lambda par: par[0]):
        if a.nome in usadas or b.nome in usadas:
            continue
        usadas.update((a.nome, b.nome))
        ua = tv._unitario(a.vetor)
        lado = tv._unitario(tv._sub(b.inicio, a.inicio))
        if ua is None or lado is None:
            continue
        normal = tv._unitario(tv._cross(ua, lado))
        if normal is None:
            continue
        if tv._dot(normal, cima) < 0:
            normal = (-normal[0], -normal[1], -normal[2])
        if tv._dot(normal, cima) < COS_PISO * 0.99:
            continue

        def subir(p: Sequence[float], corpo: ld.CorpoDoModelo, n: Ponto3 = normal) -> Ponto3:
            h = (corpo.secao_mm[0] / 1e3 if corpo.secao_mm else ALTURA_PADRAO_M) / 2
            return (p[0] + h * n[0], p[1] + h * n[1], p[2] + h * n[2])

        contorno = (subir(a.inicio, a), subir(a.fim, a), subir(b.fim, b), subir(b.inicio, b))
        corpo = ld.CorpoDoModelo(
            nome=f"{PREFIXO_DO_LANCE}{a.nome} e {b.nome}",
            item="",
            descricao="lance sem chapa no modelo (pelas longarinas)",
            inicio=_meio(contorno[0], contorno[3]),
            fim=_meio(contorno[1], contorno[2]),
            comprimento_m=a.comprimento_m,
            forma=ld.FORMA_CHAPA,
            secao_mm=(largura * 1e3, 0.0),
            contorno=contorno,
        )
        origem = contorno[0]
        e1, e2 = _base(normal, ua)
        poligono = tuple(
            (tv._dot(tv._sub(p, origem), e1), tv._dot(tv._sub(p, origem), e2)) for p in contorno
        )
        inclinacao = math.degrees(math.acos(max(-1.0, min(1.0, tv._dot(normal, cima)))))
        lances.append(
            ChapaDoPiso(corpo, origem, e1, e2, normal, poligono, (), "longarinas", inclinacao)
        )
    return lances


def vigas_que_apoiam(
    g: ld.GeometriaDoModelo, chapa: ChapaDoPiso
) -> list[tuple[ld.CorpoDoModelo, Ponto2, Ponto2]]:
    """As barras logo abaixo da chapa, quase paralelas a ela, com a projeção no plano dela."""
    xs = [p[0] for p in chapa.poligono]
    ys = [p[1] for p in chapa.poligono]
    folga_planta = 0.10
    espessura = chapa.corpo.secao_mm[1] / 1e3 if chapa.corpo.secao_mm else 0.0
    resultado = []
    for corpo in g.corpos:
        if not corpo.e_barra or corpo.forma == ld.FORMA_BLOCO:
            continue
        eixo = tv._unitario(corpo.vetor)
        if eixo is None or abs(tv._dot(eixo, chapa.normal)) > COS_PARALELA:
            continue
        meio = tuple((a + b) / 2 for a, b in zip(corpo.inicio, corpo.fim, strict=True))
        altura = (corpo.secao_mm[0] / 1e3) if corpo.secao_mm else ALTURA_PADRAO_M
        # A origem de um contorno está numa face da chapa; a do retângulo, no meio da espessura.
        abaixo = -chapa.altura(meio)
        if not -FOLGA_M <= abaixo <= altura + espessura + FOLGA_M:
            continue
        a, b = chapa.no_plano(corpo.inicio), chapa.no_plano(corpo.fim)
        if (
            max(a[0], b[0]) < min(xs) - folga_planta
            or min(a[0], b[0]) > max(xs) + folga_planta
            or max(a[1], b[1]) < min(ys) - folga_planta
            or min(a[1], b[1]) > max(ys) + folga_planta
        ):
            continue
        resultado.append((corpo, a, b))
    return resultado


# ---------------------------------------------------------------------------------------------
# Distribuição
# ---------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class InfluenciaNaViga:
    """O que uma chapa manda para uma viga (sem a carga): área projetada e o trecho."""

    viga: str
    chapa: str
    area_projetada_m2: float
    trecho_m: float
    comprimento_m: float
    #: O trecho da viga sob a chapa: do início ao fim, a partir da ponta inicial da viga (m).
    de_m: float = 0.0
    ate_m: float = 0.0
    #: A parte da chapa que vai para esta viga (0 a 1).
    fracao: float = 0.0


@dataclass(frozen=True)
class CargaNaViga:
    caso: str
    viga: str
    kN_m: float  # uniforme na viga inteira (total ÷ comprimento) ou só no trecho (``parcial``)
    total_kN: float
    trecho_m: float
    comprimento_m: float
    chapas: tuple[str, ...]
    de_m: float = 0.0
    ate_m: float = 0.0
    #: A carga vai só no trecho ``de_m``–``ate_m`` (kN/m = total ÷ trecho), não na viga inteira.
    parcial: bool = False

    @property
    def comprimento_carregado_m(self) -> float:
        return self.trecho_m if self.parcial else self.comprimento_m


@dataclass(frozen=True)
class DistribuicaoDoPiso:
    chapas: tuple[ChapaDoPiso, ...]
    fora: tuple[ChapaFora, ...]
    influencias: tuple[InfluenciaNaViga, ...]
    cargas: tuple[CargaNaViga, ...]
    avisos: tuple[str, ...]

    @property
    def casos(self) -> tuple[str, ...]:
        return tuple(dict.fromkeys(c.caso for c in self.cargas))

    def do_caso(self, caso: str) -> list[CargaNaViga]:
        return [c for c in self.cargas if c.caso == caso]

    def total(self, caso: str) -> float:
        return sum(c.total_kN for c in self.cargas if c.caso == caso)

    @property
    def area_distribuida_m2(self) -> float:
        return sum(i.area_projetada_m2 for i in self.influencias)


Viga = tuple[ld.CorpoDoModelo, Ponto2, Ponto2]


def direcoes_das_vigas(vigas: Sequence[Viga]) -> list[tuple[Ponto2, float, list[Viga]]]:
    """As vigas sob a chapa agrupadas pela direção, no plano dela: (direção, comprimento somado,
    vigas), da direção com mais comprimento de viga para a de menos."""
    grupos: list[tuple[Ponto2, float, list[Viga]]] = []
    for viga in sorted(vigas, key=lambda v: -math.dist(v[1], v[2])):
        _, a, b = viga
        comprimento = math.dist(a, b)
        if comprimento <= 1e-9:
            continue
        d = ((b[0] - a[0]) / comprimento, (b[1] - a[1]) / comprimento)
        for i, (direcao, soma, lista) in enumerate(grupos):
            if abs(d[0] * direcao[0] + d[1] * direcao[1]) >= COS_MESMA_DIRECAO:
                grupos[i] = (direcao, soma + comprimento, [*lista, viga])
                break
        else:
            grupos.append((d, comprimento, [viga]))
    return sorted(grupos, key=lambda grupo: -grupo[1])


def vigas_de_apoio(vigas: Sequence[Viga], sentido: str) -> tuple[list[Viga], Ponto2 | None]:
    """As vigas que apoiam a chapa no sentido escolhido e a direção delas (``None`` nos dois
    sentidos: todas apoiam). Sem vigas na outra direção, "outra direção" fica na principal."""
    if sentido not in (SENTIDO_UM, SENTIDO_UM_OUTRO):
        return list(vigas), None
    grupos = direcoes_das_vigas(vigas)
    if not grupos:
        return list(vigas), None
    indice = 1 if sentido == SENTIDO_UM_OUTRO and len(grupos) > 1 else 0
    return grupos[indice][2], grupos[indice][0]


def _viga_do_ponto(
    ponto: Ponto2, vigas: Sequence[Viga], direcao: Ponto2 | None
) -> tuple[ld.CorpoDoModelo, float]:
    """A viga que recebe o pedaço da chapa neste ponto, e a posição (0 a 1) ao longo dela.

    Nos dois sentidos, a viga mais perto. Num sentido, o pedaço segue pela faixa perpendicular às
    vigas de apoio até a primeira delas (metade do vão para cada lado; a ponta em balanço vai
    para a única viga que a faixa encontra); a faixa que não encontra viga vai para a mais perto.
    """
    if direcao is not None:
        sx, sy = -direcao[1], direcao[0]  # o vão: perpendicular às vigas de apoio
        melhor: tuple[float, ld.CorpoDoModelo, float] | None = None
        for corpo, a, b in vigas:
            dx, dy = b[0] - a[0], b[1] - a[1]
            denominador = sx * dy - sy * dx
            comprimento = math.hypot(dx, dy)
            if abs(denominador) < 1e-9 or comprimento <= 0:
                continue
            ax, ay = a[0] - ponto[0], a[1] - ponto[1]
            salto = (ax * dy - ay * dx) / denominador  # ao longo do vão
            t = (ax * sy - ay * sx) / denominador  # ao longo da viga
            folga = FOLGA_DA_PONTA_M / comprimento
            if -folga <= t <= 1 + folga and (melhor is None or abs(salto) < melhor[0]):
                melhor = (abs(salto), corpo, max(0.0, min(1.0, t)))
        if melhor is not None:
            return melhor[1], melhor[2]
    (_, t), corpo = min(
        ((distancia_ao_segmento(ponto, a, b), corpo) for corpo, a, b in vigas),
        key=lambda par: par[0][0],
    )
    return corpo, t


def _amostras(chapa: ChapaDoPiso, passo: float) -> list[Ponto2]:
    """Os centros dos quadrados de lado ``passo`` que caem na chapa (fora das aberturas)."""
    xs = [p[0] for p in chapa.poligono]
    ys = [p[1] for p in chapa.poligono]
    pontos = []
    x = min(xs) + passo / 2
    while x < max(xs):
        y = min(ys) + passo / 2
        while y < max(ys):
            ponto = (x, y)
            if dentro(ponto, chapa.poligono) and not any(dentro(ponto, a) for a in chapa.aberturas):
                pontos.append(ponto)
            y += passo
        x += passo
    return pontos


def _passo(chapa: ChapaDoPiso) -> float:
    xs = [p[0] for p in chapa.poligono]
    ys = [p[1] for p in chapa.poligono]
    return max(0.02, min(0.10, min(max(xs) - min(xs), max(ys) - min(ys)) / AMOSTRAS_POR_LADO))


def influencias(
    g: ld.GeometriaDoModelo, chapa: ChapaDoPiso, sentido: str = SENTIDO_DOIS
) -> tuple[list[InfluenciaNaViga], float, list[str]]:
    """A área de influência de cada viga sob a chapa, o maior balanço (m) e os avisos.

    Balanço é o quanto a chapa passa da envoltória das vigas que a apoiam (o que fica entre elas é
    vão da chapa, não balanço). A conta só depende do esqueleto: fica guardada enquanto ele não
    muda (a página a pede a cada clique)."""
    resultado, balanco, avisos = _influencias_guardadas(g, chapa, sentido)
    return list(resultado), balanco, list(avisos)


def _partes(
    g: ld.GeometriaDoModelo, chapa: ChapaDoPiso, sentido: str, passo: float
) -> tuple[list[Viga], list[pp.Parte]]:
    """As vigas que apoiam a chapa no sentido escolhido e a chapa repartida entre elas, pelos
    painéis da grade de vigas (:mod:`core.paineis_do_piso`)."""
    todas = vigas_que_apoiam(g, chapa)
    if not todas:
        return [], []
    vigas, direcao = vigas_de_apoio(todas, sentido)
    no_plano = [pp.VigaNoPlano(corpo.nome, a, b) for corpo, a, b in vigas]
    por_nome = {corpo.nome: (corpo, a, b) for corpo, a, b in vigas}

    def viga_do_ponto(ponto: Ponto2, candidatas: Sequence[pp.VigaNoPlano]) -> str:
        escolhidas = [por_nome[v.nome] for v in candidatas if v.nome in por_nome] or vigas
        return _viga_do_ponto(ponto, escolhidas, direcao)[0].nome

    partes = pp.dividir(chapa.poligono, chapa.aberturas, no_plano, viga_do_ponto, passo)
    return vigas, partes


@functools.lru_cache(maxsize=256)
def _influencias_guardadas(
    g: ld.GeometriaDoModelo, chapa: ChapaDoPiso, sentido: str
) -> tuple[tuple[InfluenciaNaViga, ...], float, tuple[str, ...]]:
    vigas, partes = _partes(g, chapa, sentido, _passo(chapa))
    if not vigas:
        return (
            (),
            0.0,
            (f"{chapa.nome}: nenhuma viga logo abaixo da chapa — a carga dela fica de fora.",),
        )
    total = sum(p.area_m2 for p in partes)
    if total <= 0:
        return (), 0.0, (f"{chapa.nome}: o contorno não tem área para distribuir.",)
    # O que fica entre as vigas é vão da chapa; fora da envoltória delas, balanço.
    envoltoria = envoltoria_convexa([p for _, a, b in vigas for p in (a, b)])
    maior_distancia = max(fora_da_envoltoria(p, envoltoria) for p in chapa.poligono)
    acumulado: dict[str, float] = {}
    trechos: dict[str, tuple[float, float]] = {}
    por_nome = {corpo.nome: (corpo, a, b) for corpo, a, b in vigas}
    for parte in partes:
        corpo, a, b = por_nome[parte.viga]
        acumulado[parte.viga] = acumulado.get(parte.viga, 0.0) + parte.area_m2
        ts = [distancia_ao_segmento(p, a, b)[1] for p in parte.poligono]
        inicio, fim = trechos.get(parte.viga, (min(ts), max(ts)))
        trechos[parte.viga] = (min(inicio, *ts), max(fim, *ts))
    area_projetada = chapa.area_projetada_m2
    resultado = []
    for corpo, _, _ in vigas:
        if corpo.nome not in acumulado:
            continue
        inicio, fim = trechos[corpo.nome]
        comprimento = corpo.comprimento_m
        fracao = acumulado[corpo.nome] / total
        resultado.append(
            InfluenciaNaViga(
                viga=corpo.nome,
                chapa=chapa.nome,
                area_projetada_m2=area_projetada * fracao,
                trecho_m=(fim - inicio) * comprimento,
                comprimento_m=comprimento,
                de_m=inicio * comprimento,
                ate_m=fim * comprimento,
                fracao=fracao,
            )
        )
    avisos = []
    if maior_distancia > BALANCO_SUSPEITO_M:
        avisos.append(
            f"{chapa.nome}: um ponto da chapa fica a {_n(maior_distancia)} m da viga mais perto "
            "(balanço da chapa) — confira se falta viga no esqueleto ou se o balanço é de "
            "propósito (a chapa precisa vencê-lo)."
        )
    return tuple(resultado), maior_distancia, tuple(avisos)


@dataclass(frozen=True)
class FaixaDeInfluencia:
    """Um pedaço da chapa (no espaço do modelo) e a viga que recebe a carga dele."""

    viga: str
    chapa: str
    pontos: tuple[Ponto3, ...]


@functools.lru_cache(maxsize=256)
def mapa_de_influencia(
    g: ld.GeometriaDoModelo, chapa: ChapaDoPiso, sentido: str = SENTIDO_DOIS, passo_m: float = 0.10
) -> tuple[FaixaDeInfluencia, ...]:
    """A chapa repartida entre as vigas que a recebem: o desenho da área de influência (as
    mesmas partes de :func:`influencias`: trapézios e triângulos de cada painel)."""
    _, partes = _partes(g, chapa, sentido, max(passo_m, _passo(chapa)))

    def no_espaco(x: float, y: float) -> Ponto3:
        o, a, b = chapa.origem, chapa.e1, chapa.e2
        return (o[0] + x * a[0] + y * b[0], o[1] + x * a[1] + y * b[1], o[2] + x * a[2] + y * b[2])

    return tuple(
        FaixaDeInfluencia(p.viga, chapa.nome, tuple(no_espaco(x, y) for x, y in p.poligono))
        for p in partes
    )


def distribuir(
    g: ld.GeometriaDoModelo,
    cargas_por_area: Mapping[str, float],
    eixo_vertical: str,
    *,
    chapas_escolhidas: Iterable[str] | None = None,
) -> DistribuicaoDoPiso:
    """Cada caso (kN/m² na projeção horizontal) nas vigas que apoiam as chapas escolhidas."""
    todas, fora = chapas_do_piso(g, eixo_vertical, com_lances=True)
    escolhidas = set(chapas_escolhidas) if chapas_escolhidas is not None else None
    chapas = [c for c in todas if escolhidas is None or c.nome in escolhidas]
    lista: list[InfluenciaNaViga] = []
    avisos: list[str] = []
    for chapa in chapas:
        resultado, _, avisos_da_chapa = influencias(g, chapa)
        lista.extend(resultado)
        avisos.extend(avisos_da_chapa)
    for f in fora:
        avisos.append(f"{f.nome}: {f.motivo}.")
    por_viga: dict[str, list[InfluenciaNaViga]] = {}
    for item in lista:
        por_viga.setdefault(item.viga, []).append(item)
    cargas: list[CargaNaViga] = []
    parciais: list[str] = []
    for caso, q in cargas_por_area.items():
        if not math.isfinite(q) or q == 0:
            continue
        for viga, itens in por_viga.items():
            comprimento = itens[0].comprimento_m
            total = q * sum(i.area_projetada_m2 for i in itens)
            trecho = min(comprimento, sum(i.trecho_m for i in itens))
            cargas.append(
                CargaNaViga(
                    caso=caso,
                    viga=viga,
                    kN_m=total / comprimento if comprimento > 0 else 0.0,
                    total_kN=total,
                    trecho_m=trecho,
                    comprimento_m=comprimento,
                    chapas=tuple(dict.fromkeys(i.chapa for i in itens)),
                    de_m=min(i.de_m for i in itens),
                    ate_m=max(i.ate_m for i in itens),
                )
            )
    for viga, itens in por_viga.items():
        trecho = min(itens[0].comprimento_m, sum(i.trecho_m for i in itens))
        if trecho < TRECHO_PARCIAL * itens[0].comprimento_m:
            parciais.append(f"{viga} ({_n(trecho)} de {_n(itens[0].comprimento_m)} m)")
    if parciais:
        avisos.append(
            f"Carga só em parte da viga: {ld._lista(parciais, 4)}. A tabela dá a carga uniforme "
            "na viga inteira (o mesmo total); para o momento sair certo, divida a viga no "
            "SolidWorks no fim da chapa ou aplique a carga só no trecho."
        )
    return DistribuicaoDoPiso(
        chapas=tuple(chapas),
        fora=tuple(fora),
        influencias=tuple(lista),
        cargas=tuple(cargas),
        avisos=tuple(avisos),
    )


# ---------------------------------------------------------------------------------------------
# Plano de cargas
# ---------------------------------------------------------------------------------------------
def cargas_por_area_do_plano(plano: pc.PlanoDeCargas) -> dict[str, float]:
    """Os casos do plano com carga por área (kN/m²), somada por caso."""
    resultado: dict[str, float] = {}
    for acao in plano.acoes:
        valor = sum(c.valor * c.quantidade for c in acao.cargas if c.unidade == "kN/m²")
        if valor:
            resultado[acao.codigo] = valor
    return resultado


def cargas_do_caso(
    d: DistribuicaoDoPiso, caso: str, nomes_no_simulation: Mapping[str, str] | None = None
) -> list[pc.CargaDoModelo]:
    """As linhas do plano: uma carga distribuída por viga (o corpo no SolidWorks)."""
    nomes = nomes_no_simulation or {}
    linhas = []
    for c in sorted(d.do_caso(caso), key=lambda c: c.viga):
        no_simulation = f" ({nomes[c.viga]})" if c.viga in nomes else ""
        linhas.append(
            pc.CargaDoModelo(
                elemento=f"{c.viga}{no_simulation}",
                valor=round(c.kN_m, 4),
                unidade="kN/m",
                direcao=VERTICAL,
                observacao=(
                    f"{_n(c.total_kN)} kN de {', '.join(c.chapas)}; trecho carregado "
                    f"{_n(c.trecho_m)} de {_n(c.comprimento_m)} m"
                ),
                quantidade=1,
                comprimento_m=c.comprimento_m,
            )
        )
    return linhas


def aplicar_no_plano(
    d: DistribuicaoDoPiso,
    plano: pc.PlanoDeCargas,
    cargas_por_area: Mapping[str, float],
    nomes_no_simulation: Mapping[str, str] | None = None,
) -> pc.PlanoDeCargas:
    """O plano com as cargas de cada caso nas vigas (as outras linhas do caso saem, menos o peso
    do guarda-corpo nas bordas, que tem envio próprio)."""
    for caso, q in cargas_por_area.items():
        linhas = cargas_do_caso(d, caso, nomes_no_simulation)
        if not linhas:
            continue
        anterior = plano.acao(caso)
        resumo = (
            f"{_n(q)} kN/m² nas chapas do esqueleto ({_n(d.area_distribuida_m2)} m² projetados), "
            f"pelas vigas que as apoiam: {_n(d.total(caso))} kN."
        )
        if anterior is None:
            acao = pc.nova_acao(caso, origem=ORIGEM, resumo=resumo, cargas=linhas)
        else:
            do_guarda_corpo = [
                c for c in anterior.cargas if c.observacao.startswith(MARCA_GUARDA_CORPO)
            ]
            if do_guarda_corpo and MARCA_GUARDA_CORPO in anterior.resumo:
                inicio = anterior.resumo.index(MARCA_GUARDA_CORPO)
                resumo += " | " + anterior.resumo[inicio:]
            acao = replace(
                anterior,
                origem=ORIGEM,
                resumo=resumo,
                cargas=tuple([*linhas, *do_guarda_corpo]),
                atualizado_em=pc.agora(),
            )
        plano = pc.com_acao(plano, acao)
    return plano


def csv_das_cargas(
    d: DistribuicaoDoPiso, nomes_no_simulation: Mapping[str, str] | None = None
) -> bytes:
    nomes = nomes_no_simulation or {}
    linhas = [
        "Caso;Viga (corpo no SolidWorks);Viga no Simulation;kN/m;Total (kN);Trecho carregado (m);Comprimento (m);Chapas"
    ]
    for c in d.cargas:
        linhas.append(
            ";".join(
                [
                    c.caso,
                    c.viga,
                    nomes.get(c.viga, ""),
                    _n(c.kN_m, 3).replace(".", ""),
                    _n(c.total_kN, 3).replace(".", ""),
                    _n(c.trecho_m, 3).replace(".", ""),
                    _n(c.comprimento_m, 3).replace(".", ""),
                    ", ".join(c.chapas),
                ]
            )
        )
    return ("\r\n".join(linhas) + "\r\n").encode("utf-8-sig")
