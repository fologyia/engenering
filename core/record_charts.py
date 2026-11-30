"""Gráficos dos registros técnicos, redesenhados na emissão do memorial.

O registro guarda só as entradas e os resultados numéricos; o gráfico é
reconstruído a partir deles na hora de emitir, como já acontece com os
diagramas de viga em :mod:`core.report_plugins`. Isso mantém o banco
enxuto e garante que a figura nunca contradiz a tabela ao lado — as duas
saem dos mesmos números.

Tudo é desenhado com Pillow, sem depender de navegador ou de conversores
externos, para que o memorial saia igual no Windows do usuário e no CI.
"""

from __future__ import annotations

import io
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from itertools import pairwise
from typing import Any

from PIL import Image, ImageDraw

from core.beam_charts import ImagemDiagrama, _fonte

COR_EIXO = "#475569"
COR_GRADE = "#e2e8f0"
COR_TEXTO = "#1e293b"
COR_PRINCIPAL = "#2563eb"
COR_SECUNDARIA = "#0f766e"
COR_DESTAQUE = "#dc2626"
COR_APOIO = "#7c3aed"
COR_NEUTRA = "#64748b"
COR_TORQUE_SEGURA = "#ea580c"
_FUNDO = "#ffffff"
_ESCALA = 2


@dataclass(frozen=True, slots=True)
class Curva:
    """Polilinha no plano do gráfico."""

    pontos: Sequence[tuple[float, float]]
    cor: str = COR_PRINCIPAL
    espessura: int = 2
    tracejada: bool = False
    rotulo: str = ""


@dataclass(frozen=True, slots=True)
class Marcador:
    """Ponto de interesse com etiqueta."""

    x: float
    y: float
    rotulo: str
    cor: str = COR_DESTAQUE
    deslocamento: tuple[int, int] = (8, -14)


@dataclass(frozen=True, slots=True)
class GraficoXY:
    titulo: str
    eixo_x: str
    eixo_y: str
    curvas: Sequence[Curva] = ()
    marcadores: Sequence[Marcador] = ()
    escalas_iguais: bool = False
    dominio_x: tuple[float, float] | None = None
    dominio_y: tuple[float, float] | None = None
    notas: Sequence[str] = field(default_factory=tuple)


def _passo(intervalo: float, alvo: int = 6) -> float:
    if intervalo <= 0 or not math.isfinite(intervalo):
        return 1.0
    bruto = intervalo / alvo
    expoente = math.floor(math.log10(bruto))
    base = bruto / 10**expoente
    for candidato in (1.0, 2.0, 2.5, 5.0, 10.0):
        if base <= candidato:
            return candidato * 10**expoente
    return 10.0 * 10**expoente


def _formatar(valor: float, passo: float) -> str:
    if passo >= 1:
        return f"{valor:.0f}"
    casas = min(4, max(1, -math.floor(math.log10(passo))))
    return f"{valor:.{casas}f}"


def _dominio(valores: Sequence[float], forcado: tuple[float, float] | None) -> tuple[float, float]:
    if forcado is not None:
        return forcado
    finitos = [valor for valor in valores if math.isfinite(valor)]
    if not finitos:
        return (0.0, 1.0)
    minimo, maximo = min(finitos), max(finitos)
    if maximo - minimo < 1e-9:
        folga = max(abs(maximo) * 0.1, 1.0)
        return (minimo - folga, maximo + folga)
    folga = (maximo - minimo) * 0.08
    return (minimo - folga, maximo + folga)


