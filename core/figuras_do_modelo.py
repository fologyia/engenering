"""Figuras do modelo estrutural para o memorial, como as de um memorial feito à mão sobre o Robot.

* o modelo em 3D com os perfis de verdade e os apoios;
* as barras coloridas pela seção, com a legenda dos perfis;
* as elevações de cada fila (plano XZ) e de cada eixo (plano YZ) e as plantas de cada nível, com o
  número de cada barra;
* as cargas de cada caso (o pente de setas nas barras, com o valor), inclusive o vento que o Robot
  simula nos eixos locais de cada barra, levado aos eixos globais (:mod:`core.robot_cargas`);
* as barras de um grupo (pilares, vigas, contraventamentos) destacadas e numeradas.

Tudo sai em PNG pelo núcleo da cena 3D (:mod:`core.cena_3d`, :mod:`core.cena_3d_png`). Os dados vêm
do modelo gravado no projeto: o do Robot (nós, barras, seções, cargas) ou o do SolidWorks (o
esqueleto da macro com os esforços do Simulation, :func:`da_estrutura_do_solidworks`). As duas
fontes viram a mesma :class:`Estrutura` (eixos globais com Z para cima, em metros), e as figuras
saem iguais. Uma figura que não dá para desenhar devolve ``None``: o memorial segue sem ela.

Sem Streamlit.
"""

from __future__ import annotations

import math
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from core import cena_3d as c3

#: Paleta das seções (uma cor por perfil), legível impressa e em tela.
CORES_DAS_SECOES = (
    "#1f6fb2",
    "#d2492a",
    "#2e9b5f",
    "#8e44ad",
    "#c48a00",
    "#00838f",
    "#c2185b",
    "#5d4037",
    "#546e7a",
    "#7cb342",
)
COR_DO_MODELO = "#2f8f8a"
COR_DA_CARGA = "#c62828"
COR_APAGADA = "#9aa5b1"
TOLERANCIA_M = 0.02
LARGURA_PX = 1100.0


@dataclass(frozen=True)
class Barra:
    numero: str
    inicio: c3.Ponto
    fim: c3.Ponto
    secao: str  # o nome no programa de análise
    perfil: str  # o nome no catálogo do programa ("" quando não reconhecido)
    material: str
    tipo: str = ""  # Pilar, Viga, Contraventamento…
    gama: float | None = None
    nome: str = ""  # SolidWorks: a viga do Simulation ("Viga-12(…)"), o nome nos registros
    corpo: str = ""  # SolidWorks: o corpo do esqueleto, o nome no plano de cargas
    alma: c3.Ponto | None = None  # direção da alma (SolidWorks), para desenhar o perfil girado

    @property
    def comprimento(self) -> float:
        return math.dist(self.inicio, self.fim)


@dataclass(frozen=True)
class Estrutura:
    barras: tuple[Barra, ...]
    apoios: tuple[tuple[str, c3.Ponto, str], ...] = ()  # (nó, ponto, vínculo)
    nome: str = ""
    cores: Mapping[str, str] = field(default_factory=dict)  # seção → cor

    @property
    def secoes(self) -> list[str]:
        return list(dict.fromkeys(b.secao for b in sorted(self.barras, key=_ordem_da_barra)))


def _ordem_da_barra(b: Barra) -> tuple[int, str]:
    return (int(b.numero) if b.numero.isdigit() else 10**9, b.numero)


def da_estrutura_do_robot(modelo: Mapping[str, Any]) -> Estrutura | None:
    """A estrutura do modelo do Robot gravado no projeto (``None`` sem nós e barras)."""
    from core import robot
    from core import robot_cargas as rc

    nos = modelo.get("nos") or {}
    fichas = modelo.get("barras") or {}
    if not nos or not fichas:
        return None
    dados = robot.dados_do_modelo(modelo)
    barras = []
    for numero, ficha in fichas.items():
        try:
            a, b = (tuple(float(v) for v in nos[str(n)]) for n in ficha["nos"])
        except (KeyError, TypeError, ValueError):
            continue
        cfg = dados.membros.get(str(numero))
        barras.append(
            Barra(
                str(numero),
                a,  # type: ignore[arg-type]
                b,  # type: ignore[arg-type]
                str(ficha.get("secao") or ""),
                (cfg.perfil if cfg else "") or robot.perfil_do_robot(str(ficha.get("secao") or "")),
                str(ficha.get("material") or ""),
                cfg.tipo if cfg and cfg.tipo != "—" else "",
                ficha.get("gama"),
            )
        )
    if not barras:
        return None
    vinculos = rc.vinculos_dos_nos(modelo)
    apoios = []
    for no in modelo.get("nos_apoiados") or ():
        ponto = nos.get(str(no))
        if ponto:
            apoios.append((str(no), tuple(float(v) for v in ponto), vinculos.get(str(no), "")))
    return _estrutura(barras, apoios, str(modelo.get("nome") or ""))  # type: ignore[arg-type]


