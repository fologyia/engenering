"""As cargas aplicadas e as condições de apoio do modelo do Autodesk Robot.

O relatório completo do Robot traz duas tabelas que a importação dos esforços não usa:

* **Cargas** (``#``, Caso, Tipo de carga, Lista, Valores da carga): o que foi lançado em cada caso —
  peso próprio, cargas uniformes nas barras (globais ou nos eixos locais, como as do vento que o
  Robot simula), cargas em painéis (EF) e cargas térmicas;
* **Apoios** (Nome do apoio, Lista de nós, Condições de apoio): os graus de liberdade impedidos de
  cada tipo de apoio.

Com elas o memorial descreve cada carregamento e desenha as cargas nas barras, e as premissas dizem
se as bases são rotuladas ou engastadas. As duas são opcionais: sem elas o resto do memorial sai
igual. Os eixos locais da barra seguem a convenção do Robot (:func:`eixos_locais`).

Sem Streamlit.
"""

from __future__ import annotations

import math
import re
from collections.abc import Mapping, Sequence
from typing import Any

#: Componentes lidas nos valores da carga ("PY=-0,08(kN/m) PZ=0,06(kN/m) local").
_COMPONENTE = re.compile(
    r"\b(P[XYZ]|F[XYZ]|M[XYZ]|T[XYZ])\s*=\s*([-+−]?\d+(?:[.,]\d+)?(?:[eE][-+]?\d+)?)\s*"
    r"(?:\(([^)]*)\))?"
)
#: Fator de cada unidade de força do Robot para kN.
_FORCA_KN = {"kn": 1.0, "n": 0.001, "mn": 1000.0, "kgf": 0.00980665, "tf": 9.80665, "t": 9.80665}
_TIPOS_DE_BARRA = ("carga uniforme", "uniform load", "carga trapezoidal", "carga linear")
GRAUS = ("UX", "UY", "UZ", "RX", "RY", "RZ")


def _texto(valor: object) -> str:
    return str(valor).strip() if valor is not None else ""


def _numero(texto: str, decimal_virgula: bool) -> float:
    t = texto.replace("−", "-")
    if decimal_virgula:
        t = t.replace(".", "").replace(",", ".") if "," in t else t
    else:
        t = t.replace(",", "")
    return float(t)


def _fator_da_unidade(unidade: str) -> tuple[float, str]:
    """(fator para kN, unidade no programa): "kN/m" → (1, "kN/m"), "tf/m2" → (9,81, "kN/m²")."""
    u = unidade.replace(" ", "").replace("²", "2")
    if not u:
        return 1.0, ""
    if "°" in u or u.casefold() in {"c", "degc"}:
        return 1.0, "°C"
    forca, _, resto = u.partition("/")
    fator = _FORCA_KN.get(forca.casefold(), 1.0)
    resto = resto.replace("m2", "m²")
    if "*m" in forca.casefold() or "·m" in forca.casefold():
        return fator, "kN·m"
    return fator, "kN" + (f"/{resto}" if resto else "")


def ler_valores(texto: str, *, decimal_virgula: bool = True) -> tuple[dict[str, float], str, bool]:
    """(componentes, unidade, nos eixos locais) dos valores de uma carga."""
    componentes: dict[str, float] = {}
    unidade = ""
    for nome, numero, un in _COMPONENTE.findall(texto):
        try:
            valor = _numero(numero, decimal_virgula)
        except ValueError:
            continue
        fator, unidade_lida = _fator_da_unidade(un)
        componentes[nome] = valor * fator
        unidade = unidade_lida or unidade
    local = bool(re.search(r"\blocal\b", texto, re.I))
    return componentes, unidade, local


def _lista(valor: object) -> list[str]:
    from core.robot import _lista_de_barras

    try:
        return _lista_de_barras(valor)
    except ValueError:
        return [t for t in _texto(valor).split() if t.isdigit()]


def ler_cargas(linhas: Sequence[Mapping[str, Any]], *, decimal_virgula: bool = True) -> list[dict]:
    """As linhas da tabela Cargas como dicionários: caso, tipo, elementos, componentes (kN),
    unidade, se é nos eixos locais e o texto original (para o memorial)."""
    cargas = []
    for linha in linhas:
        from core.robot import _caso

        try:
            caso = _caso(linha.get("Caso"))
        except ValueError:
            continue
        tipo = _texto(linha.get("Tipo de carga")).casefold()
        valores = _texto(linha.get("Valores da carga"))
        if not tipo or not valores:
            continue
        componentes, unidade, local = ler_valores(valores, decimal_virgula=decimal_virgula)
        fator = re.search(r"Fator\s*=\s*([-+]?\d+(?:[.,]\d+)?)", valores, re.I)
        cargas.append(
            {
                "caso": caso,
                "tipo": tipo,
                "elementos": _lista(linha.get("Lista")),
                "componentes": componentes,
                "unidade": unidade,
                "local": local,
                "fator_peso_proprio": _numero(fator[1], decimal_virgula) if fator else None,
                "texto": valores,
            }
        )
    return cargas