def renderizar_xy(
    grafico: GraficoXY,
    *,
    largura_px: int = 900,
    altura_px: int = 520,
    legenda: str = "",
) -> ImagemDiagrama:
    """Desenha um gráfico cartesiano simples e devolve o PNG."""
    escala = _ESCALA
    largura, altura = largura_px * escala, altura_px * escala
    imagem = Image.new("RGB", (largura, altura), _FUNDO)
    desenho = ImageDraw.Draw(imagem)
    fonte_titulo = _fonte(15 * escala)
    fonte_eixo = _fonte(11 * escala)
    fonte_rotulo = _fonte(11 * escala)

    margem_esq, margem_dir = 84 * escala, 22 * escala
    margem_topo = 36 * escala
    margem_base = (44 + 14 * len(grafico.notas)) * escala
    area_largura = largura - margem_esq - margem_dir
    area_altura = altura - margem_topo - margem_base

    xs = [p[0] for curva in grafico.curvas for p in curva.pontos] + [
        m.x for m in grafico.marcadores
    ]
    ys = [p[1] for curva in grafico.curvas for p in curva.pontos] + [
        m.y for m in grafico.marcadores
    ]
    x0, x1 = _dominio(xs, grafico.dominio_x)
    y0, y1 = _dominio(ys, grafico.dominio_y)
    if grafico.escalas_iguais:
        # Um círculo só parece círculo se 1 MPa mede o mesmo nos dois eixos.
        escala_x = area_largura / (x1 - x0)
        escala_y = area_altura / (y1 - y0)
        comum = min(escala_x, escala_y)
        centro_x, centro_y = (x0 + x1) / 2, (y0 + y1) / 2
        meia_x, meia_y = area_largura / comum / 2, area_altura / comum / 2
        x0, x1 = centro_x - meia_x, centro_x + meia_x
        y0, y1 = centro_y - meia_y, centro_y + meia_y

    def px(x: float) -> float:
        return margem_esq + (x - x0) / (x1 - x0) * area_largura

    def py(y: float) -> float:
        return margem_topo + (y1 - y) / (y1 - y0) * area_altura

    # Grade e eixos
    passo_x, passo_y = _passo(x1 - x0), _passo(y1 - y0)
    tick = math.ceil(x0 / passo_x) * passo_x
    while tick <= x1 + 1e-9:
        desenho.line(
            [(px(tick), margem_topo), (px(tick), margem_topo + area_altura)],
            fill=COR_GRADE,
            width=escala,
        )
        texto = _formatar(tick, passo_x)
        desenho.text(
            (
                px(tick) - desenho.textlength(texto, font=fonte_eixo) / 2,
                margem_topo + area_altura + 6 * escala,
            ),
            texto,
            fill=COR_TEXTO,
            font=fonte_eixo,
        )
        tick += passo_x
    tick = math.ceil(y0 / passo_y) * passo_y
    while tick <= y1 + 1e-9:
        desenho.line(
            [(margem_esq, py(tick)), (margem_esq + area_largura, py(tick))],
            fill=COR_GRADE,
            width=escala,
        )
        texto = _formatar(tick, passo_y)
        desenho.text(
            (
                margem_esq - desenho.textlength(texto, font=fonte_eixo) - 8 * escala,
                py(tick) - 7 * escala,
            ),
            texto,
            fill=COR_TEXTO,
            font=fonte_eixo,
        )
        tick += passo_y
    if x0 < 0 < x1:
        desenho.line(
            [(px(0), margem_topo), (px(0), margem_topo + area_altura)], fill=COR_EIXO, width=escala
        )
    if y0 < 0 < y1:
        desenho.line(
            [(margem_esq, py(0)), (margem_esq + area_largura, py(0))], fill=COR_EIXO, width=escala
        )
    desenho.rectangle(
        [margem_esq, margem_topo, margem_esq + area_largura, margem_topo + area_altura],
        outline=COR_EIXO,
        width=escala,
    )

    # Curvas
    for curva in grafico.curvas:
        pontos = [(px(x), py(y)) for x, y in curva.pontos if math.isfinite(x) and math.isfinite(y)]
        if len(pontos) < 2:
            continue
        if curva.tracejada:
            for inicio, fim in pairwise(pontos):
                comprimento = math.hypot(fim[0] - inicio[0], fim[1] - inicio[1])
                segmentos = max(1, int(comprimento / (8 * escala)))
                for indice in range(0, segmentos, 2):
                    t0, t1 = indice / segmentos, min(1.0, (indice + 1) / segmentos)
                    desenho.line(
                        [
                            (
                                inicio[0] + (fim[0] - inicio[0]) * t0,
                                inicio[1] + (fim[1] - inicio[1]) * t0,
                            ),
                            (
                                inicio[0] + (fim[0] - inicio[0]) * t1,
                                inicio[1] + (fim[1] - inicio[1]) * t1,
                            ),
                        ],
                        fill=curva.cor,
                        width=curva.espessura * escala,
                    )
        else:
            desenho.line(pontos, fill=curva.cor, width=curva.espessura * escala, joint="curve")

    # Marcadores
    raio = 4 * escala
    for marcador in grafico.marcadores:
        cx, cy = px(marcador.x), py(marcador.y)
        desenho.ellipse(
            [cx - raio, cy - raio, cx + raio, cy + raio],
            fill=marcador.cor,
            outline=_FUNDO,
            width=escala,
        )
        dx, dy = marcador.deslocamento
        desenho.text(
            (cx + dx * escala, cy + dy * escala),
            marcador.rotulo,
            fill=marcador.cor,
            font=fonte_rotulo,
        )

    # Legenda das curvas (canto superior direito da área)
    rotuladas = [curva for curva in grafico.curvas if curva.rotulo]
    if rotuladas:
        linha_y = margem_topo + 8 * escala
        for curva in rotuladas:
            texto = curva.rotulo
            largura_texto = desenho.textlength(texto, font=fonte_rotulo)
            x_texto = margem_esq + area_largura - largura_texto - 12 * escala
            desenho.line(
                [
                    (x_texto - 26 * escala, linha_y + 7 * escala),
                    (x_texto - 8 * escala, linha_y + 7 * escala),
                ],
                fill=curva.cor,
                width=curva.espessura * escala,
            )
            desenho.text((x_texto, linha_y), texto, fill=COR_TEXTO, font=fonte_rotulo)
            linha_y += 16 * escala

    # Títulos
    desenho.text((margem_esq, 10 * escala), grafico.titulo, fill=COR_TEXTO, font=fonte_titulo)
    desenho.text(
        (
            margem_esq + area_largura / 2 - desenho.textlength(grafico.eixo_x, font=fonte_eixo) / 2,
            margem_topo + area_altura + 22 * escala,
        ),
        grafico.eixo_x,
        fill=COR_TEXTO,
        font=fonte_eixo,
    )
    rotulo_y = Image.new(
        "RGBA",
        (int(desenho.textlength(grafico.eixo_y, font=fonte_eixo)) + 4, 16 * escala),
        (255, 255, 255, 0),
    )
    ImageDraw.Draw(rotulo_y).text((0, 0), grafico.eixo_y, fill=COR_TEXTO, font=fonte_eixo)
    rotulo_y = rotulo_y.rotate(90, expand=True)
    imagem.paste(
        rotulo_y, (6 * escala, int(margem_topo + area_altura / 2 - rotulo_y.height / 2)), rotulo_y
    )
    for indice, nota in enumerate(grafico.notas):
        desenho.text(
            (margem_esq, margem_topo + area_altura + (40 + 14 * indice) * escala),
            nota,
            fill=COR_NEUTRA,
            font=fonte_rotulo,
        )

    imagem = imagem.resize((largura_px, altura_px), Image.LANCZOS)
    buffer = io.BytesIO()
    imagem.save(buffer, format="PNG", optimize=True)
    return ImagemDiagrama(
        titulo=grafico.titulo,
        legenda=legenda or grafico.titulo,
        png=buffer.getvalue(),
        largura_px=largura_px,
        altura_px=altura_px,
    )


# ---------------------------------------------------------------------------
# Desenhistas por módulo
# ---------------------------------------------------------------------------


def _numero(valor: Any) -> float | None:
    try:
        numero = float(valor)
    except (TypeError, ValueError):
        return None
    return numero if math.isfinite(numero) else None