def _estrutura(
    barras: list[Barra], apoios: Sequence[tuple[str, c3.Ponto, str]], nome: str
) -> Estrutura:
    barras.sort(key=_ordem_da_barra)
    secoes = list(dict.fromkeys(b.secao for b in barras))
    cores = {s: CORES_DAS_SECOES[i % len(CORES_DAS_SECOES)] for i, s in enumerate(secoes)}
    return Estrutura(tuple(barras), tuple(apoios), nome, cores)


_NUMERO_DA_VIGA = re.compile(r"^[^\W\d_]+-(\d+)(?:\W|$)")
_ORDEM_DOS_TIPOS = {"Pilar": 0, "Viga": 1, "Contraventamento": 2}


def da_estrutura_do_solidworks(projeto: Mapping[str, Any]) -> Estrutura | None:
    """A estrutura do modelo do SolidWorks gravado no projeto: o esqueleto da macro (pontas,
    perfis e alma de cada corpo) com o que a página Esforços do modelo diz de cada barra (perfil,
    tipo e aço). ``None`` sem o esqueleto.

    Cada barra leva o número da viga do Simulation ("Viga-12(…)" → 12), o mesmo que aparece nos
    resultados e nos registros; se os números não servirem (faltando ou repetidos), as barras são
    numeradas em ordem (pilares, vigas, contraventamentos; de baixo para cima). Com os esforços
    importados, só entram os corpos que o Simulation calculou. Os eixos vão para a planta (Z para
    cima), como no Robot."""
    from core import cena_do_modelo as cm
    from core import esforcos_modelo as em
    from core import leitura_do_modelo as ld
    from core import vento_por_barras as vpb

    g = ld.geometria_do_projeto(projeto)
    dados = em.esforcos_do_projeto(projeto)
    corpos = cm._corpos(g)
    if not corpos:
        return None
    eixo = dados.eixo_vertical or "Y"
    do_simulation = cm.Nomes.do_projeto(g, dados).do_simulation
    if do_simulation and len(do_simulation) >= len(corpos) / 2:
        corpos = {nome: c for nome, c in corpos.items() if nome in do_simulation}
    perfis = ld.perfis_do_esqueleto(g)
    fichas = []
    for nome, corpo in corpos.items():
        viga = do_simulation.get(nome, "")
        cfg = dados.membros.get(viga) if viga else None
        tipo = cfg.tipo if cfg and cfg.tipo not in ("", "—") else ""
        tipo = tipo or ld.tipo_pela_geometria(corpo, eixo)[0]
        perfil = (cfg.perfil if cfg else "") or perfis.get(nome, ("", ""))[0]
        aco = (cfg.aco if cfg else "") or dados.parametros_do_tipo(tipo).aco
        a, b = vpb.para_a_planta(corpo.inicio, eixo), vpb.para_a_planta(corpo.fim, eixo)
        alma = vpb.para_a_planta(corpo.direcao_secao, eixo) if corpo.direcao_secao else None
        fichas.append((viga, nome, a, b, perfil or corpo.descricao or "—", perfil, aco, tipo, alma))
    numeros = [_NUMERO_DA_VIGA.match(f[0]) for f in fichas]
    if all(numeros) and len({m[1] for m in numeros if m}) == len(fichas):
        rotulos = [str(int(m[1])) for m in numeros if m]
    else:
        ordem = sorted(
            range(len(fichas)),
            key=lambda i: (
                _ORDEM_DOS_TIPOS.get(fichas[i][7], 3),
                round(min(fichas[i][2][2], fichas[i][3][2]), 2),
                round(fichas[i][2][0], 2),
                round(fichas[i][2][1], 2),
            ),
        )
        rotulos = [""] * len(fichas)
        for k, i in enumerate(ordem, start=1):
            rotulos[i] = str(k)
    barras = [
        Barra(numero, a, b, secao, perfil, aco, tipo, None, viga or nome, nome, alma)
        for numero, (viga, nome, a, b, secao, perfil, aco, tipo, alma) in zip(
            rotulos, fichas, strict=True
        )
    ]
    return _estrutura(
        barras, _apoios_do_solidworks(projeto, barras), str(projeto.get("nome") or "")
    )


