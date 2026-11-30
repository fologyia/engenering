"""Tabelas, figuras e textos do memorial Anglo desenhados no Word, aproveitando a página.

Regras de paginação (o que um memorial bem diagramado faz):

* **largura** — a tabela ocupa a largura útil inteira; cada coluna fica com a largura que o módulo
  pediu (``larguras``) ou, sem ela, proporcional ao que a coluna tem de escrito, para o texto
  longo não virar uma tira vertical numa coluna estreita;
* **tabela curta inteira** — até :data:`LINHAS_DA_TABELA_CURTA` linhas, a tabela não se divide:
  ela vai inteira para a página seguinte se não couber;
* **nada de linha sozinha** — na tabela longa, o cabeçalho segue com as primeiras linhas e as
  duas últimas linhas seguem juntas; o cabeçalho se repete em cada página e nenhuma linha se
  parte entre duas páginas;
* **legenda com a tabela** — a legenda fica na mesma página da tabela; a figura, na mesma página
  da legenda;
* **figuras lado a lado** — elevações, plantas e grupos de barras (bloco ``galeria``) vão duas
  por linha, numa tabela sem bordas.

Sem Streamlit.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping, Sequence
from io import BytesIO
from typing import Any

from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Emu, Pt, RGBColor

LINHAS_DA_TABELA_CURTA = 14
#: Altura útil da página A4 do modelo Anglo, em pontos (descontados cabeçalho e rodapé), e a
#: fração dela que uma tabela pode ocupar para ir inteira para a página seguinte.
ALTURA_UTIL_PT = 690.0
FRACAO_DA_PAGINA_INTEIRA = 0.85
FONTE_MINIMA = 7.0
FONTE_MAXIMA = 9.0
COR_DO_DETALHE = RGBColor(0x5B, 0x66, 0x75)
_NUMERICO = re.compile(r"^[-+−]?[\d.,]+\s*(%|mm|kN|kN·m|MPa|m)?$|^[-—–]$")


class Numeracao:
    """Os números das tabelas e das figuras, na ordem em que aparecem."""

    def __init__(self, tabelas: int = 0, figuras: int = 0) -> None:
        self.tabelas = tabelas
        self.figuras = figuras

    def tabela(self, legenda: str) -> str:
        self.tabelas += 1
        return f"Tabela {self.tabelas} – {_sem_prefixo(legenda)}"

    def figura(self, legenda: str) -> str:
        self.figuras += 1
        return f"Figura {self.figuras} – {_sem_prefixo(legenda)}"


def _sem_prefixo(legenda: str) -> str:
    return re.sub(r"^(Tabela|Figura)\s+\d+\s*[.–-]\s*", "", str(legenda or "").strip())


def largura_util_dxa(doc: Any) -> int:
    secao = doc.sections[-1]
    return int(Emu(secao.page_width - secao.left_margin - secao.right_margin).twips)


def _texto(valor: Any) -> str:
    if valor is None:
        return ""
    if isinstance(valor, float):
        return f"{valor:g}".replace(".", ",")
    return str(valor)


def larguras_pelo_conteudo(
    cabecalhos: Sequence[Any], linhas: Sequence[Sequence[Any]]
) -> list[float]:
    """Peso de cada coluna pelo que ela tem de escrito (o cabeçalho conta pouco: ele quebra)."""
    pesos = []
    for i, cabecalho in enumerate(cabecalhos):
        tamanhos = sorted(
            len(_texto(linha[i][0] if isinstance(linha[i], tuple) else linha[i]))
            for linha in linhas
            if i < len(linha)
        )
        tipico = tamanhos[int(0.85 * (len(tamanhos) - 1))] if tamanhos else 0
        maior_palavra = max((len(p) for p in _texto(cabecalho).split()), default=0)
        pesos.append(max(4.0, min(float(tipico), 60.0), float(maior_palavra) * 0.9))
    return pesos


def _distribuir(pesos: Sequence[float], total: int) -> list[int]:
    soma = sum(pesos) or 1.0
    minimo = max(380, int(total * 0.045))
    larguras = [max(minimo, int(total * p / soma)) for p in pesos]
    excesso = sum(larguras) - total
    while excesso > 0:
        i = max(range(len(larguras)), key=lambda k: larguras[k])
        tira = min(excesso, larguras[i] - minimo)
        if tira <= 0:
            break
        larguras[i] -= tira
        excesso -= tira
    larguras[-1] += total - sum(larguras)
    return larguras


#: A ordem dos filhos que o esquema do Word exige (fora dela o Word acusa o arquivo).
_ORDEM = {
    "w:tblPr": (
        "w:tblStyle w:tblpPr w:tblOverlap w:bidiVisual w:tblStyleRowBandSize "
        "w:tblStyleColBandSize w:tblW w:jc w:tblCellSpacing w:tblInd w:tblBorders w:shd "
        "w:tblLayout w:tblCellMar w:tblLook w:tblCaption w:tblDescription"
    ).split(),
    "w:trPr": (
        "w:cnfStyle w:divId w:gridBefore w:gridAfter w:wBefore w:wAfter w:cantSplit w:trHeight "
        "w:tblHeader w:tblCellSpacing w:jc w:hidden"
    ).split(),
    "w:tcPr": (
        "w:cnfStyle w:tcW w:gridSpan w:hMerge w:vMerge w:tcBorders w:shd w:noWrap w:tcMar "
        "w:textDirection w:tcFitText w:vAlign w:hideMark"
    ).split(),
    "w:tblCellMar": "w:top w:start w:left w:bottom w:end w:right".split(),
    "w:tblBorders": "w:top w:start w:left w:bottom w:end w:right w:insideH w:insideV".split(),
}


def _elemento(pai: Any, tag: str, **atributos: str) -> Any:
    el = pai.find(qn(tag))
    if el is None:
        el = OxmlElement(tag)
        ordem = next((v for k, v in _ORDEM.items() if pai.tag == qn(k)), None)
        if ordem and tag in ordem:
            depois = {qn(t) for t in ordem[ordem.index(tag) + 1 :]}
            seguinte = next((filho for filho in pai if filho.tag in depois), None)
            if seguinte is not None:
                seguinte.addprevious(el)
            else:
                pai.append(el)
        else:
            pai.append(el)
    for chave, valor in atributos.items():
        el.set(qn(chave), valor)
    return el


def _geometria(tabela: Any, larguras: Sequence[int]) -> None:
    tbl_pr = tabela._tbl.tblPr
    _elemento(tbl_pr, "w:tblW", **{"w:w": str(sum(larguras)), "w:type": "dxa"})
    _elemento(tbl_pr, "w:tblLayout", **{"w:type": "fixed"})
    margens = _elemento(tbl_pr, "w:tblCellMar")
    for lado, valor in (("top", "15"), ("bottom", "15"), ("left", "57"), ("right", "57")):
        _elemento(margens, f"w:{lado}", **{"w:w": valor, "w:type": "dxa"})
    grade = tabela._tbl.tblGrid
    for col, largura in zip(grade.findall(qn("w:gridCol")), larguras, strict=False):
        col.set(qn("w:w"), str(largura))
    for linha in tabela.rows:
        for celula, largura in zip(linha.cells, larguras, strict=False):
            tc_pr = celula._tc.get_or_add_tcPr()
            _elemento(tc_pr, "w:tcW", **{"w:w": str(largura), "w:type": "dxa"})


def _linha_inteira(linha: Any, *, cabecalho: bool = False) -> None:
    tr_pr = linha._tr.get_or_add_trPr()
    _elemento(tr_pr, "w:cantSplit")
    if cabecalho:
        _elemento(tr_pr, "w:tblHeader")


def _manter_com_proxima(linha: Any) -> None:
    for celula in linha.cells:
        for p in celula.paragraphs:
            p.paragraph_format.keep_with_next = True


def _sombrear(celula: Any, cor: str) -> None:
    tc_pr = celula._tc.get_or_add_tcPr()
    _elemento(tc_pr, "w:shd", **{"w:val": "clear", "w:color": "auto", "w:fill": cor})


def escrever_celula(celula: Any, valor: Any, tamanho: float, *, negrito: bool = False) -> None:
    """O valor na célula: ``(principal, detalhe)`` sai em duas linhas (o detalhe menor e cinza);
    quebras de linha viram quebras no Word."""
    p = celula.paragraphs[0]
    p.paragraph_format.space_before = Pt(0.5)
    p.paragraph_format.space_after = Pt(0.5)
    p.paragraph_format.line_spacing = 1.0
    # A marca de parágrafo com o tamanho da letra da célula: senão a linha fica com a altura da
    # fonte padrão do documento.
    r_pr = _elemento(p._p.get_or_add_pPr(), "w:rPr")
    meio_pontos = str(round(tamanho * 2))
    _elemento(r_pr, "w:sz", **{"w:val": meio_pontos})
    _elemento(r_pr, "w:szCs", **{"w:val": meio_pontos})
    principal, detalhe = (
        (valor[0], valor[1]) if isinstance(valor, tuple) and len(valor) == 2 else (valor, "")
    )
    texto = _texto(principal)
    for i, parte in enumerate(texto.split("\n")):
        if i:
            p.add_run().add_break()
        run = p.add_run(parte)
        run.font.size = Pt(tamanho)
        run.bold = negrito
    if _texto(detalhe):
        p.add_run().add_break()
        run = p.add_run(_texto(detalhe))
        run.font.size = Pt(max(tamanho - 1, 6))
        run.font.color.rgb = COR_DO_DETALHE
    if not negrito and _NUMERICO.match(texto.strip()):
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER


def inserir_paragrafo(doc: Any, antes: Any, texto: str, estilo: str = "AFB_PADRAO") -> Any:
    p = doc.add_paragraph(texto, style=estilo)
    antes.addprevious(p._p)
    return p


def inserir_tabela(
    doc: Any,
    antes: Any,
    bloco: Mapping[str, Any],
    numeracao: Numeracao | None = None,
    *,
    estilo: str = "AA Factsheet Table",
) -> None:
    cabecalhos = list(bloco.get("cabecalhos") or [])
    if not cabecalhos:
        return
    n = len(cabecalhos)
    linhas = [
        [resumir_lista(v) for v in (list(linha) + [""] * n)[:n]]
        for linha in bloco.get("linhas") or []
        if isinstance(linha, Sequence) and not isinstance(linha, (str, bytes))
    ] or [["-"] * n]
    if bloco.get("legenda"):
        legenda = str(bloco["legenda"])
        legenda = numeracao.tabela(legenda) if numeracao else legenda
        inserir_paragrafo(doc, antes, legenda, "Caption").paragraph_format.keep_with_next = True
    total = largura_util_dxa(doc)
    pedidas = bloco.get("larguras")
    pesos = (
        [float(x) for x in pedidas]
        if isinstance(pedidas, Sequence)
        and len(pedidas) == n
        and all(float(x) > 0 for x in pedidas)
        else larguras_pelo_conteudo(cabecalhos, linhas)
    )
    larguras = _distribuir(pesos, total)
    tamanho = max(FONTE_MINIMA, min(FONTE_MAXIMA, float(bloco.get("fonte") or 7.5)))
    tabela = doc.add_table(rows=1 + len(linhas), cols=n, style=estilo)
    for celula, valor in zip(tabela.rows[0].cells, cabecalhos, strict=True):
        escrever_celula(celula, valor, tamanho, negrito=True)
        _sombrear(celula, "E8EEF5")
    _linha_inteira(tabela.rows[0], cabecalho=True)
    for linha, valores in zip(tabela.rows[1:], linhas, strict=True):
        _linha_inteira(linha)
        for celula, valor in zip(linha.cells, valores, strict=True):
            escrever_celula(celula, valor, tamanho)
    _geometria(tabela, larguras)
    paginar(tabela, altura_estimada_pt(cabecalhos, linhas, larguras, tamanho))
    antes.addprevious(tabela._tbl)


def paginar(tabela: Any, altura_pt: float | None = None) -> None:
    """As regras de paginação numa tabela pronta (também nos quadros do modelo Anglo): nenhuma
    linha se parte; a que cabe numa página vai inteira; na longa, o cabeçalho segue com 4 linhas
    e as 3 últimas seguem juntas."""
    linhas = list(tabela.rows)
    for k, linha in enumerate(linhas):
        _linha_inteira(linha, cabecalho=k == 0)
    corpo = linhas[1:]
    cabe = altura_pt is not None and altura_pt <= FRACAO_DA_PAGINA_INTEIRA * ALTURA_UTIL_PT
    if len(corpo) <= LINHAS_DA_TABELA_CURTA or cabe:
        for linha in linhas[:-1]:
            _manter_com_proxima(linha)
    else:
        for linha in linhas[:5]:
            _manter_com_proxima(linha)
        for linha in corpo[-4:-1]:
            _manter_com_proxima(linha)


def resumir_lista(valor: Any, maximo: int = 24) -> Any:
    """Uma lista longa numa célula ("1, 2, 3, … 9/49") vira a contagem com o começo e o fim."""
    if not isinstance(valor, str) or valor.count(", ") < maximo:
        return valor
    itens = [i.strip() for i in valor.split(", ") if i.strip()]
    return f"{len(itens)} itens: " + ", ".join(itens[:6]) + " … " + ", ".join(itens[-2:])


def altura_estimada_pt(
    cabecalhos: Sequence[Any],
    linhas: Sequence[Sequence[Any]],
    larguras: Sequence[int],
    fonte: float,
) -> float:
    """A altura aproximada da tabela (pontos): linhas de texto de cada célula pela largura da
    coluna, a maior da linha, com o espaço entre as linhas."""
    import math

    def linhas_da_celula(valor: Any, largura: int) -> int:
        principal, detalhe = (
            (valor[0], valor[1]) if isinstance(valor, tuple) and len(valor) == 2 else (valor, "")
        )
        por_linha = max(4.0, (largura - 114) / (fonte * 20 * 0.5))
        total = 0
        for parte in [
            *_texto(principal).split("\n"),
            *([_texto(detalhe)] if _texto(detalhe) else []),
        ]:
            total += max(1, math.ceil(len(parte) / por_linha))
        return total

    altura = 0.0
    for linha in [list(cabecalhos), *linhas]:
        maior = max(
            (linhas_da_celula(v, w) for v, w in zip(linha, larguras, strict=False)), default=1
        )
        altura += maior * fonte * 1.2 + 3.5
    return altura


def _tamanho_da_figura(png: bytes, largura_cm: float, altura_max_cm: float) -> float:
    from PIL import Image

    try:
        with Image.open(BytesIO(png)) as im:
            w, h = im.size
    except OSError:
        return largura_cm
    if w <= 0 or h <= 0:
        return largura_cm
    return min(largura_cm, altura_max_cm * w / h)


def inserir_figura(
    doc: Any,
    antes: Any,
    png: bytes,
    legenda: str,
    numeracao: Numeracao | None = None,
    *,
    largura_cm: float = 15.0,
    altura_max_cm: float = 17.0,
) -> None:
    p = inserir_paragrafo(doc, antes, "")
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.keep_with_next = True
    p.add_run().add_picture(
        BytesIO(png), width=Cm(_tamanho_da_figura(png, largura_cm, altura_max_cm))
    )
    if legenda:
        texto = numeracao.figura(legenda) if numeracao else legenda
        inserir_paragrafo(doc, antes, texto, "Caption").alignment = WD_ALIGN_PARAGRAPH.CENTER


def inserir_galeria(
    doc: Any,
    antes: Any,
    figuras: Sequence[Mapping[str, Any]],
    numeracao: Numeracao | None = None,
    *,
    por_linha: int = 2,
    altura_max_cm: float = 11.5,
    manter_com_o_anterior: Any = None,
) -> None:
    """Figuras lado a lado, ``por_linha`` em cada linha, cada uma com a legenda embaixo."""
    validas = [f for f in figuras if f.get("png")]
    if not validas:
        return
    total = largura_util_dxa(doc)
    coluna = total // por_linha
    largura_cm = coluna / 567 - 0.4  # 567 twips por centímetro
    linhas = [validas[i : i + por_linha] for i in range(0, len(validas), por_linha)]
    tabela = doc.add_table(rows=len(linhas), cols=por_linha)
    bordas = _elemento(tabela._tbl.tblPr, "w:tblBorders")
    for lado in ("top", "left", "bottom", "right", "insideH", "insideV"):
        _elemento(bordas, f"w:{lado}", **{"w:val": "nil"})
    for linha, grupo in zip(tabela.rows, linhas, strict=True):
        _linha_inteira(linha)
        for celula, figura in zip(linha.cells, grupo, strict=False):
            p = celula.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.add_run().add_picture(
                BytesIO(figura["png"]),
                width=Cm(_tamanho_da_figura(figura["png"], largura_cm, altura_max_cm)),
            )
            if figura.get("legenda"):
                texto = numeracao.figura(figura["legenda"]) if numeracao else figura["legenda"]
                legenda = celula.add_paragraph(texto, style="Caption")
                legenda.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _geometria(tabela, [coluna] * por_linha)
    antes.addprevious(tabela._tbl)


def inserir_blocos(
    doc: Any,
    antes: Any,
    blocos: Sequence[Mapping[str, Any]],
    numeracao: Numeracao | None = None,
    *,
    pular_tabela: Callable[[Mapping[str, Any]], bool] = lambda _b: False,
) -> None:
    """Os blocos de uma seção do memorial (:mod:`core.memorial_blocos`) no lugar ``antes``."""
    blocos = list(blocos)
    for indice, bloco in enumerate(blocos):
        tipo = bloco.get("tipo")
        seguinte = blocos[indice + 1].get("tipo") if indice + 1 < len(blocos) else None
        # O texto que apresenta uma tabela ou figura fica na mesma página dela.
        apresenta = seguinte in {"tabela", "imagem", "galeria"}
        if tipo == "tabela":
            if not pular_tabela(bloco):
                inserir_tabela(doc, antes, bloco, numeracao)
        elif tipo == "imagem" and bloco.get("png"):
            inserir_figura(
                doc,
                antes,
                bloco["png"],
                str(bloco.get("legenda") or ""),
                numeracao,
                largura_cm=float(
                    bloco.get("largura_cm")
                    or (float(bloco["largura_mm"]) / 10 if bloco.get("largura_mm") else 15.0)
                ),
                altura_max_cm=float(bloco.get("altura_max_cm") or 17.0),
            )
        elif tipo == "galeria":
            inserir_galeria(
                doc,
                antes,
                bloco.get("figuras") or [],
                numeracao,
                por_linha=int(bloco.get("por_linha") or 2),
                altura_max_cm=float(bloco.get("altura_max_cm") or 11.5),
            )
        elif tipo in {"bullets", "passos"}:
            itens = list(bloco.get("itens", []))
            for k, item in enumerate(itens, 1):
                marcador = f"{k}." if tipo == "passos" else "•"
                p = inserir_paragrafo(doc, antes, f"{marcador}\t{item}")
                if apresenta or k < len(itens):
                    p.paragraph_format.keep_with_next = True
        elif tipo == "subtitulo":
            p = inserir_paragrafo(doc, antes, "")
            run = p.add_run(str(bloco.get("texto") or ""))
            run.bold = True
            p.paragraph_format.keep_with_next = True
        elif tipo == "destaque":
            p = inserir_paragrafo(doc, antes, "")
            if bloco.get("rotulo"):
                p.add_run(str(bloco["rotulo"]) + " ").bold = True
            p.add_run(str(bloco.get("texto") or ""))
            p.paragraph_format.keep_with_next = True
        elif bloco.get("texto"):
            texto = " ".join(filter(None, [bloco.get("rotulo"), bloco["texto"]]))
            p = inserir_paragrafo(doc, antes, texto)
            if bloco.get("manter_com_proximo") or apresenta:
                p.paragraph_format.keep_with_next = True