_NORMAS_COM_AREA_EFETIVA = ("NBR8800_2024", "AISC360_16_LRFD")

# Rótulo da norma gravada no registro de Flambagem de colunas (``entradas["norma"]``).
_ROTULOS_NORMA_FLAMBAGEM = {
    "NBR8800_2008": "NBR 8800:2008",
    "NBR8800_2024": "ABNT NBR 8800:2025",
    "AISC360_16_LRFD": "AISC 360-16",
}


def _circulo(centro: float, raio: float, *, passos: int = 181) -> list[tuple[float, float]]:
    return [
        (
            centro + raio * math.cos(2 * math.pi * indice / (passos - 1)),
            raio * math.sin(2 * math.pi * indice / (passos - 1)),
        )
        for indice in range(passos)
    ]


def imagens_mohr(
    entradas: Mapping[str, Any], resultados: Mapping[str, Any]
) -> list[ImagemDiagrama]:
    """Círculo de Mohr a partir do que o módulo registrou.

    Registros 2D trazem ``sigma_x/sigma_y/tau_xy`` e o estado transformado;
    registros 3D trazem ``sigma_1/2/3`` e ganham os três círculos.
    """
    s1, s2, s3 = (
        _numero(resultados.get(chave)) for chave in ("sigma_1_MPa", "sigma_2_MPa", "sigma_3_MPa")
    )
    if s3 is not None and s1 is not None and s2 is not None:
        maior, medio, menor = sorted((s1, s2, s3), reverse=True)
        curvas = [
            Curva(
                _circulo((maior + menor) / 2, (maior - menor) / 2),
                cor=COR_PRINCIPAL,
                rotulo="σ1–σ3",
            ),
            Curva(
                _circulo((maior + medio) / 2, (maior - medio) / 2),
                cor=COR_SECUNDARIA,
                rotulo="σ1–σ2",
            ),
            Curva(
                _circulo((medio + menor) / 2, (medio - menor) / 2), cor=COR_APOIO, rotulo="σ2–σ3"
            ),
        ]
        marcadores = [
            Marcador(maior, 0.0, f"σ1 = {maior:.1f}", deslocamento=(8, 6)),
            Marcador(medio, 0.0, f"σ2 = {medio:.1f}", deslocamento=(-28, -22)),
            Marcador(menor, 0.0, f"σ3 = {menor:.1f}", deslocamento=(-70, 6)),
            Marcador(
                (maior + menor) / 2,
                (maior - menor) / 2,
                f"τmáx = {(maior - menor) / 2:.1f}",
                cor=COR_DESTAQUE,
            ),
        ]
        plano = (
            _numero(resultados.get("sigma_normal_plano_MPa")),
            _numero(resultados.get("tau_resultante_plano_MPa")),
        )
        if plano[0] is not None and plano[1] is not None:
            marcadores.append(
                Marcador(plano[0], plano[1], "plano de interesse", cor=COR_TORQUE_SEGURA)
            )
        grafico = GraficoXY(
            titulo="Círculos de Mohr — estado tridimensional",
            eixo_x="Tensão normal σ (MPa)",
            eixo_y="Tensão de cisalhamento τ (MPa)",
            curvas=curvas,
            marcadores=marcadores,
            escalas_iguais=True,
            notas=[
                f"von Mises = {_numero(resultados.get('von_mises_MPa')) or 0:.1f} MPa; Tresca = {_numero(resultados.get('tresca_equivalente_MPa')) or 0:.1f} MPa."
            ],
        )
        return [
            renderizar_xy(grafico, legenda="Círculos de Mohr do tensor registrado (σ1 ≥ σ2 ≥ σ3).")
        ]

    sx, sy, txy = (
        _numero(entradas.get(chave)) for chave in ("sigma_x_MPa", "sigma_y_MPa", "tau_xy_MPa")
    )
    if sx is None or sy is None or txy is None:
        return []
    centro = (sx + sy) / 2
    raio = math.hypot((sx - sy) / 2, txy)
    curvas = [
        Curva(_circulo(centro, raio), cor=COR_PRINCIPAL),
        Curva([(sx, txy), (sy, -txy)], cor=COR_NEUTRA, espessura=1, rotulo="Estado original"),
    ]
    marcadores = [
        Marcador(sx, txy, f"x ({sx:.1f}, {txy:.1f})", cor=COR_NEUTRA),
        Marcador(sy, -txy, f"y ({sy:.1f}, {-txy:.1f})", cor=COR_NEUTRA),
        Marcador(centro + raio, 0.0, f"σ1 = {centro + raio:.1f}", deslocamento=(8, 6)),
        Marcador(centro - raio, 0.0, f"σ2 = {centro - raio:.1f}", deslocamento=(-64, 6)),
        Marcador(centro, raio, f"τmáx = {raio:.1f}", cor=COR_DESTAQUE),
    ]
    sxl, syl, txl = (
        _numero(resultados.get(chave))
        for chave in (
            "sigma_x_transformada_MPa",
            "sigma_y_transformada_MPa",
            "tau_transformada_MPa",
        )
    )
    if sxl is not None and syl is not None and txl is not None:
        curvas.append(
            Curva(
                [(sxl, txl), (syl, -txl)],
                cor=COR_SECUNDARIA,
                espessura=1,
                tracejada=True,
                rotulo=f"Transformado (θ = {_numero(entradas.get('theta_graus')) or 0:g}°)",
            )
        )
        marcadores.append(Marcador(sxl, txl, "x'", cor=COR_SECUNDARIA))
        marcadores.append(Marcador(syl, -txl, "y'", cor=COR_SECUNDARIA))
    grafico = GraficoXY(
        titulo="Círculo de Mohr — estado plano de tensões",
        eixo_x="Tensão normal σ (MPa)",
        eixo_y="Tensão de cisalhamento τ (MPa)",
        curvas=curvas,
        marcadores=marcadores,
        escalas_iguais=True,
        notas=[
            f"Centro = {centro:.1f} MPa; raio = {raio:.1f} MPa; von Mises = {_numero(resultados.get('von_mises_MPa')) or 0:.1f} MPa."
        ],
    )
    return [
        renderizar_xy(
            grafico,
            legenda="Círculo de Mohr do estado plano registrado, com o estado transformado no plano escolhido.",
        )
    ]