def _apoios_do_solidworks(
    projeto: Mapping[str, Any], barras: Sequence[Barra]
) -> list[tuple[str, c3.Ponto, str]]:
    """Os pés das Reações nas bases (A1, A2…) com o vínculo lido dos momentos da macro; sem elas,
    o pé de cada pilar que chega ao nível mais baixo."""
    from core import reacoes_nas_bases as rb
    from core import vento_por_barras as vpb

    vinculos = {"engastado": "engastado", "articulado": "rotulado", "rotulado": "rotulado"}
    try:
        r = rb.do_projeto(projeto)
    except (ArithmeticError, KeyError, TypeError, ValueError):
        r = None
    if r is not None and any(pe.ponto is not None for pe in r.pes):
        return [
            (
                pe.rotulo,
                vpb.para_a_planta(pe.ponto, r.eixo_vertical),
                vinculos.get(pe.comportamento, ""),
            )
            for pe in r.pes
            if pe.ponto is not None
        ]
    if not barras:
        return []
    z0 = min(min(b.inicio[2], b.fim[2]) for b in barras)
    pes: dict[tuple[float, float], c3.Ponto] = {}
    for b in barras:
        if b.tipo != "Pilar":
            continue
        pe = b.inicio if b.inicio[2] <= b.fim[2] else b.fim
        if abs(pe[2] - z0) <= TOLERANCIA_M:
            pes.setdefault((round(pe[0], 2), round(pe[1], 2)), pe)
    return [(f"A{k}", p, "") for k, p in enumerate(pes.values(), start=1)]


# ---------------------------------------------------------------------------------------------
# Geometria: limites, planos e níveis
# ---------------------------------------------------------------------------------------------
def limites(est: Estrutura) -> tuple[tuple[float, float], tuple[float, float], tuple[float, float]]:
    pontos = [p for b in est.barras for p in (b.inicio, b.fim)]
    return tuple((min(p[i] for p in pontos), max(p[i] for p in pontos)) for i in range(3))  # type: ignore[return-value]


def _agrupar(valores: Iterable[float]) -> list[float]:
    saida: list[float] = []
    for v in sorted(valores):
        if not saida or abs(v - saida[-1]) > TOLERANCIA_M:
            saida.append(v)
    return saida


def barras_no_plano(est: Estrutura, eixo: int, valor: float) -> list[Barra]:
    """As barras com as duas pontas na coordenada ``valor`` do eixo (0 = X, 1 = Y, 2 = Z)."""
    return [
        b
        for b in est.barras
        if abs(b.inicio[eixo] - valor) <= TOLERANCIA_M and abs(b.fim[eixo] - valor) <= TOLERANCIA_M
    ]


def _vertical(b: Barra) -> bool:
    return abs(b.fim[2] - b.inicio[2]) > TOLERANCIA_M


def planos_de_elevacao(est: Estrutura, eixo: int) -> list[float]:
    """As filas (eixo 1: planos Y = c) ou os eixos (eixo 0: X = c) com pelo menos três barras,
    uma delas fora do plano horizontal (senão é só uma linha de vigas)."""
    candidatos = _agrupar(p[eixo] for b in est.barras for p in (b.inicio, b.fim))
    return [
        v
        for v in candidatos
        if len(no_plano := barras_no_plano(est, eixo, v)) >= 3
        and any(_vertical(b) for b in no_plano)
    ]


def niveis(est: Estrutura) -> list[float]:
    """As cotas com pelo menos duas barras horizontais: os pisos e plataformas."""
    candidatos = _agrupar(p[2] for b in est.barras for p in (b.inicio, b.fim))
    return [v for v in candidatos if len(barras_no_plano(est, 2, v)) >= 2]


def n(valor: float, casas: int = 2) -> str:
    if round(valor, casas) == 0:
        valor = 0.0
    return f"{valor:.{casas}f}".replace(".", ",")


# ---------------------------------------------------------------------------------------------
# Desenho
# ---------------------------------------------------------------------------------------------
def _secao(b: Barra) -> c3.Secao:
    from core import cena_do_modelo as cm

    return cm.secao_do_perfil(b.perfil or b.secao)


def _barra_da_cena(
    b: Barra,
    *,
    cor: str,
    perfil_real: bool,
    rotulo: str = "",
    destaque: bool = False,
) -> c3.BarraCena:
    return c3.BarraCena(
        b.numero,
        b.inicio,
        b.fim,
        _secao(b) if perfil_real else None,
        b.alma if perfil_real else None,
        cor,
        rotulo,
        destaque,
    )


def _apoios(est: Estrutura) -> tuple[c3.ApoioCena, ...]:
    tipos = {"engastado": c3.APOIO_ENGASTE, "rotulado": c3.APOIO_ARTICULADO}
    return tuple(c3.ApoioCena(p, tipos.get(v, c3.APOIO_DESCONHECIDO)) for _, p, v in est.apoios)


