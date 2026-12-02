"""A área de influência de cada viga sob uma chapa, pelos painéis da grade de vigas.

A chapa (no plano dela, em m) é cortada pelas vigas que a atravessam de ponta a ponta: cada pedaço
é um **painel**, cercado por vigas (ou por borda livre). Dentro de um painel, cada ponto vai para a
viga do contorno mais perto — a regra das charneiras: entre duas vigas paralelas, metade do vão
para cada uma; num canto, a bissetriz (45° quando as vigas são ortogonais). Como a distância a uma
reta é linear de um lado dela, cada parte é o painel recortado por semiplanos: polígonos exatos
(trapézios e triângulos), que nunca passam por cima de outra viga.

O painel que a regra não resolve (sem viga no contorno, ou com uma viga que termina no meio dele)
vai pelo caminho antigo: pedacinhos de ``passo`` m, cada um para a viga mais perto.

A soma das áreas é a da chapa (menos as aberturas), por construção.

Sem Streamlit.
"""

from __future__ import annotations

import functools
import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass

Ponto2 = tuple[float, float]

TOLERANCIA_M = 0.12  # a viga a até isso da borda do painel é contorno dele
FOLGA_DA_PONTA_M = 0.10  # a viga corta o painel se cobre a corda dele com esta folga
AREA_MINIMA_M2 = 1e-5
COS_COLINEAR = 0.999
DISTANCIA_COLINEAR_M = 0.03


@dataclass(frozen=True)
class VigaNoPlano:
    nome: str
    a: Ponto2
    b: Ponto2

    @property
    def comprimento(self) -> float:
        return math.dist(self.a, self.b)

    @property
    def direcao(self) -> Ponto2:
        c = self.comprimento or 1.0
        return ((self.b[0] - self.a[0]) / c, (self.b[1] - self.a[1]) / c)

    @property
    def normal(self) -> Ponto2:
        u = self.direcao
        return (-u[1], u[0])

    def distancia(self, p: Ponto2) -> float:
        """Distância com sinal à reta da viga."""
        n = self.normal
        return (p[0] - self.a[0]) * n[0] + (p[1] - self.a[1]) * n[1]

    def ao_longo(self, p: Ponto2) -> float:
        """Posição (m) ao longo da viga, a partir da ponta a."""
        u = self.direcao
        return (p[0] - self.a[0]) * u[0] + (p[1] - self.a[1]) * u[1]


@dataclass(frozen=True)
class Parte:
    """Um pedaço da chapa e a viga que o recebe."""

    viga: str
    poligono: tuple[Ponto2, ...]
    area_m2: float  # já sem as aberturas


def area(pontos: Sequence[Ponto2]) -> float:
    soma = 0.0
    n = len(pontos)
    for i in range(n):
        x1, y1 = pontos[i]
        x2, y2 = pontos[(i + 1) % n]
        soma += x1 * y2 - x2 * y1
    return abs(soma) / 2


def centroide(pontos: Sequence[Ponto2]) -> Ponto2:
    return (sum(p[0] for p in pontos) / len(pontos), sum(p[1] for p in pontos) / len(pontos))


def dentro(ponto: Ponto2, poligono: Sequence[Ponto2]) -> bool:
    x, y = ponto
    resultado = False
    n = len(poligono)
    for i in range(n):
        x1, y1 = poligono[i]
        x2, y2 = poligono[(i + 1) % n]
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            resultado = not resultado
    return resultado


def recortar(poligono: Sequence[Ponto2], f: Callable[[Ponto2], float]) -> list[Ponto2]:
    """O polígono onde ``f(p) <= 0`` (f linear): Sutherland–Hodgman contra um semiplano."""
    saida: list[Ponto2] = []
    n = len(poligono)
    for i in range(n):
        p, q = poligono[i], poligono[(i + 1) % n]
        fp, fq = f(p), f(q)
        if fp <= 0:
            saida.append(p)
        if (fp < 0 < fq) or (fq < 0 < fp):
            t = fp / (fp - fq)
            saida.append((p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1])))
    return saida


def _do_lado(viga: VigaNoPlano, sinal: float, p: Ponto2) -> float:
    return sinal * viga.distancia(p)


def _ao_longo_de(viga: VigaNoPlano, corte: float, sinal: float, p: Ponto2) -> float:
    return sinal * (viga.ao_longo(p) - corte)


def _mais_perto(
    vigas: Sequence[VigaNoPlano], sinais: Sequence[float], i: int, j: int, p: Ponto2
) -> float:
    """Negativo onde a viga i fica mais perto que a j (distâncias com o sinal do painel)."""
    return sinais[i] * vigas[i].distancia(p) - sinais[j] * vigas[j].distancia(p)