def imagens_flambagem(
    entradas: Mapping[str, Any], resultados: Mapping[str, Any]
) -> list[ImagemDiagrama]:
    """Curva de flambagem (χ·Q·f_y × minoração × KL/r) com a coluna registrada.

    A minoração é a do registro: ``fator_resistencia`` (1/γ_a1 nas normas brasileiras, φ = 0,90 no
    AISC) quando o registro a traz; registros anteriores só guardam ``gamma_a1``.
    """
    modulo_e = _numero(entradas.get("modulo_elasticidade_MPa"))
    escoamento = _numero(entradas.get("escoamento_MPa"))
    area = _numero(entradas.get("area_mm2"))
    esbeltez = _numero(resultados.get("esbeltez_governante"))
    chi = _numero(resultados.get("chi"))
    if not all(valor and valor > 0 for valor in (modulo_e, escoamento, area, esbeltez, chi)):
        return []
    assert modulo_e and escoamento and area and esbeltez and chi
    fator_q = _numero(resultados.get("fator_q")) or 1.0
    gamma_a1 = _numero(entradas.get("gamma_a1")) or 1.10
    minoracao = _numero(entradas.get("fator_resistencia")) or 1.0 / gamma_a1
    rotulo_norma = _ROTULOS_NORMA_FLAMBAGEM.get(str(entradas.get("norma")), "NBR 8800")
    rotulo_minoracao = "φ" if entradas.get("norma") == "AISC360_16_LRFD" else "1/γ_a1"

    from core.column_design import fator_chi

    # NBR 2008: λ_0 = √(Q·A·f_y/N_e). NBR 8800:2025 e AISC: λ_0 = √(A·f_y/N_e) e a redução vem da
    # área efetiva (A_ef/A = fator_q do registro).
    q_em_lambda = 1.0 if entradas.get("norma") in _NORMAS_COM_AREA_EFETIVA else fator_q

    def tensao_resistente(lam: float) -> float:
        # λ_0 da flambagem por flexão: (λ/π)·√(Q·f_y/E).
        lambda_0 = (lam / math.pi) * math.sqrt(q_em_lambda * escoamento / modulo_e)
        return fator_chi(lambda_0) * fator_q * escoamento * minoracao

    lambda_max = max(esbeltez * 1.25, 200.0 * 1.1)
    passos = 240
    curva_norma = [
        (lam, tensao_resistente(lam))
        for lam in (lambda_max * i / passos for i in range(1, passos + 1))
    ]
    curva_norma.insert(0, (0.0, fator_q * escoamento * minoracao))
    euler = [
        (lam, min(math.pi**2 * modulo_e / lam**2, escoamento * 1.3))
        for lam in (lambda_max * i / passos for i in range(1, passos + 1))
    ]
    lambda_1_5 = 1.5 * math.pi * math.sqrt(modulo_e / (q_em_lambda * escoamento))

    resistencia = _numero(resultados.get("resistencia_kN"))
    forca = _numero(entradas.get("forca_solicitante_kN"))
    sigma_rd = (resistencia * 1_000.0 / area) if resistencia else tensao_resistente(esbeltez)
    sigma_sd = (forca * 1_000.0 / area) if forca else None

    curvas = [
        Curva(
            euler, cor=COR_NEUTRA, espessura=1, tracejada=True, rotulo="Euler N_e/A (referência)"
        ),
        Curva(
            curva_norma,
            cor=COR_PRINCIPAL,
            rotulo=f"{rotulo_norma}: χ·Q·f_y·{rotulo_minoracao}",
        ),
        Curva(
            [(0.0, escoamento), (lambda_max, escoamento)],
            cor=COR_NEUTRA,
            espessura=1,
            tracejada=True,
            rotulo=f"f_y = {escoamento:.0f} MPa",
        ),
        Curva(
            [(200.0, 0.0), (200.0, escoamento * 1.05)],
            cor=COR_DESTAQUE,
            espessura=1,
            tracejada=True,
            rotulo="KL/r = 200 (Anglo 8.3)",
        ),
    ]
    marcadores = [
        Marcador(
            lambda_1_5,
            tensao_resistente(lambda_1_5),
            "λ₀ = 1,5",
            cor=COR_SECUNDARIA,
            deslocamento=(6, -10),
        ),
        Marcador(
            esbeltez,
            sigma_rd,
            f"N_c,Rd/A = {sigma_rd:.1f} MPa (λ = {esbeltez:.1f}, χ = {chi:.3f})",
            cor=COR_DESTAQUE,
        ),
    ]
    if sigma_sd is not None:
        curvas.append(
            Curva(
                [(0.0, sigma_sd), (lambda_max, sigma_sd)],
                cor=COR_TORQUE_SEGURA,
                espessura=1,
                rotulo=f"N_Sd/A = {sigma_sd:.1f} MPa",
            )
        )
        marcadores.append(
            Marcador(esbeltez, sigma_sd, "coluna", cor=COR_TORQUE_SEGURA, deslocamento=(8, 4))
        )
    if entradas.get("norma") == "AISC360_16_LRFD":
        notas = [f"Q = {fator_q:.3f}; χ = {chi:.3f}; φ = {minoracao:.2f}."]
    else:
        notas = [f"Q = {fator_q:.3f}; χ = {chi:.3f}; γ_a1 = {1.0 / minoracao:.2f}."]
    modo = str(resultados.get("modo_flambagem") or "")
    if modo and not modo.startswith("flexão"):
        notas.append(
            f"Governa o modo «{modo}»: o ponto da coluna cai abaixo da curva de flexão traçada."
        )
    utilizacao = _numero(resultados.get("utilizacao"))
    if utilizacao is not None:
        notas.append(
            f"Utilização = {utilizacao * 100:.0f}% ({resultados.get('modo_governante', '-')})."
        )
    indice = _numero(resultados.get("indice_interacao"))
    if indice is not None:
        notas.append(f"Interação N + M_x + M_y = {indice:.3f}.")
    grafico = GraficoXY(
        titulo=f"Curva de flambagem {rotulo_norma} × índice de esbeltez",
        eixo_x="Índice de esbeltez λ = KL/r",
        eixo_y="Tensão resistente N_c,Rd/A (MPa)",
        curvas=curvas,
        marcadores=marcadores,
        dominio_x=(0.0, lambda_max),
        dominio_y=(0.0, escoamento * 1.15),
        notas=notas,
    )
    return [
        renderizar_xy(
            grafico,
            legenda=f"Curva única de flambagem ({rotulo_norma}: χ·Q·f_y·{rotulo_minoracao}) do material registrado, com a esbeltez governante da coluna, a tensão resistente e a solicitante de cálculo.",
        )
    ]