def _png(
    cena: c3.Cena,
    *,
    azimute: float,
    elevacao: float,
    largura: float = LARGURA_PX,
    altura: float = 760.0,
    perfil_real: bool = True,
    chao: bool = True,
    rotulos: int = 12,
    tamanho: float = 13.0,
) -> bytes | None:
    from core import cena_3d_png

    try:
        desenho = c3.projetar(
            cena,
            azimute=azimute,
            elevacao=elevacao,
            largura=largura,
            altura=altura,
            perfil_real=perfil_real,
            chao=chao,
            rotulos_maximos=rotulos,
            tamanho_dos_rotulos=tamanho,
        )
        if desenho.vazio:
            return None
        return aparar(cena_3d_png.png_da_cena(desenho, escala=2.0))
    except (ArithmeticError, ValueError, OSError):
        return None


def aparar(png: bytes, folga_px: int = 28) -> bytes:
    """Tira a margem vazia em volta do desenho: a figura ocupa a largura dela no memorial."""
    from io import BytesIO

    from PIL import Image, ImageChops

    from core import cena_3d_png

    with Image.open(BytesIO(png)) as im:
        imagem = im.convert("RGB")
    fundo = Image.new("RGB", imagem.size, cena_3d_png.FUNDO)
    caixa = ImageChops.difference(imagem, fundo).convert("L").point(lambda v: 255 if v > 12 else 0)
    limites_ = caixa.getbbox()
    if not limites_:
        return png
    x0, y0, x1, y1 = limites_
    recorte = imagem.crop(
        (
            max(0, x0 - folga_px),
            max(0, y0 - folga_px),
            min(imagem.width, x1 + folga_px),
            min(imagem.height, y1 + folga_px),
        )
    )
    saida = BytesIO()
    recorte.save(saida, format="PNG", optimize=True)
    return saida.getvalue()


def _altura_para(
    largura_m: float, altura_m: float, *, minimo: float = 460, maximo: float = 1250
) -> float:
    """A altura do desenho (px) que deixa a figura com a proporção da estrutura."""
    if largura_m <= 0:
        return maximo
    return max(minimo, min(maximo, (LARGURA_PX - 80) * altura_m / largura_m + 150))


ISO = c3.VISTAS[c3.VISTA_ISOMETRICA]


def modelo_3d(est: Estrutura) -> bytes | None:
    """O modelo em 3D com os perfis de verdade e os apoios."""
    cena = c3.Cena(
        barras=tuple(_barra_da_cena(b, cor=COR_DO_MODELO, perfil_real=True) for b in est.barras),
        apoios=_apoios(est),
        eixo_vertical_do_modelo="Z",
    )
    return _png(cena, azimute=ISO[0], elevacao=ISO[1], altura=_altura_iso(est))


def _altura_iso(est: Estrutura) -> float:
    (x0, x1), (y0, y1), (z0, z1) = limites(est)
    return _altura_para(max(x1 - x0, y1 - y0) * 1.3, z1 - z0, maximo=1150)


def secoes(est: Estrutura) -> bytes | None:
    """As barras coloridas pela seção, com a legenda dos perfis."""
    cena = c3.Cena(
        barras=tuple(
            _barra_da_cena(b, cor=est.cores.get(b.secao, COR_DO_MODELO), perfil_real=False)
            for b in est.barras
        ),
        apoios=_apoios(est),
        legenda=tuple((est.cores[s], s) for s in est.secoes),
        eixo_vertical_do_modelo="Z",
    )
    return _png(cena, azimute=ISO[0], elevacao=ISO[1], altura=_altura_iso(est), perfil_real=False)


def elevacao(est: Estrutura, eixo: int, valor: float) -> bytes | None:
    """A fila (eixo 1, plano Y = valor) ou o eixo (eixo 0, plano X = valor) com o número de cada
    barra, as cores das seções e os apoios do plano."""
    barras = barras_no_plano(est, eixo, valor)
    if not barras:
        return None
    apoios = tuple(
        c3.ApoioCena(
            p,
            {"engastado": c3.APOIO_ENGASTE, "rotulado": c3.APOIO_ARTICULADO}.get(
                v, c3.APOIO_DESCONHECIDO
            ),
        )
        for _, p, v in est.apoios
        if abs(p[eixo] - valor) <= TOLERANCIA_M
    )
    cena = c3.Cena(
        barras=tuple(
            _barra_da_cena(
                b, cor=est.cores.get(b.secao, COR_DO_MODELO), perfil_real=False, rotulo=b.numero
            )
            for b in barras
        ),
        apoios=apoios,
        eixo_vertical_do_modelo="Z",
    )
    horizontal = 0 if eixo == 1 else 1
    largura_m = max(p[horizontal] for b in barras for p in (b.inicio, b.fim)) - min(
        p[horizontal] for b in barras for p in (b.inicio, b.fim)
    )
    altura_m = max(p[2] for b in barras for p in (b.inicio, b.fim)) - min(
        p[2] for b in barras for p in (b.inicio, b.fim)
    )
    vista = c3.VISTAS[c3.VISTA_FRONTAL if eixo == 1 else c3.VISTA_LATERAL]
    return _png(
        cena,
        azimute=vista[0],
        elevacao=vista[1],
        largura=560.0,
        altura=max(560.0, min(1300.0, 480.0 * altura_m / max(largura_m, 0.5) + 160)),
        perfil_real=False,
        chao=False,
        rotulos=500,
        tamanho=17.0,
    )