def _corda(poligono: Sequence[Ponto2], viga: VigaNoPlano) -> tuple[float, float] | None:
    """Onde a reta da viga cruza o polígono: (de, até) ao longo da viga."""
    ts: list[float] = []
    n = len(poligono)
    for i in range(n):
        p, q = poligono[i], poligono[(i + 1) % n]
        dp, dq = viga.distancia(p), viga.distancia(q)
        if dp == 0:
            ts.append(viga.ao_longo(p))
        if (dp < 0 < dq) or (dq < 0 < dp):
            t = dp / (dp - dq)
            ts.append(viga.ao_longo((p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1]))))
    return (min(ts), max(ts)) if ts else None


def _corta(poligono: Sequence[Ponto2], viga: VigaNoPlano) -> bool:
    """A viga atravessa o painel de borda a borda (e o divide em dois)?"""
    d = [viga.distancia(p) for p in poligono]
    if max(d) <= TOLERANCIA_M or min(d) >= -TOLERANCIA_M:
        return False
    corda = _corda(poligono, viga)
    if corda is None:
        return False
    return -FOLGA_DA_PONTA_M <= corda[0] and corda[1] <= viga.comprimento + FOLGA_DA_PONTA_M


def paineis(poligono: Sequence[Ponto2], vigas: Sequence[VigaNoPlano]) -> list[list[Ponto2]]:
    """A chapa cortada pelas vigas que a atravessam (as mais compridas primeiro)."""
    pedacos = [list(poligono)]
    for viga in sorted(vigas, key=lambda v: -v.comprimento):
        novos: list[list[Ponto2]] = []
        for pedaco in pedacos:
            if not _corta(pedaco, viga):
                novos.append(pedaco)
                continue
            for lado in (1.0, -1.0):
                parte = recortar(pedaco, functools.partial(_do_lado, viga, lado))
                if len(parte) >= 3 and area(parte) > AREA_MINIMA_M2:
                    novos.append(parte)
        pedacos = novos
    return pedacos


def _sobreposicao(poligono: Sequence[Ponto2], viga: VigaNoPlano) -> float:
    ao_longo = [viga.ao_longo(p) for p in poligono]
    return min(max(ao_longo), viga.comprimento) - max(min(ao_longo), 0.0)


def _do_contorno(poligono: Sequence[Ponto2], viga: VigaNoPlano) -> bool:
    d = [viga.distancia(p) for p in poligono]
    de_um_lado = min(d) >= -TOLERANCIA_M or max(d) <= TOLERANCIA_M
    encosta = min(abs(x) for x in d) <= TOLERANCIA_M
    return de_um_lado and encosta and _sobreposicao(poligono, viga) > 0.05


def _no_meio(poligono: Sequence[Ponto2], viga: VigaNoPlano) -> bool:
    """A viga entra no painel sem atravessá-lo (termina no meio dele)."""
    d = [viga.distancia(p) for p in poligono]
    if max(d) <= TOLERANCIA_M or min(d) >= -TOLERANCIA_M:
        return False
    if _sobreposicao(poligono, viga) <= 0.05:
        return False
    passos = 8
    for i in range(passos + 1):
        t = i / passos
        p = (viga.a[0] + t * (viga.b[0] - viga.a[0]), viga.a[1] + t * (viga.b[1] - viga.a[1]))
        if dentro(p, poligono):
            return True
    return False


def _colineares(vigas: Sequence[VigaNoPlano]) -> list[list[VigaNoPlano]]:
    grupos: list[list[VigaNoPlano]] = []
    for viga in vigas:
        for grupo in grupos:
            ref = grupo[0]
            cos = abs(ref.direcao[0] * viga.direcao[0] + ref.direcao[1] * viga.direcao[1])
            if (
                cos >= COS_COLINEAR
                and abs(ref.distancia(viga.a)) <= DISTANCIA_COLINEAR_M
                and abs(ref.distancia(viga.b)) <= DISTANCIA_COLINEAR_M
            ):
                grupo.append(viga)
                break
        else:
            grupos.append([viga])
    return grupos