def ler_apoios(
    linhas_nos: Sequence[Mapping[str, Any]], linhas_apoios: Sequence[Mapping[str, Any]]
) -> dict[str, Any]:
    """{"nos": {nó: nome do apoio}, "condicoes": {nome: "UX UY UZ RZ"}}."""
    nos: dict[str, str] = {}
    for linha in linhas_nos:
        nome = _texto(linha.get("Apoio"))
        try:
            no = str(int(float(_texto(linha.get("Nó")).replace(",", "."))))
        except ValueError:
            continue
        if nome and nome.casefold() not in {"none", "nenhum"}:
            nos[no] = nome
    condicoes: dict[str, str] = {}
    for linha in linhas_apoios:
        nome = _texto(linha.get("Nome do apoio"))
        if nome:
            condicoes[nome] = _texto(linha.get("Condições de apoio"))
    return {"nos": nos, "condicoes": condicoes}


def graus_impedidos(condicao: str) -> set[str]:
    """Os graus de liberdade impedidos: "UX UY UZ RZ" → {UX, UY, UZ, RZ}."""
    return {g for g in GRAUS if re.search(rf"\b{g}\b", condicao.upper())}


def vinculo(condicao: str) -> str:
    """ "engastado", "rotulado" ou a descrição dos graus impedidos."""
    impedidos = graus_impedidos(condicao)
    if not impedidos:
        return ""
    if {"UX", "UY", "UZ", "RX", "RY"} <= impedidos:
        return "engastado"
    if {"UX", "UY", "UZ"} <= impedidos and not impedidos & {"RX", "RY"}:
        return "rotulado"
    return "com " + ", ".join(g for g in GRAUS if g in impedidos) + " impedidos"


def vinculos_dos_nos(modelo: Mapping[str, Any]) -> dict[str, str]:
    """{nó: vínculo} dos nós apoiados, pelo nome do apoio e as condições dele."""
    apoios = modelo.get("apoios_robot") or {}
    condicoes = apoios.get("condicoes") or {}
    saida = {}
    for no, nome in (apoios.get("nos") or {}).items():
        saida[str(no)] = vinculo(condicoes.get(nome, "")) if nome in condicoes else ""
    return saida


# ---------------------------------------------------------------------------------------------
# Eixos locais da barra (convenção do Robot)
# ---------------------------------------------------------------------------------------------
def _sub(a: Sequence[float], b: Sequence[float]) -> tuple[float, float, float]:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _cross(a: Sequence[float], b: Sequence[float]) -> tuple[float, float, float]:
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _unit(a: Sequence[float]) -> tuple[float, float, float]:
    n = math.sqrt(sum(v * v for v in a)) or 1.0
    return (a[0] / n, a[1] / n, a[2] / n)


def eixos_locais(
    inicio: Sequence[float], fim: Sequence[float], gama_graus: float | None = None
) -> tuple[tuple[float, float, float], ...]:
    """(x, y, z) locais da barra no Robot: x do nó 1 para o nó 2; numa barra que não é vertical,
    z no plano vertical que contém x (para cima) e y = z × x, horizontal; na barra vertical, y
    paralelo ao Y global. O ângulo gama gira y e z em torno de x."""
    x = _unit(_sub(fim, inicio))
    if abs(x[2]) > 0.999:
        y = (0.0, 1.0, 0.0)
        z = _unit(_cross(x, y))
    else:
        y = _unit(_cross((0.0, 0.0, 1.0), x))
        z = _unit(_cross(x, y))
    if gama_graus:
        g = math.radians(gama_graus)
        c, s = math.cos(g), math.sin(g)
        y, z = (
            (c * y[0] + s * z[0], c * y[1] + s * z[1], c * y[2] + s * z[2]),
            (-s * y[0] + c * z[0], -s * y[1] + c * z[1], -s * y[2] + c * z[2]),
        )
    return x, y, z


def vetor_global(
    carga: Mapping[str, Any],
    inicio: Sequence[float],
    fim: Sequence[float],
    gama_graus: float | None = None,
) -> tuple[float, float, float]:
    """A carga por metro (kN/m) nos eixos globais."""
    comp = carga.get("componentes") or {}
    px, py, pz = (float(comp.get(k, 0.0)) for k in ("PX", "PY", "PZ"))
    if not carga.get("local"):
        return (px, py, pz)
    ex, ey, ez = eixos_locais(inicio, fim, gama_graus)
    return (
        px * ex[0] + py * ey[0] + pz * ez[0],
        px * ex[1] + py * ey[1] + pz * ez[1],
        px * ex[2] + py * ey[2] + pz * ez[2],
    )


def cargas_nas_barras(modelo: Mapping[str, Any], caso: str) -> list[tuple[str, tuple[float, ...]]]:
    """(barra, carga global kN/m) das cargas uniformes lançadas nas barras do caso."""
    nos = modelo.get("nos") or {}
    barras = modelo.get("barras") or {}
    saida: list[tuple[str, tuple[float, ...]]] = []
    for carga in modelo.get("cargas") or []:
        if str(carga.get("caso")) != str(caso):
            continue
        if not any(t in str(carga.get("tipo")) for t in _TIPOS_DE_BARRA):
            continue
        if str(carga.get("unidade") or "kN/m") != "kN/m":
            continue
        for barra in carga.get("elementos") or []:
            ficha = barras.get(str(barra))
            if not ficha:
                continue
            a, b = (nos.get(str(n)) for n in ficha["nos"])
            if not a or not b:
                continue
            saida.append((str(barra), vetor_global(carga, a, b, ficha.get("gama"))))
    return saida