def planta(est: Estrutura, cota: float) -> bytes | None:
    """A planta do nível com o número de cada barra."""
    barras = barras_no_plano(est, 2, cota)
    if not barras:
        return None
    cena = c3.Cena(
        barras=tuple(
            _barra_da_cena(
                b, cor=est.cores.get(b.secao, COR_DO_MODELO), perfil_real=False, rotulo=b.numero
            )
            for b in barras
        ),
        eixo_vertical_do_modelo="Z",
    )
    xs = [p[0] for b in barras for p in (b.inicio, b.fim)]
    ys = [p[1] for b in barras for p in (b.inicio, b.fim)]
    vista = c3.VISTAS[c3.VISTA_SUPERIOR]
    return _png(
        cena,
        azimute=vista[0],
        elevacao=vista[1],
        largura=780.0,
        altura=_altura_para((max(xs) - min(xs)) * 1.4, max(ys) - min(ys), minimo=420, maximo=900),
        perfil_real=False,
        chao=False,
        rotulos=500,
        tamanho=17.0,
    )


def grupo(est: Estrutura, numeros: Sequence[str]) -> bytes | None:
    """As barras do grupo destacadas e numeradas sobre o modelo apagado."""
    escolhidas = {str(x) for x in numeros}
    if not escolhidas:
        return None
    cena = c3.Cena(
        barras=tuple(
            _barra_da_cena(
                b,
                cor="#1f4fd1" if b.numero in escolhidas else COR_APAGADA,
                perfil_real=False,
                rotulo=b.numero if b.numero in escolhidas else "",
                destaque=b.numero in escolhidas,
            )
            for b in est.barras
        ),
        apoios=_apoios(est),
        eixo_vertical_do_modelo="Z",
    )
    return _png(
        cena,
        azimute=ISO[0],
        elevacao=ISO[1],
        altura=_altura_iso(est),
        perfil_real=False,
        rotulos=500,
    )


def _rotulo_da_carga(vetor: Sequence[float]) -> str:
    maior = max(range(3), key=lambda i: abs(vetor[i]))
    return f"p{'XYZ'[maior]}={n(vetor[maior])}"


def cargas_do_caso(
    est: Estrutura,
    cargas: Sequence[tuple[str, Sequence[float]]],
    *,
    vento: str = "",
    rotulos: int = 16,
    pontuais: Sequence[tuple[str, Sequence[float]]] = (),
) -> bytes | None:
    """O caso com o pente de setas em cada barra carregada e o valor (kN/m, eixos globais).

    ``vento`` ("X+", "Y−"…) acrescenta a seta larga com a direção do vento ao lado do modelo;
    ``pontuais`` (barra, kN) são forças concentradas, desenhadas no meio da barra."""
    carregadas = [(b, v) for b, v in cargas if math.hypot(*v) > 1e-6]
    concentradas = [(b, v) for b, v in pontuais if math.hypot(*v) > 1e-6]
    if not carregadas and not concentradas:
        return None
    por_numero = {b.numero: b for b in est.barras}
    # Os maiores valores ganham rótulo; os outros ficam só com as setas.
    com_rotulo = {
        b for b, v in sorted(carregadas, key=lambda bv: -max(abs(x) for x in bv[1]))[:rotulos]
    }
    distribuidas = []
    for numero, vetor in carregadas:
        b = por_numero.get(numero)
        if b is None:
            continue
        distribuidas.append(
            c3.CargaDistribuidaCena(
                b.inicio,
                b.fim,
                tuple(float(x) for x in vetor),  # type: ignore[arg-type]
                _rotulo_da_carga(vetor) if numero in com_rotulo else "",
                COR_DA_CARGA,
            )
        )
    setas: tuple[c3.SetaCena, ...] = tuple(
        c3.SetaCena(
            tuple((por_numero[b].inicio[k] + por_numero[b].fim[k]) / 2 for k in range(3)),  # type: ignore[arg-type]
            tuple(float(x) for x in v),  # type: ignore[arg-type]
            f"{n(math.hypot(*v))} kN",
            COR_DA_CARGA,
        )
        for b, v in concentradas
        if b in por_numero
    )
    if vento:
        (x0, x1), (y0, y1), (z0, z1) = limites(est)
        eixo = 0 if vento[0] == "X" else 1
        sinal = -1.0 if vento.endswith(("-", "−")) else 1.0
        meio = ((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) * 0.55)
        folga = 0.25 * max(x1 - x0, y1 - y0, 1.0)
        ponto = list(meio)
        ponto[eixo] = (x0 if sinal > 0 else x1) - sinal * folga
        direcao = [0.0, 0.0, 0.0]
        direcao[eixo] = sinal
        setas += (
            c3.SetaCena(
                tuple(ponto),  # type: ignore[arg-type]
                tuple(direcao),  # type: ignore[arg-type]
                f"Vento {vento}",
                "#1f4fd1",
                larga=True,
                comprimento_relativo=0.18,
            ),
        )
    cena = c3.Cena(
        barras=tuple(_barra_da_cena(b, cor="#2e6b3f", perfil_real=False) for b in est.barras),
        distribuidas=tuple(distribuidas),
        setas=setas,
        apoios=_apoios(est),
        eixo_vertical_do_modelo="Z",
    )
    return _png(
        cena,
        azimute=ISO[0],
        elevacao=ISO[1],
        altura=_altura_iso(est),
        perfil_real=False,
    )