#: Largura das figuras gravadas no memorial: os diagramas cabem dois por página.
LARGURA_DIAGRAMA_MM = 130.0
LARGURA_DESENHO_MM = 150.0


def imagem_da_cena(cena: Any, vista: Mapping[str, Any], legenda: str) -> ImagemDiagrama:
    from core import cena_3d as c3
    from core import cena_3d_png

    def numero(chave: str, padrao: float) -> float:
        try:
            valor = float(vista.get(chave, padrao))
        except (TypeError, ValueError):
            return padrao
        return valor if math.isfinite(valor) else padrao

    desenho = c3.projetar(
        cena,
        azimute=numero("azimute", c3.VISTAS[c3.VISTA_ISOMETRICA][0]),
        elevacao=numero("elevacao", c3.VISTAS[c3.VISTA_ISOMETRICA][1]),
        perfil_real=bool(vista.get("perfil_real", True)),
    )
    png = cena_3d_png.png_da_cena(desenho, escala=2.0)
    return ImagemDiagrama(
        desenho.titulo or "Modelo em 3D",
        legenda,
        png,
        round(desenho.largura * 2),
        round(desenho.altura * 2),
    )


def _figuras_3d(resultados: Mapping[str, Any]) -> list[tuple[Any, float]]:
    """``figura_3d`` (a cena gravada pela página Modelo em 3D) e ``escada_3d`` (a escada da página
    Degrau de escada, no modo escolhido: detalhada ou casca translúcida)."""
    figuras: list[tuple[Any, float]] = []
    gravada = resultados.get("figura_3d")
    if isinstance(gravada, Mapping) and isinstance(gravada.get("cena"), Mapping):
        from core import cena_3d as c3

        cena = c3.cena_de_dicionario(dict(gravada["cena"]))
        legenda = str(gravada.get("legenda") or "Modelo em 3D.")
        figuras.append((imagem_da_cena(cena, gravada, legenda), LARGURA_DESENHO_MM))
    # ``figuras_3d``: várias cenas no mesmo formato (as zonas do vento em cada direção).
    varias = resultados.get("figuras_3d")
    for item in varias if isinstance(varias, list) else []:
        if isinstance(item, Mapping) and isinstance(item.get("cena"), Mapping):
            from core import cena_3d as c3

            cena = c3.cena_de_dicionario(dict(item["cena"]))
            legenda = str(item.get("legenda") or "Desenho em 3D.")
            figuras.append((imagem_da_cena(cena, item, legenda), LARGURA_DESENHO_MM))
    escada = resultados.get("escada_3d")
    if isinstance(escada, Mapping):
        from core import cena_escada as ce

        cena = ce.cena_do_registro(escada)
        modo = str(escada.get("modo") or ce.MODO_DETALHADO).lower()
        figuras.append(
            (imagem_da_cena(cena, escada, f"Escada em 3D ({modo})."), LARGURA_DESENHO_MM)
        )
    return figuras