def _partes_exatas(
    painel: Sequence[Ponto2], contorno: Sequence[VigaNoPlano]
) -> list[tuple[str, list[Ponto2]]]:
    grupos = _colineares(contorno)
    centro = centroide(painel)
    referencias = [g[0] for g in grupos]
    sinais = [1.0 if r.distancia(centro) >= 0 else -1.0 for r in referencias]

    partes: list[tuple[str, list[Ponto2]]] = []
    for i, grupo in enumerate(grupos):
        celula = list(painel)
        for j in range(len(grupos)):
            if j != i and len(celula) >= 3:
                celula = recortar(celula, functools.partial(_mais_perto, referencias, sinais, i, j))
        if len(celula) < 3 or area(celula) <= AREA_MINIMA_M2:
            continue
        if len(grupo) == 1:
            partes.append((grupo[0].nome, celula))
            continue
        # Vigas em linha (a viga partida num nó): corte perpendicular entre uma e a outra.
        ref = grupo[0]
        ordem = sorted(grupo, key=lambda v: min(ref.ao_longo(v.a), ref.ao_longo(v.b)))
        faixas = [
            (min(ref.ao_longo(v.a), ref.ao_longo(v.b)), max(ref.ao_longo(v.a), ref.ao_longo(v.b)))
            for v in ordem
        ]
        cortes = [(faixas[k][1] + faixas[k + 1][0]) / 2 for k in range(len(faixas) - 1)]
        for k, viga in enumerate(ordem):
            pedaco = celula
            if k > 0:
                pedaco = recortar(pedaco, functools.partial(_ao_longo_de, ref, cortes[k - 1], -1.0))
            if k < len(cortes) and len(pedaco) >= 3:
                pedaco = recortar(pedaco, functools.partial(_ao_longo_de, ref, cortes[k], 1.0))
            if len(pedaco) >= 3 and area(pedaco) > AREA_MINIMA_M2:
                partes.append((viga.nome, pedaco))
    return partes


def _amostras(poligono: Sequence[Ponto2], passo: float) -> list[Ponto2]:
    xs = [p[0] for p in poligono]
    ys = [p[1] for p in poligono]
    pontos = []
    x = min(xs) + passo / 2
    while x < max(xs):
        y = min(ys) + passo / 2
        while y < max(ys):
            if dentro((x, y), poligono):
                pontos.append((x, y))
            y += passo
        x += passo
    return pontos


def dividir(
    poligono: Sequence[Ponto2],
    aberturas: Sequence[Sequence[Ponto2]],
    vigas: Sequence[VigaNoPlano],
    viga_do_ponto: Callable[[Ponto2, Sequence[VigaNoPlano]], str],
    passo: float,
) -> list[Parte]:
    """A chapa repartida entre as vigas: uma lista de partes (polígono, viga, área líquida).

    ``viga_do_ponto`` escolhe a viga de um ponto no caminho antigo (painel sem contorno)."""
    if not vigas or len(poligono) < 3:
        return []
    brutas: list[tuple[str, list[Ponto2], float]] = []
    for painel in paineis(poligono, vigas):
        a_painel = area(painel)
        if a_painel <= AREA_MINIMA_M2:
            continue
        contorno = [v for v in vigas if _do_contorno(painel, v)]
        no_meio = [v for v in vigas if v not in contorno and _no_meio(painel, v)]
        if contorno and not no_meio:
            for nome, celula in _partes_exatas(painel, contorno):
                brutas.append((nome, celula, area(celula)))
            continue
        candidatas = [*contorno, *no_meio] or list(vigas)
        pontos = _amostras(painel, passo)
        if not pontos:
            centro = centroide(painel)
            brutas.append((viga_do_ponto(centro, candidatas), painel, a_painel))
            continue
        cada = a_painel / len(pontos)
        meio = passo / 2
        for x, y in pontos:
            quadrado = [
                (x - meio, y - meio),
                (x + meio, y - meio),
                (x + meio, y + meio),
                (x - meio, y + meio),
            ]
            brutas.append((viga_do_ponto((x, y), candidatas), quadrado, cada))
    # As aberturas: a área de cada uma sai das partes onde ela cai (por amostras).
    descontos = [0.0] * len(brutas)
    for abertura in aberturas:
        if len(abertura) < 3:
            continue
        a_abertura = area(abertura)
        passo_da_abertura = max(0.005, math.sqrt(a_abertura) / 30)
        pontos = _amostras(abertura, passo_da_abertura)
        if not pontos:
            continue
        cada = a_abertura / len(pontos)
        for p in pontos:
            for k, (_, celula, _) in enumerate(brutas):
                if dentro(p, celula):
                    descontos[k] += cada
                    break
    partes = []
    for (nome, celula, a), desconto in zip(brutas, descontos, strict=True):
        liquida = max(0.0, a - desconto)
        if liquida > AREA_MINIMA_M2:
            partes.append(Parte(nome, tuple(celula), liquida))
    return partes