# ---------------------------------------------------------------------------------------------
# Resultados do modelo: aproveitamento, esforços da barra, deformada e bases
# ---------------------------------------------------------------------------------------------
def aproveitamento_3d(est: Estrutura, aproveitamento: Mapping[str, float]) -> bytes | None:
    """Cada barra colorida pelo aproveitamento (escala de 0 ao maior, no mínimo 100 %); as que
    passam de 100 % levam o número."""
    if not aproveitamento:
        return None
    maior = max(max(aproveitamento.values()), 1.0)
    barras = []
    for b in est.barras:
        valor = aproveitamento.get(b.numero)
        if valor is None:
            barras.append(_barra_da_cena(b, cor=COR_APAGADA, perfil_real=False))
            continue
        cor = c3.cor_da_escala(min(max(valor / maior, 0.0), 1.0))
        rotulo = f"{b.numero}: {round(100 * valor)} %" if valor > 1.0 else ""
        barras.append(_barra_da_cena(b, cor=cor, perfil_real=False, rotulo=rotulo))
    cena = c3.Cena(
        barras=tuple(barras),
        apoios=_apoios(est),
        escala=c3.EscalaDeCor(0.0, 100 * maior, "%", "Aproveitamento"),
        eixo_vertical_do_modelo="Z",
    )
    return _png(
        cena,
        azimute=ISO[0],
        elevacao=ISO[1],
        altura=_altura_iso(est),
        perfil_real=False,
        rotulos=40,
    )


def deformada(
    est: Estrutura,
    deslocamentos_mm: Mapping[str, Sequence[float]],
    nos: Mapping[str, Sequence[float]],
    *,
    rotulo: str = "",
) -> bytes | None:
    """A estrutura sem deformar (clara) e a deformada exagerada (azul); o fator de exagero deixa o
    maior deslocamento com 8 % da maior dimensão da estrutura."""
    if not deslocamentos_mm:
        return None
    (x0, x1), (y0, y1), (z0, z1) = limites(est)
    tamanho = max(x1 - x0, y1 - y0, z1 - z0, 0.5)
    maior = max((math.hypot(*u[:3]) for u in deslocamentos_mm.values()), default=0.0)
    if maior <= 0:
        return None
    fator = 0.08 * tamanho / (maior / 1000)
    ponto_do_no: dict[str, c3.Ponto] = {
        str(k): (float(p[0]), float(p[1]), float(p[2])) for k, p in nos.items()
    }

    def movido(no: str) -> c3.Ponto | None:
        p = ponto_do_no.get(no)
        if p is None:
            return None
        u = deslocamentos_mm.get(no, (0.0, 0.0, 0.0))
        return (p[0] + fator * u[0] / 1000, p[1] + fator * u[1] / 1000, p[2] + fator * u[2] / 1000)

    no_mais_deslocado = max(deslocamentos_mm, key=lambda k: math.hypot(*deslocamentos_mm[k][:3]))
    barras = [_barra_da_cena(b, cor="#c3cad3", perfil_real=False) for b in est.barras]
    for b in est.barras:
        extremos = _nos_da_barra(b, ponto_do_no)
        if extremos is None:
            continue
        a, c = (movido(n) for n in extremos)
        if a is None or c is None:
            continue
        barras.append(c3.BarraCena(f"{b.numero}'", a, c, None, None, "#1f4fd1"))
    textos: tuple[c3.TextoCena, ...] = ()
    ponto = movido(no_mais_deslocado)
    if ponto is not None:
        u = deslocamentos_mm[no_mais_deslocado]
        textos = (
            c3.TextoCena(
                ponto,
                f"Nó {no_mais_deslocado}: δ = {n(math.hypot(u[0], u[1]), 1)} mm (horizontal)",
                "#1f4fd1",
            ),
        )
    cena = c3.Cena(
        barras=tuple(barras),
        apoios=_apoios(est),
        textos=textos,
        legenda=(("#c3cad3", "sem deformar"), ("#1f4fd1", f"deformada × {n(fator, 0)}")),
        eixo_vertical_do_modelo="Z",
        subtitulo=rotulo,
    )
    return _png(cena, azimute=ISO[0], elevacao=ISO[1], altura=_altura_iso(est), perfil_real=False)