def imagens_gravadas(resultados: Mapping[str, Any]) -> list[tuple[Any, float]]:
    """Figuras que qualquer módulo pode gravar no registro, redesenhadas aqui.

    * ``figura_eixos_fundacao`` — o sistema de coordenadas das reações nas bases, com a ação e a
      reação no pé (:mod:`core.desenho_eixos_fundacao`);
    * ``figura_ligacao`` — o desenho da ligação (:mod:`core.ligacoes`);
    * ``figura_base_de_pilar`` — a planta e o corte da base (:mod:`core.desenho_placa_base`);
    * ``figura_forcas_por_nivel`` — a elevação com a força do vento em cada nível
      (:func:`core.vento_aberto_desenho.niveis_para_o_registro`);
    * ``figura_sensores`` — cada sensor do SolidWorks combinação a combinação, com o limite
      (:func:`core.desenho_dos_sensores.paineis_para_o_registro`);
    * ``esquematico_escada`` — a vista lateral da escada (:mod:`core.escada_lances`);
    * ``graficos_no_tempo`` — curvas no tempo e mapas de calor (:mod:`core.figuras_no_tempo`);
    * ``figuras_portico`` — lista de ``{"titulo", "caso", "modelo", "modelo_deformada",
      "caso_deformada"}``: o modelo do núcleo de pórtico plano (:mod:`core.portico_plano`) é
      resolvido de novo e sai com estrutura, reações, N, V, M, tensão e deformada (Ftool); a chave
      opcional ``"figuras"`` (lista: "estrutura", "reacoes", "N", "V", "M", "tensao",
      "deformada") escolhe quais.
    """
    from core import escada_lances as el
    from core import portico_figuras as pf
    from core import portico_plano as pp

    figuras: list[Any] = []
    eixos_fundacao = resultados.get("figura_eixos_fundacao")
    if isinstance(eixos_fundacao, Mapping):
        from core import desenho_eixos_fundacao as de

        figuras.append(
            (
                de.figura_dos_eixos(
                    str(eixos_fundacao.get("eixo_vertical") or "Y"),
                    str(eixos_fundacao.get("eixos") or "fundação"),
                ),
                LARGURA_DESENHO_MM,
            )
        )
    figuras.extend(_figuras_3d(resultados))
    ligacao = resultados.get("figura_ligacao")
    if isinstance(ligacao, Mapping):
        from core import ligacoes as lg

        figuras.append((lg.figura_gravada(ligacao), LARGURA_DESENHO_MM))
    base_de_pilar = resultados.get("figura_base_de_pilar")
    if isinstance(base_de_pilar, Mapping) and isinstance(base_de_pilar.get("entrada"), Mapping):
        from core import base_de_pilar as bp
        from core.desenho_placa_base import figura_da_base

        resultado = bp.calcular(bp.entrada_de_dicionario(base_de_pilar["entrada"]))
        figuras.append((figura_da_base(resultado), LARGURA_DESENHO_MM))
    niveis = resultados.get("figura_forcas_por_nivel")
    if isinstance(niveis, Mapping):
        from core import cena_3d_png
        from core import vento_aberto_desenho as vad

        colunas, titulo, subtitulo = vad.niveis_do_registro(niveis)
        if colunas:
            desenho = vad.desenho_das_forcas_por_nivel(colunas, titulo=titulo, subtitulo=subtitulo)
            imagem = ImagemDiagrama(
                desenho.titulo,
                "Força característica do vento em cada nível, cortante de cada andar e momento na "
                "base (NBR 6123:2023, capítulo 8).",
                cena_3d_png.png_da_cena(desenho, escala=2.0),
                round(desenho.largura * 2),
                round(desenho.altura * 2),
            )
            figuras.append((imagem, LARGURA_DESENHO_MM))
    sensores = resultados.get("figura_sensores")
    if isinstance(sensores, Mapping):
        from core import cena_3d_png
        from core import desenho_dos_sensores as dds

        paineis = dds.paineis_do_registro(sensores)
        if paineis:
            desenho = dds.desenho_dos_sensores(paineis)
            imagem = ImagemDiagrama(
                desenho.titulo,
                "Resultado de cada sensor do SolidWorks em cada combinação; a linha tracejada é o "
                "limite e a barra escura, a combinação que governa.",
                cena_3d_png.png_da_cena(desenho, escala=2.0),
                round(desenho.largura * 2),
                round(desenho.altura * 2),
            )
            figuras.append((imagem, LARGURA_DESENHO_MM))
    esquematico = resultados.get("esquematico_escada")
    if isinstance(esquematico, Mapping):
        figuras.append(
            (el.figura_esquematico(*el.geometria_do_dicionario(esquematico)), LARGURA_DESENHO_MM)
        )
    porticos = resultados.get("figuras_portico")
    for item in porticos if isinstance(porticos, list) else []:
        if not isinstance(item, Mapping) or not isinstance(item.get("modelo"), Mapping):
            continue
        principal = pp.resolver(pp.de_dicionario(item["modelo"]))
        servico = item.get("modelo_deformada")
        deformada = pp.resolver(pp.de_dicionario(servico)) if isinstance(servico, Mapping) else None
        escolhidas = item.get("figuras")
        figuras.extend(
            (figura, LARGURA_DIAGRAMA_MM)
            for figura in pf.figuras_do_portico(
                principal,
                prefixo=str(item.get("titulo") or ""),
                caso=str(item.get("caso") or ""),
                deformada=deformada,
                caso_deformada=str(item.get("caso_deformada") or ""),
                apenas=[str(c) for c in escolhidas] if isinstance(escolhidas, list) else None,
            )
        )
    figuras.extend(_figuras_2d(resultados))
    figuras.extend(_figura_da_coluna(resultados))
    figuras.extend(_figura_dos_parafusos(resultados))
    figuras.extend(_figuras_do_caso(resultados))
    figuras.extend(_figuras_no_tempo(resultados))
    figuras.extend(grafico_da_fadiga(resultados.get("grafico_fadiga")))
    figuras.extend(graficos_do_incendio(resultados.get("grafico_incendio")))
    return figuras


def grafico_da_fadiga(dados: Any) -> list[tuple[Any, float]]:
    """``grafico_fadiga``: as curvas S-N (faixa admissível σ_SR × N, NBR 8800 Anexo H) das
    categorias usadas, em escala logarítmica, com o Δσ de cada detalhe no N da vida útil; em
    vermelho os que passam da curva."""
    if not isinstance(dados, Mapping):
        return []
    from core import fadiga_estrutural as fe

    N = _numero(dados.get("N"))
    detalhes = [d for d in dados.get("detalhes") or [] if isinstance(d, Mapping)]
    if not N or N <= 0 or not detalhes:
        return []
    cores = (COR_PRINCIPAL, COR_SECUNDARIA, COR_APOIO, COR_TORQUE_SEGURA, COR_NEUTRA)
    curvas = []
    vistas: dict[tuple[str, float], str] = {}
    for d in detalhes:
        chave = (str(d.get("categoria")), float(d.get("R") or 1.0))
        if chave in vistas or chave[0] not in fe.CATEGORIAS:
            continue
        cor = cores[len(vistas) % len(cores)]
        vistas[chave] = cor
        pontos = []
        for k in range(41):
            n = 10 ** (4 + 4 * k / 40)
            sr, _ = fe.faixa_admissivel(chave[0], n, R=chave[1])
            pontos.append((math.log10(n), math.log10(max(sr, 1e-3))))
        rotulo = f"categoria {chave[0]}" + (f" (R = {chave[1]:.3f})" if chave[1] < 1 else "")
        curvas.append(Curva(pontos, cor=cor, rotulo=rotulo.replace(".", ",")))
    marcadores = []
    for d in detalhes:
        delta = _numero(d.get("delta"))
        chave = (str(d.get("categoria")), float(d.get("R") or 1.0))
        if not delta or delta <= 0 or chave not in vistas:
            continue
        sr, _ = fe.faixa_admissivel(chave[0], N, R=chave[1])
        excede = bool(d.get("verificado")) and delta > sr
        marcadores.append(
            Marcador(
                math.log10(N),
                math.log10(delta),
                f"{d.get('nome')}: Δσ = {delta:.0f} MPa".replace(".", ","),
                cor=COR_DESTAQUE if excede else COR_TEXTO,
            )
        )
    grafico = GraficoXY(
        "Curvas S-N das categorias dos detalhes",
        "log₁₀ N (número de ciclos)",
        "log₁₀ σ_SR (MPa)",
        curvas=curvas,
        marcadores=marcadores,
        dominio_x=(4.0, 8.0),
        notas=(
            f"N da vida útil = {N:,.0f} ciclos (log₁₀ N = {math.log10(N):.2f})".replace(",", "."),
            "Ponto = faixa de variação Δσ do detalhe; acima da curva da categoria, não atende.",
        ),
    )
    return [
        (
            renderizar_xy(
                grafico,
                legenda=(
                    "Faixa admissível de variação de tensões σ_SR em função do número de ciclos "
                    "(ABNT NBR 8800:2025, Anexo H, Tabela H.1), com a faixa Δσ de cada detalhe."
                ),
            ),
            LARGURA_DIAGRAMA_MM,
        )
    ]


