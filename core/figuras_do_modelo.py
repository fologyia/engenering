"""Figuras do modelo estrutural para o memorial, como as de um memorial feito à mão sobre o Robot.

* o modelo em 3D com os perfis de verdade e os apoios;
* as barras coloridas pela seção, com a legenda dos perfis;
* as elevações de cada fila (plano XZ) e de cada eixo (plano YZ) e as plantas de cada nível, com o
  número de cada barra;
* as cargas de cada caso (o pente de setas nas barras, com o valor), inclusive o vento que o Robot
  simula nos eixos locais de cada barra, levado aos eixos globais (:mod:`core.robot_cargas`);
* as barras de um grupo (pilares, vigas, contraventamentos) destacadas e numeradas.

Tudo sai em PNG pelo núcleo da cena 3D (:mod:`core.cena_3d`, :mod:`core.cena_3d_png`). Os dados vêm
do modelo do Robot gravado no projeto (nós, barras, seções, cargas). Uma figura que não dá para
desenhar devolve ``None``: o memorial segue sem ela.

Sem Streamlit.
"""

from __future__ import annotations

import math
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
    secao: str  # o nome no Robot
    perfil: str  # o nome no catálogo do programa ("" quando não reconhecido)
    material: str
    tipo: str = ""  # Pilar, Viga, Contraventamento…
    gama: float | None = None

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
    barras.sort(key=_ordem_da_barra)
    secoes = list(dict.fromkeys(b.secao for b in barras))
    cores = {s: CORES_DAS_SECOES[i % len(CORES_DAS_SECOES)] for i, s in enumerate(secoes)}
    return Estrutura(tuple(barras), tuple(apoios), str(modelo.get("nome") or ""), cores)  # type: ignore[arg-type]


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
        None,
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
        legenda=tuple((est.cores[s], s) for s in dict.fromkeys(b.secao for b in barras)),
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
        legenda=tuple((est.cores[s], s) for s in dict.fromkeys(b.secao for b in barras)),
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
) -> bytes | None:
    """O caso com o pente de setas em cada barra carregada e o valor (kN/m, eixos globais).

    ``vento`` ("X+", "Y−"…) acrescenta a seta larga com a direção do vento ao lado do modelo."""
    carregadas = [(b, v) for b, v in cargas if math.hypot(*v) > 1e-6]
    if not carregadas:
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
    setas: tuple[c3.SetaCena, ...] = ()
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
        setas = (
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