def _nos_da_barra(b: Barra, ponto_do_no: Mapping[str, c3.Ponto]) -> tuple[str, str] | None:
    """Os nós das pontas da barra pelas coordenadas (a Estrutura guarda só os pontos)."""
    achados = []
    for ponta in (b.inicio, b.fim):
        no = next(
            (k for k, p in ponto_do_no.items() if math.dist(p, ponta) <= TOLERANCIA_M / 4), None
        )
        if no is None:
            return None
        achados.append(no)
    return achados[0], achados[1]


def planta_das_bases(
    est: Estrutura, textos_dos_pes: Mapping[str, str], pontos_dos_pes: Mapping[str, c3.Ponto]
) -> bytes | None:
    """A planta das bases: os pilares em projeção, cada pé com o apoio e o texto dele (número e
    maiores ações), como o plano de bases de um memorial."""
    if not pontos_dos_pes:
        return None
    (_, _), (_, _), (z0, _) = limites(est)
    no_chao = [
        b
        for b in est.barras
        if abs(b.inicio[2] - z0) <= TOLERANCIA_M and abs(b.fim[2] - z0) <= TOLERANCIA_M
    ]
    barras = [
        _barra_da_cena(b, cor=est.cores.get(b.secao, COR_DO_MODELO), perfil_real=False)
        for b in no_chao
    ]
    # Sem vigas no nível das bases, o contorno entre os pés (tracejado claro) dá a planta.
    pes = list(pontos_dos_pes.items())
    if not barras and len(pes) >= 2:
        centro = (
            sum(p[0] for _, p in pes) / len(pes),
            sum(p[1] for _, p in pes) / len(pes),
        )
        pes.sort(key=lambda kv: math.atan2(kv[1][1] - centro[1], kv[1][0] - centro[0]))
        for (na, a), (_, c) in zip(pes, pes[1:] + pes[:1], strict=True):
            if math.dist(a, c) > 1e-6:
                barras.append(c3.BarraCena(f"contorno {na}", a, c, None, None, "#c3cad3"))
    tipos = {"engastado": c3.APOIO_ENGASTE, "rotulado": c3.APOIO_ARTICULADO}
    vinculos = {no: v for no, _, v in est.apoios}
    apoios = tuple(
        c3.ApoioCena(p, tipos.get(vinculos.get(no.removeprefix("Nó "), ""), c3.APOIO_DESCONHECIDO))
        for no, p in pontos_dos_pes.items()
    )
    # O texto um pouco acima do pé (na planta), para não ficar por baixo do desenho da base.
    xs_ = [p[0] for p in pontos_dos_pes.values()]
    ys_ = [p[1] for p in pontos_dos_pes.values()]
    folga = 0.07 * max(max(xs_) - min(xs_), max(ys_) - min(ys_), 1.0)
    textos = tuple(
        c3.TextoCena(
            (pontos_dos_pes[pe][0], pontos_dos_pes[pe][1] + folga, pontos_dos_pes[pe][2]), texto
        )
        for pe, texto in textos_dos_pes.items()
        if pe in pontos_dos_pes
    )
    cena = c3.Cena(barras=tuple(barras), apoios=apoios, textos=textos, eixo_vertical_do_modelo="Z")
    vista = c3.VISTAS[c3.VISTA_SUPERIOR]
    xs = [p[0] for p in pontos_dos_pes.values()]
    ys = [p[1] for p in pontos_dos_pes.values()]
    return _png(
        cena,
        azimute=vista[0],
        elevacao=vista[1],
        largura=640.0,
        altura=max(
            380.0, min(700.0, 560.0 * (max(ys) - min(ys) + 0.4) / (max(xs) - min(xs) + 0.4))
        ),
        perfil_real=False,
        chao=False,
        tamanho=15.0,
    )


EIXOS_DO_ROBOT = "eixos locais do Robot, 1 = eixo forte, 2 = eixo fraco"