def graficos_do_incendio(dados: Any) -> list[tuple[Any, float]]:
    """``grafico_incendio``: a temperatura dos gases (curva-padrão) e a do aço ao longo do tempo
    até o TRRF, e os fatores de redução k_y,θ e k_E,θ (NBR 14323, Tabela 1) com a temperatura
    do aço no TRRF marcada."""
    if not isinstance(dados, Mapping):
        return []
    from core import incendio as inc

    curva = [c for c in dados.get("curva") or [] if isinstance(c, Sequence) and len(c) == 3]
    theta = _numero(dados.get("theta"))
    trrf = _numero(dados.get("trrf"))
    figuras: list[tuple[Any, float]] = []
    if curva and theta is not None and trrf:
        gases = [(float(t), float(g)) for t, g, _ in curva]
        aco = [(float(t), float(a)) for t, _, a in curva]
        curvas = [Curva(gases, cor=COR_DESTAQUE, rotulo="gases (curva-padrão, ISO 834)")]
        if not dados.get("informada"):
            curvas.append(Curva(aco, cor=COR_PRINCIPAL, rotulo="aço"))
        figuras.append(
            (
                renderizar_xy(
                    GraficoXY(
                        "Temperatura no incêndio-padrão",
                        "tempo (min)",
                        "temperatura (°C)",
                        curvas=curvas,
                        marcadores=(
                            Marcador(
                                trrf, theta, f"θ_a = {theta:.0f} °C no TRRF de {trrf:.0f} min"
                            ),
                        ),
                        dominio_y=(0.0, max(g for _, g in gases) * 1.08),
                    ),
                    legenda=(
                        "Temperatura dos gases pela curva-padrão e temperatura uniforme do aço até "
                        "o TRRF (ABNT NBR 14323, 8.5.1)."
                    ),
                ),
                LARGURA_DIAGRAMA_MM,
            )
        )
    if theta is not None:
        ky = [(float(t), float(y)) for t, y, _ in inc.TABELA_1]
        kE = [(float(t), float(e)) for t, _, e in inc.TABELA_1]
        k_y, k_e = inc.fatores(theta)
        figuras.append(
            (
                renderizar_xy(
                    GraficoXY(
                        "Fatores de redução do aço com a temperatura",
                        "temperatura do aço θ_a (°C)",
                        "fator de redução",
                        curvas=(
                            Curva(ky, cor=COR_PRINCIPAL, rotulo="k_y,θ (escoamento)"),
                            Curva(kE, cor=COR_SECUNDARIA, rotulo="k_E,θ (módulo de elasticidade)"),
                        ),
                        marcadores=(
                            Marcador(theta, k_y, f"k_y = {k_y:.3f}".replace(".", ",")),
                            Marcador(
                                theta,
                                k_e,
                                f"k_E = {k_e:.3f}".replace(".", ","),
                                cor=COR_SECUNDARIA,
                                deslocamento=(8, 6),
                            ),
                        ),
                        dominio_y=(0.0, 1.05),
                    ),
                    legenda=(
                        "Fatores de redução da resistência ao escoamento e do módulo de "
                        "elasticidade (ABNT NBR 14323, Tabela 1), na temperatura do aço no TRRF."
                    ),
                ),
                LARGURA_DIAGRAMA_MM,
            )
        )
    return figuras


def _figuras_no_tempo(resultados: Mapping[str, Any]) -> list[tuple[Any, float]]:
    """``graficos_no_tempo``: curvas no tempo e mapas de calor das contas no tempo
    (:mod:`core.figuras_no_tempo`)."""
    from core import figuras_no_tempo as fnt

    return [(figura, LARGURA_DIAGRAMA_MM) for figura in fnt.figuras_do_registro(resultados)]


def _figuras_2d(resultados: Mapping[str, Any]) -> list[tuple[Any, float]]:
    """``figuras_2d``: desenhos 2D prontos (:func:`core.cena_3d.desenho_para_dicionario`)."""
    from core import cena_3d as c3
    from core import cena_3d_png

    figuras: list[tuple[Any, float]] = []
    brutas = resultados.get("figuras_2d")
    for item in brutas if isinstance(brutas, list) else []:
        desenho = c3.desenho_de_dicionario(item)
        if desenho is None or not desenho.itens:
            continue
        legenda = str(item.get("legenda") or desenho.subtitulo or desenho.titulo)
        imagem = ImagemDiagrama(
            desenho.titulo or "Desenho",
            legenda,
            cena_3d_png.png_da_cena(desenho, escala=2.0),
            round(desenho.largura * 2),
            round(desenho.altura * 2),
        )
        figuras.append((imagem, LARGURA_DESENHO_MM))
    return figuras


