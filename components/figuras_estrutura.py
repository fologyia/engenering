"""Desenhos (SVG) do vento em estruturas abertas, da chapa de nó e de outras figuras das páginas.

A planta e a elevação do contraventamento e o esquema da viga de piso ficam no núcleo
(:mod:`core.desenho_contraventamento` e :mod:`core.desenho_viga_de_piso`), porque o memorial os
desenha também.

Sem dependências: cada função devolve texto SVG, que a página mostra com ``st.image``. Os desenhos
são esquemáticos mas em escala (o que importa é a proporção entre as peças), com as forças do
cálculo escritas sobre eles. Cores: azul = tração, vermelho = compressão, cinza = peça sem esforço
ou desprezada, laranja = vento.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from xml.sax.saxutils import escape

from components.cena_3d_svg import svg_da_cena
from core import cargas_esqueleto as ce
from core import cena_3d as c3
from core import contraventamento_ligacao as lig
from core import vento_aberto_desenho as vad
from core import vento_estrutura_aberta as va

COR_TEXTO = "#1f2328"
COR_FUNDO = "#fbfbfd"
COR_ESTRUTURA = "#5b6470"
COR_CONTRAVENTADO = "#1f4e8c"
COR_TRACAO = "#1f6feb"
COR_COMPRESSAO = "#cf222e"
COR_DESPREZADA = "#9aa1a9"
COR_VENTO = "#d4760a"
COR_CHAPA = "#f2d17a"
COR_PARAFUSO = "#3b3b3b"
FONTE = "sans-serif"


def _n(valor: float, casas: int = 1) -> str:
    if not math.isfinite(valor):
        return "∞"
    return f"{valor:.{casas}f}".replace(".", ",")


def _texto(
    x: float,
    y: float,
    conteudo: str,
    *,
    tamanho: float = 12.0,
    ancora: str = "middle",
    cor: str = COR_TEXTO,
    peso: str = "normal",
    giro: float = 0.0,
) -> str:
    transforma = f' transform="rotate({giro:.1f} {x:.1f} {y:.1f})"' if giro else ""
    return (
        f'<text x="{x:.1f}" y="{y:.1f}" font-size="{tamanho}" text-anchor="{ancora}" '
        f'dominant-baseline="middle" font-family="{FONTE}" font-weight="{peso}" fill="{cor}"'
        f"{transforma}>{escape(conteudo)}</text>"
    )


def _linha(
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    *,
    cor: str = COR_ESTRUTURA,
    largura: float = 2.0,
    tracejado: str = "",
) -> str:
    traco = f' stroke-dasharray="{tracejado}"' if tracejado else ""
    return (
        f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{cor}" '
        f'stroke-width="{largura}" stroke-linecap="round"{traco}/>'
    )


def _seta(
    x1: float, y1: float, x2: float, y2: float, *, cor: str = COR_VENTO, largura: float = 2.5
) -> str:
    comprimento = max(math.hypot(x2 - x1, y2 - y1), 1e-9)
    ux, uy = (x2 - x1) / comprimento, (y2 - y1) / comprimento
    bx, by = x2 - 10 * ux, y2 - 10 * uy
    px, py = -uy, ux
    ponta = f"{x2:.1f},{y2:.1f} {bx + 4.5 * px:.1f},{by + 4.5 * py:.1f} {bx - 4.5 * px:.1f},{by - 4.5 * py:.1f}"
    return _linha(x1, y1, bx, by, cor=cor, largura=largura) + (
        f'<polygon points="{ponta}" fill="{cor}"/>'
    )


def _svg(largura: float, altura: float, corpo: Sequence[str], titulo: str) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {largura:.0f} {altura:.0f}" '
        f'width="{largura:.0f}" height="{altura:.0f}" role="img">'
        f"<title>{escape(titulo)}</title>"
        f'<rect x="0" y="0" width="{largura:.0f}" height="{altura:.0f}" fill="{COR_FUNDO}"/>'
        + "".join(corpo)
        + "</svg>"
    )


def _legenda(x: float, y: float, itens: Sequence[tuple[str, str, str]]) -> list[str]:
    """Itens (cor, tracejado, texto) numa linha a partir de (x, y)."""
    partes = []
    for cor, tracejado, texto in itens:
        partes.append(_linha(x, y, x + 22, y, cor=cor, largura=3, tracejado=tracejado))
        partes.append(_texto(x + 28, y, texto, tamanho=11, ancora="start"))
        x += 34 + 6.2 * len(texto)
    return partes


# ---------------------------------------------------------------------------------------------
# Vento em estrutura aberta — os pórticos em perspectiva
# ---------------------------------------------------------------------------------------------
def svg_vento_elevacao(g: va.GeometriaAberta, r: va.VentoNaDirecao) -> str:
    """A grade de pórticos em 3D com a força de cada pórtico em cada nível — o de barlavento cheio,
    os de trás com o seu η —, o total de cada nível, a faixa da base e o φ, o C_a e o η de cada
    pórtico (a cena é a de :func:`core.vento_aberto_desenho.cena_dos_porticos`, a mesma do
    memorial)."""
    azimute, elevacao = vad.vista_dos_porticos(r)
    desenho = c3.projetar(
        vad.cena_dos_porticos(g, r),
        azimute=azimute,
        elevacao=elevacao,
        largura=1000.0,
        altura=640.0,
    )
    return svg_da_cena(desenho)


# ---------------------------------------------------------------------------------------------
# Ligação de contraventamento — chapa de nó no canto viga–coluna
# ---------------------------------------------------------------------------------------------
def svg_ligacao(r: lig.ResultadoLigacao) -> str:
    """A chapa de nó em escala (:mod:`core.desenho_ligacao_contraventamento`, o mesmo desenho que
    vai para o memorial)."""
    from core import desenho_ligacao_contraventamento as dlc

    return svg_da_cena(dlc.desenho(r))


# ---------------------------------------------------------------------------------------------
# Convenção de eixos do plano de cargas e limite de deslocamento da base técnica
# ---------------------------------------------------------------------------------------------
def svg_convencao_de_eixos(eixos: str) -> str:
    """Planta com as direções do vento e elevação com o eixo vertical e a gravidade."""
    from core import exportacao_cargas as ex

    vertical = ex.eixo_vertical(eixos)
    corpo: list[str] = [
        _texto(175, 20, "Planta — direções do vento", tamanho=13, peso="bold"),
        _texto(490, 20, "Elevação — vertical e gravidade", tamanho=13, peso="bold"),
        f'<rect x="110" y="100" width="130" height="80" fill="#eef1f5" stroke="{COR_ESTRUTURA}" '
        'stroke-width="1.5"/>',
        _texto(175, 140, "estrutura", tamanho=11, cor=COR_ESTRUTURA),
        _seta(40, 140, 100, 140),
        _texto(62, 126, "W0 → +X", tamanho=11, cor=COR_VENTO, peso="bold"),
        _seta(310, 140, 250, 140),
        _texto(290, 126, "W180 → −X", tamanho=11, cor=COR_VENTO, peso="bold"),
        _seta(175, 250, 175, 190),
        _texto(185, 238, "W90 → +Y", tamanho=11, ancora="start", cor=COR_VENTO, peso="bold"),
        _seta(175, 40, 175, 92),
        _texto(185, 56, "W270 → −Y", tamanho=11, ancora="start", cor=COR_VENTO, peso="bold"),
        _seta(30, 262, 72, 262, cor=COR_TEXTO, largura=1.8),
        _texto(80, 262, "X", tamanho=12, ancora="start", peso="bold"),
        _seta(30, 262, 30, 220, cor=COR_TEXTO, largura=1.8),
        _texto(
            22, 210, "Y" if vertical == "Z" else "Y → −Z", tamanho=12, ancora="start", peso="bold"
        ),
        _linha(420, 235, 620, 235, cor=COR_ESTRUTURA, largura=1.5),
        _linha(450, 235, 450, 110, cor=COR_ESTRUTURA, largura=3),
        _linha(590, 235, 590, 110, cor=COR_ESTRUTURA, largura=3),
        _linha(450, 110, 590, 110, cor=COR_ESTRUTURA, largura=3),
        _seta(520, 135, 520, 200, cor=COR_COMPRESSAO, largura=2.2),
        _texto(530, 168, "g", tamanho=13, ancora="start", cor=COR_COMPRESSAO, peso="bold"),
        _seta(380, 262, 380, 205, cor=COR_TEXTO, largura=1.8),
        _texto(380, 195, vertical, tamanho=12, peso="bold"),
        _seta(380, 262, 420, 262, cor=COR_TEXTO, largura=1.8),
        _texto(428, 262, "X", tamanho=12, ancora="start", peso="bold"),
        _texto(
            320,
            288,
            "No plano: Z (vertical) com valor positivo = para baixo; X e Y levam o sinal no valor.",
            tamanho=11,
        ),
    ]
    altura = 310.0
    if vertical == "Y":
        corpo.append(
            _texto(
                320,
                305,
                "No SolidWorks (Y para cima): X → X · Y da planta → −Z · Z (vertical) → Y",
                tamanho=11,
                peso="bold",
            )
        )
        altura = 322.0
    return _svg(640, altura, corpo, "Convenção de eixos e direções do vento")


def svg_limite_de_deslocamento(divisor: float, maximo_mm: float | None, altura_m: float) -> str:
    """Pórtico deslocado pelo vento com o limite δ ≤ H/divisor escrito."""
    limite = altura_m * 1000.0 / divisor
    if maximo_mm:
        limite = min(limite, maximo_mm)
    corpo = [
        _linha(90, 220, 330, 220, cor=COR_ESTRUTURA, largura=1.5),
        _linha(130, 220, 130, 70, cor=COR_ESTRUTURA, largura=3),
        _linha(290, 220, 290, 70, cor=COR_ESTRUTURA, largura=3),
        _linha(130, 70, 290, 70, cor=COR_ESTRUTURA, largura=3),
        _linha(130, 220, 162, 70, cor=COR_TRACAO, largura=2, tracejado="6 4"),
        _linha(290, 220, 322, 70, cor=COR_TRACAO, largura=2, tracejado="6 4"),
        _linha(162, 70, 322, 70, cor=COR_TRACAO, largura=2, tracejado="6 4"),
        _seta(30, 55, 122, 55),
        _texto(60, 42, "vento", tamanho=11, cor=COR_VENTO, peso="bold"),
        _linha(290, 50, 322, 50, cor=COR_TEXTO, largura=1.2),
        _linha(290, 44, 290, 56, cor=COR_TEXTO, largura=1.2),
        _linha(322, 44, 322, 56, cor=COR_TEXTO, largura=1.2),
        _texto(306, 36, "δ", tamanho=14, peso="bold"),
        _linha(100, 220, 100, 70, cor=COR_TEXTO, largura=1.2),
        _linha(94, 220, 106, 220, cor=COR_TEXTO, largura=1.2),
        _linha(94, 70, 106, 70, cor=COR_TEXTO, largura=1.2),
        _texto(92, 145, f"H = {_n(altura_m, 2)} m", tamanho=11, ancora="end"),
        _texto(
            210,
            245,
            f"δ ≤ H/{divisor:g}"
            + (f" (máx. {maximo_mm:g} mm)" if maximo_mm else "")
            + f" = {_n(limite, 1)} mm",
            tamanho=13,
            peso="bold",
        ),
    ]
    return _svg(360, 262, corpo, "Limite do deslocamento horizontal do topo")


def svg_placa_de_base(
    *,
    comprimento_mm: float,
    largura_mm: float,
    altura_perfil_mm: float,
    largura_mesa_mm: float,
    espessura_mesa_mm: float,
    espessura_alma_mm: float,
    chumbadores: int,
    distancia_mm: float,
    furo_mm: float,
    arruela_mm: float,
) -> str:
    """Planta da placa de base: o pilar (seção I), os chumbadores em duas linhas a ±f, furos e arruelas."""
    escala = 300.0 / max(comprimento_mm, largura_mm)
    cx, cy = 180.0, 190.0
    meio_n, meio_b = comprimento_mm * escala / 2, largura_mm * escala / 2
    corpo: list[str] = [
        f'<rect x="{cx - meio_n:.1f}" y="{cy - meio_b:.1f}" width="{2 * meio_n:.1f}" '
        f'height="{2 * meio_b:.1f}" fill="#e9edf2" stroke="{COR_ESTRUTURA}" stroke-width="1.6"/>',
    ]
    # Pilar: a alma na direção de N (a do momento), as mesas perpendiculares.
    d, bf = altura_perfil_mm * escala, largura_mesa_mm * escala
    tf, tw = max(espessura_mesa_mm * escala, 2.0), max(espessura_alma_mm * escala, 1.5)
    for lado in (-1, 1):
        x = cx + lado * (d / 2 - tf / 2)
        corpo.append(
            f'<rect x="{x - tf / 2:.1f}" y="{cy - bf / 2:.1f}" width="{tf:.1f}" height="{bf:.1f}" '
            f'fill="{COR_CONTRAVENTADO}"/>'
        )
    corpo.append(
        f'<rect x="{cx - d / 2:.1f}" y="{cy - tw / 2:.1f}" width="{d:.1f}" height="{tw:.1f}" '
        f'fill="{COR_CONTRAVENTADO}"/>'
    )
    # Chumbadores: metade em cada linha (a do lado tracionado e a oposta).
    por_linha = [chumbadores - chumbadores // 2, chumbadores // 2]
    borda = max(furo_mm, arruela_mm) * escala / 2 + 6
    for lado, quantidade in zip((1, -1), por_linha, strict=True):
        x = cx + lado * distancia_mm * escala
        if quantidade == 1:
            posicoes = [cy]
        else:
            passo = (2 * meio_b - 2 * borda) / (quantidade - 1)
            posicoes = [cy - meio_b + borda + i * passo for i in range(quantidade)]
        for y in posicoes:
            a = arruela_mm * escala
            corpo += [
                f'<rect x="{x - a / 2:.1f}" y="{y - a / 2:.1f}" width="{a:.1f}" height="{a:.1f}" '
                f'fill="none" stroke="{COR_PARAFUSO}" stroke-width="1" stroke-dasharray="3 2"/>',
                f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{furo_mm * escala / 2:.1f}" fill="#ffffff" '
                f'stroke="{COR_PARAFUSO}" stroke-width="1.2"/>',
                f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{max(furo_mm * escala / 4, 2):.1f}" '
                f'fill="{COR_PARAFUSO}"/>',
            ]
    topo, base = cy - meio_b, cy + meio_b
    esquerda, direita = cx - meio_n, cx + meio_n
    corpo += [
        # N embaixo, B à direita, f em cima.
        _linha(esquerda, base + 22, direita, base + 22, cor=COR_TEXTO, largura=1),
        _linha(esquerda, base + 16, esquerda, base + 28, cor=COR_TEXTO, largura=1),
        _linha(direita, base + 16, direita, base + 28, cor=COR_TEXTO, largura=1),
        _texto(cx, base + 38, f"N = {_n(comprimento_mm, 0)} mm", tamanho=12, peso="bold"),
        _linha(direita + 22, topo, direita + 22, base, cor=COR_TEXTO, largura=1),
        _linha(direita + 16, topo, direita + 28, topo, cor=COR_TEXTO, largura=1),
        _linha(direita + 16, base, direita + 28, base, cor=COR_TEXTO, largura=1),
        _texto(
            direita + 36, cy, f"B = {_n(largura_mm, 0)} mm", tamanho=12, ancora="start", peso="bold"
        ),
        _linha(cx, topo - 18, cx + distancia_mm * escala, topo - 18, cor=COR_TRACAO, largura=1),
        _linha(cx, topo - 24, cx, topo - 12, cor=COR_TRACAO, largura=1),
        _linha(
            cx + distancia_mm * escala,
            topo - 24,
            cx + distancia_mm * escala,
            topo - 12,
            cor=COR_TRACAO,
            largura=1,
        ),
        _texto(
            cx + distancia_mm * escala / 2,
            topo - 30,
            f"f = {_n(distancia_mm, 0)} mm",
            tamanho=11,
            cor=COR_TRACAO,
        ),
        _texto(
            esquerda,
            topo - 52,
            f"Furo {_n(furo_mm, 0)} mm · arruela {_n(arruela_mm, 0)} mm (tracejada)",
            tamanho=11,
            ancora="start",
        ),
        _linha(cx, topo - 6, cx, base + 6, cor=COR_COMPRESSAO, largura=1, tracejado="8 3 2 3"),
        _texto(cx + 6, base - 10, "eixo forte", tamanho=10, ancora="start", cor=COR_COMPRESSAO),
    ]
    return _svg(470, base + 56, corpo, "Placa de base do pilar em planta")


def svg_planta_do_esqueleto(r: ce.ResultadoEsqueleto, nivel: int, caso: str) -> str:
    """Planta de um nível: eixos, vigas, secundárias, guarda-corpo e a carga do caso em cada viga.

    X para a direita e Y para cima, como na planta do programa. Viga com carga do caso em
    laranja, com o valor (kN/m) no meio; sem carga, em cinza. As setas mostram o vão do piso.
    """
    e = r.entrada
    xs, ys = e.eixos_x_m, e.eixos_y_m
    nx, ny = ce.nomes_dos_eixos(e)
    n = e.niveis[nivel - 1]
    vao_x, vao_y = xs[-1] - xs[0], ys[-1] - ys[0]
    escala = min(560.0 / vao_x, 300.0 / vao_y)
    esquerda, topo = 70.0, 70.0
    largura, altura = vao_x * escala, vao_y * escala

    def px(x: float) -> float:
        return esquerda + (x - xs[0]) * escala

    def py(y: float) -> float:
        return topo + (ys[-1] - y) * escala

    cargas = {c.barra: c.valor_kN_m for c in ce.por_barra(r) if c.caso == caso}
    corpo: list[str] = []
    # Eixos (tracejados, com o nome no círculo).
    for i, x in enumerate(xs):
        corpo.append(
            _linha(
                px(x),
                topo - 28,
                px(x),
                topo + altura + 12,
                cor="#c3c8cf",
                largura=0.8,
                tracejado="6 4",
            )
        )
        corpo.append(
            f'<circle cx="{px(x):.1f}" cy="{topo - 40:.1f}" r="11" fill="#ffffff" stroke="{COR_ESTRUTURA}"/>'
        )
        corpo.append(_texto(px(x), topo - 40, nx[i], tamanho=11, peso="bold"))
    for j, y in enumerate(ys):
        corpo.append(
            _linha(
                esquerda - 28,
                py(y),
                esquerda + largura + 12,
                py(y),
                cor="#c3c8cf",
                largura=0.8,
                tracejado="6 4",
            )
        )
        corpo.append(
            f'<circle cx="{esquerda - 40:.1f}" cy="{py(y):.1f}" r="11" fill="#ffffff" stroke="{COR_ESTRUTURA}"/>'
        )
        corpo.append(_texto(esquerda - 40, py(y), ny[j], tamanho=11, peso="bold"))
    # Guarda-corpo: faixa laranja por fora das bordas que o têm.
    afastamento = 7.0
    bordas = {
        ce.BORDA_X_MENOS: (esquerda - afastamento, topo, esquerda - afastamento, topo + altura),
        ce.BORDA_X_MAIS: (
            esquerda + largura + afastamento,
            topo,
            esquerda + largura + afastamento,
            topo + altura,
        ),
        ce.BORDA_Y_MENOS: (
            esquerda,
            topo + altura + afastamento,
            esquerda + largura,
            topo + altura + afastamento,
        ),
        ce.BORDA_Y_MAIS: (esquerda, topo - afastamento, esquerda + largura, topo - afastamento),
    }
    for borda in n.bordas_com_guarda_corpo:
        corpo.append(_linha(*bordas[borda], cor=COR_VENTO, largura=3, tracejado="10 4"))
    # Vigas do nível.
    for b in r.barras:
        if b.nivel != nivel or b.tipo == ce.TIPO_PILAR:
            continue
        x1, y1, x2, y2 = px(b.inicio[0]), py(b.inicio[1]), px(b.fim[0]), py(b.fim[1])
        valor = cargas.get(b.nome)
        cor = COR_VENTO if valor else COR_DESPREZADA
        espessura = 4.0 if b.tipo == ce.TIPO_VIGA else 2.2
        corpo.append(_linha(x1, y1, x2, y2, cor=cor, largura=espessura))
        if valor:
            meio_x, meio_y = (x1 + x2) / 2, (y1 + y2) / 2
            vertical = abs(x2 - x1) < abs(y2 - y1)
            corpo.append(
                _texto(
                    meio_x + (9 if vertical else 0),
                    meio_y - (0 if vertical else 8),
                    f"{valor:.2f}".replace(".", ","),
                    tamanho=9.5,
                    cor=COR_TEXTO,
                    giro=-90 if vertical else 0,
                )
            )
    # Pilares nos cruzamentos.
    for x in xs:
        for y in ys:
            corpo.append(
                f'<rect x="{px(x) - 5:.1f}" y="{py(y) - 5:.1f}" width="10" height="10" '
                f'fill="{COR_CONTRAVENTADO}"/>'
            )
    # Vão do piso: seta dupla no primeiro painel, perpendicular às vigas que recebem o piso.
    if n.vigas_paralelas_a == ce.DIRECAO_X:
        cx = px(xs[0]) + 0.25 * (px(xs[1]) - px(xs[0]))  # fora do meio, onde ficam os valores
        corpo.append(_seta(cx, py(ys[0]) - 4, cx, py(ys[1]) + 4, cor=COR_TRACAO, largura=1.3))
        corpo.append(_seta(cx, py(ys[1]) + 4, cx, py(ys[0]) - 4, cor=COR_TRACAO, largura=1.3))
    else:
        cy = py(ys[0]) + 0.25 * (py(ys[1]) - py(ys[0]))
        corpo.append(_seta(px(xs[0]) + 4, cy, px(xs[1]) - 4, cy, cor=COR_TRACAO, largura=1.3))
        corpo.append(_seta(px(xs[1]) - 4, cy, px(xs[0]) + 4, cy, cor=COR_TRACAO, largura=1.3))
    base = topo + altura + 34
    corpo.append(
        _texto(
            esquerda,
            base,
            f"Nível {nivel} ({'+' if n.cota_m >= 0 else ''}{n.cota_m:.2f} m) — caso {caso}, "
            "kN/m em cada viga".replace(".", ","),
            tamanho=12,
            ancora="start",
            peso="bold",
        )
    )
    corpo += _legenda(
        esquerda,
        base + 20,
        [
            (COR_VENTO, "", f"viga com carga do caso {caso}"),
            (COR_DESPREZADA, "", "sem carga deste caso"),
            (COR_VENTO, "10 4", "guarda-corpo"),
            (COR_TRACAO, "", "vão do piso"),
        ],
    )
    return _svg(max(esquerda + largura + 40, 640.0), base + 36, corpo, f"Planta do nível {nivel}")