def diagramas_da_barra(
    b: Barra,
    pontos: Sequence[Any],
    combinacao: str,
    *,
    eixos: str = EIXOS_DO_ROBOT,
    pontas: tuple[str, str] = ("nó inicial", "nó final"),
) -> Any | None:
    """N, V₁, V₂, M₁ e M₂ ao longo da barra na combinação que governa, como no Ftool: a barra em
    cada faixa, o diagrama preenchido (positivo para cima) e os valores nas pontas e no extremo.
    O ``elemento`` de cada ponto é a posição x/L (0 a 1), como nos pontos de divisão do Robot.
    Devolve um ``ImagemDiagrama`` ou ``None``."""
    from io import BytesIO

    from PIL import Image, ImageDraw

    from core.beam_charts import ImagemDiagrama, _fonte

    lidos = []
    for p in pontos:
        try:
            lidos.append((float(str(p.elemento).replace(",", ".")) * b.comprimento, p))
        except ValueError:
            continue
    if len(lidos) < 2:
        return None
    lidos.sort(key=lambda par: par[0])
    faixas = (
        ("N", "n", "kN", (37, 99, 235)),
        ("V₁", "v1", "kN", (15, 118, 110)),
        ("V₂", "v2", "kN", (124, 58, 237)),
        ("M₁", "m1", "kN·m", (220, 38, 38)),
        ("M₂", "m2", "kN·m", (234, 88, 12)),
    )
    k = 2  # densidade
    largura, altura_faixa, topo = 900 * k, 118 * k, 52 * k
    imagem = Image.new("RGB", (largura, topo + altura_faixa * len(faixas) + 30 * k), "#ffffff")
    dr = ImageDraw.Draw(imagem, "RGBA")
    fonte, pequena = _fonte(13 * k), _fonte(11 * k)
    x0, x1 = 120 * k, largura - 90 * k

    def x_de(x: float) -> float:
        return x0 + (x1 - x0) * x / max(b.comprimento, 1e-9)

    def texto_do_valor(v: float) -> str:
        return f"{v:.2f}".replace(".", ",").replace("-0,00", "0,00")

    for i, (nome, campo, unidade, cor) in enumerate(faixas):
        valores = [float(getattr(p, campo)) for _, p in lidos]
        meio = topo + altura_faixa * i + altura_faixa / 2
        maior = max((abs(v) for v in valores), default=0.0)
        escala = (altura_faixa * 0.30) / maior if maior > 1e-9 else 0.0
        poligono = [(x_de(0.0), meio)]
        poligono += [(x_de(x), meio - v * escala) for (x, _), v in zip(lidos, valores, strict=True)]
        poligono.append((x_de(b.comprimento), meio))
        if maior > 1e-9:
            dr.polygon(poligono, fill=(*cor, 70), outline=(*cor, 255))
            for (x, _), v in zip(lidos, valores, strict=True):  # as hachuras do Ftool
                dr.line([(x_de(x), meio), (x_de(x), meio - v * escala)], fill=(*cor, 150), width=k)
        dr.line([(x0, meio), (x1, meio)], fill="#1f2328", width=3 * k)
        dr.text((16 * k, meio), f"{nome} ({unidade})", fill="#1f2328", font=fonte, anchor="lm")
        marcados = {0, len(valores) - 1}
        if maior > 1e-9:
            marcados.add(max(range(len(valores)), key=lambda j: abs(valores[j])))
        for j in sorted(marcados):
            x, v = lidos[j][0], valores[j]
            y = meio - v * escala + (-10 * k if v >= 0 else 10 * k)
            ancora = "lm" if j == 0 else "rm" if j == len(valores) - 1 else "mm"
            dx = 6 * k if j == 0 else -6 * k if j == len(valores) - 1 else 0
            caixa = dr.textbbox((x_de(x) + dx, y), texto_do_valor(v), font=pequena, anchor=ancora)
            dr.rectangle([caixa[0] - 2 * k, caixa[1] - k, caixa[2] + 2 * k, caixa[3] + k],
                         fill=(255, 255, 255, 220))  # fmt: skip
            dr.text((x_de(x) + dx, y), texto_do_valor(v), fill=(*cor, 255), font=pequena,
                    anchor=ancora)  # fmt: skip
    dr.text((16 * k, 16 * k), f"Barra {b.numero} ({b.secao}) — {combinacao}", fill="#1f2328",
            font=_fonte(15 * k))  # fmt: skip
    base = topo + altura_faixa * len(faixas) + 8 * k
    dr.text((x0, base), f"x = 0 ({pontas[0]})", fill="#6b7280", font=pequena, anchor="lt")
    dr.text((x1, base), f"x = {n(b.comprimento)} m ({pontas[1]})", fill="#6b7280", font=pequena,
            anchor="rt")  # fmt: skip
    saida = BytesIO()
    imagem.save(saida, format="PNG", optimize=True)
    tipo = (b.tipo or "barra").lower()
    return ImagemDiagrama(
        f"Esforços na barra {b.numero}",
        f"Barra {b.numero} ({b.secao}, {tipo}): N, V e M ao longo da barra na combinação que "
        f"governa ({combinacao}); {eixos}.",
        saida.getvalue(),
        imagem.width,
        imagem.height,
    )