def _figura_da_coluna(resultados: Mapping[str, Any]) -> list[tuple[Any, float]]:
    """``figura_coluna``: a seção (se gravada com ela) e a coluna em pé
    (:func:`core.desenho_da_coluna.coluna_para_o_registro`)."""
    dados = resultados.get("figura_coluna")
    if not isinstance(dados, Mapping):
        return []
    from core import desenho_da_coluna as dc
    from core.desenho_da_secao import figura_da_secao

    coluna, giro, com_secao = dc.coluna_do_registro(dados)
    figuras: list[tuple[Any, float]] = []
    if com_secao:
        figuras.append((figura_da_secao(coluna.secao, giro_graus=giro), LARGURA_DIAGRAMA_MM))
    em_pe = dc.figura_da_coluna(coluna)
    legenda = str(dados.get("legenda") or "")
    if legenda:
        em_pe = ImagemDiagrama(em_pe.titulo, legenda, em_pe.png, em_pe.largura_px,
                               em_pe.altura_px)  # fmt: skip
    figuras.append((em_pe, LARGURA_DESENHO_MM))
    return figuras


def _figura_dos_parafusos(resultados: Mapping[str, Any]) -> list[tuple[Any, float]]:
    """``figura_parafusos``: a ligação é refeita pela entrada gravada e desenhada (planta e
    corte); se o aproveitamento não bater com o registrado, a figura é omitida com o motivo."""
    dados = resultados.get("figura_parafusos")
    if not isinstance(dados, Mapping):
        return []
    from core import desenho_parafusos as dp

    figura = dp.figura_do_registro(dados, _numero(resultados.get("utilizacao_maxima")))
    return [] if figura is None else [(figura, LARGURA_DESENHO_MM)]


def _figuras_do_caso(resultados: Mapping[str, Any]) -> list[tuple[Any, float]]:
    """``figuras_do_caso`` (Cálculo de peças e Desenhar seção): o caso é refeito com os valores
    gravados e as figuras dele entram no memorial."""
    from core import elementos_base as eb

    dados = resultados.get(eb.CHAVE_FIGURAS_DO_CASO)
    if not isinstance(dados, Mapping):
        return []
    caso = _caso_do_registro(str(dados.get("caso") or ""))
    if caso is None:
        return []
    figuras: list[tuple[Any, float]] = []
    for figura in eb.figuras_de_novo(caso, dados):
        with Image.open(io.BytesIO(figura.png)) as aberta:
            largura, altura = aberta.size
        imagem = ImagemDiagrama(figura.titulo, figura.legenda or figura.titulo, figura.png,
                                largura, altura)  # fmt: skip
        figuras.append((imagem, LARGURA_DIAGRAMA_MM))
    return figuras


def _caso_do_registro(caso_id: str) -> Any:
    """O caso do Cálculo de peças (ou a seção desenhada) pelo id gravado; ``None`` se não existe
    mais."""
    from core import elementos_catalogo as cat
    from core import secao_relatorio as sr

    if caso_id == sr.CASO.id:
        return sr.CASO
    return cat.CASOS.get(caso_id)


#: Chaves de ``resultados`` que só guardam dados para redesenhar figuras: não são resultado e não
#: aparecem como texto em nenhum capítulo do memorial.
CHAVES_DE_FIGURA = frozenset(
    {
        "figura_eixos_fundacao",
        "figura_3d",
        "figuras_3d",
        "escada_3d",
        "figura_ligacao",
        "figura_base_de_pilar",
        "figura_forcas_por_nivel",
        "figura_sensores",
        "esquematico_escada",
        "figuras_portico",
        "figuras_2d",
        "figura_coluna",
        "figura_parafusos",
        "figuras_do_caso",
        "graficos_no_tempo",
        "grafico_fadiga",
        "grafico_incendio",
    }
)


def imagens_do_registro(
    registro: Mapping[str, Any], projeto: Mapping[str, Any]
) -> tuple[list[dict[str, Any]], str]:
    """Figuras do capítulo de um registro, no formato que Word e PDF consomem.

    Devolve ``(imagens, aviso)``; o aviso é vazio quando não há o que dizer.
    Módulos sem desenhista simplesmente não têm figura — o memorial não
    inventa gráfico para um cálculo que não o produziu.
    """
    modulo_id = str(registro.get("modulo_id") or "")
    entradas = registro.get("entradas") if isinstance(registro.get("entradas"), Mapping) else {}
    resultados = (
        registro.get("resultados") if isinstance(registro.get("resultados"), Mapping) else {}
    )
    try:
        if modulo_id == "vigas_eixos":
            from core.report_plugins import _diagramas_do_registro

            return _diagramas_do_registro(registro, projeto)
        if modulo_id == "circulo_mohr":
            desenhos = imagens_mohr(entradas, resultados)
        elif modulo_id == "flambagem_colunas":
            desenhos = imagens_flambagem(entradas, resultados)
        else:
            desenhos = []
        com_largura: list[tuple[Any, float | None]] = [(d, None) for d in desenhos]
        com_largura += list(imagens_gravadas(resultados))
        if not com_largura:
            return [], ""
    except Exception as erro:  # noqa: BLE001 - o memorial não pode cair por causa de um gráfico
        return [], f"Gráfico omitido: {erro}"
    saida = []
    for imagem, largura_mm in com_largura:
        item: dict[str, Any] = {
            "titulo": imagem.titulo,
            "legenda": imagem.legenda,
            "png": imagem.png,
            "largura_px": imagem.largura_px,
            "altura_px": imagem.altura_px,
        }
        if largura_mm:
            item["largura_mm"] = largura_mm
            item["largura_pol"] = round(largura_mm / 25.4, 2)
        saida.append(item)
    return saida, ""
