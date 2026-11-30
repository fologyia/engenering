"""Os capítulos do memorial tirados do modelo estrutural do Autodesk Robot.

Um memorial de estrutura metálica começa pelo que o modelo é, antes das verificações: os
materiais, a geometria (dimensões, níveis, apoios, perfis, elevações, plantas e a lista das
barras), as cargas lançadas em cada caso, as combinações, os grupos de barras verificados e os
deslocamentos. Este módulo monta esses capítulos como seções do memorial (``titulo``, ``nivel`` e
``blocos``, os mesmos de :mod:`core.memorial_blocos`), com as figuras de
:mod:`core.figuras_do_modelo`. O que o modelo não traz não é inventado: o capítulo sai sem a
parte que falta.

Tipos de bloco usados além dos de sempre:

* ``galeria`` — ``figuras``: lista de ``{"png", "legenda"}`` lado a lado, duas por linha;
* ``imagem`` com ``largura_cm`` e ``altura_max_cm``.

Sem Streamlit.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Mapping, Sequence
from typing import Any

from core import figuras_do_modelo as fm

VAZIO = "[a preencher]"


def _n(valor: float, casas: int = 2) -> str:
    return fm.n(valor, casas)


def _lista(ids: Sequence[str]) -> str:
    from core.memorial_modelo import _lista_compacta

    return _lista_compacta([str(i) for i in ids])


def _secao(titulo: str, blocos: list[dict[str, Any]], nivel: int = 2) -> dict[str, Any]:
    return {"titulo": titulo, "nivel": nivel, "blocos": blocos}


def _tabela(
    legenda: str,
    cabecalhos: Sequence[str],
    linhas: Sequence[Sequence[Any]],
    larguras: Sequence[int] | None = None,
    fonte: float = 7.5,
) -> dict[str, Any]:
    bloco: dict[str, Any] = {
        "tipo": "tabela",
        "legenda": legenda,
        "cabecalhos": list(cabecalhos),
        "linhas": [list(l) for l in linhas],
        "fonte": fonte,
    }
    if larguras:
        bloco["larguras"] = list(larguras)
    return bloco


def _imagem(
    png: bytes | None, legenda: str, *, largura_cm: float = 15.0, altura_max_cm: float = 17.0
):
    if not png:
        return []
    return [
        {
            "tipo": "imagem",
            "png": png,
            "legenda": legenda,
            "largura_cm": largura_cm,
            "altura_max_cm": altura_max_cm,
        }
    ]


def _paragrafo(texto: str) -> dict[str, Any]:
    return {"tipo": "paragrafo", "texto": texto}


# ---------------------------------------------------------------------------------------------
# Dados do modelo
# ---------------------------------------------------------------------------------------------
def _modelo(projeto: Mapping[str, Any]) -> Mapping[str, Any] | None:
    from core import robot

    if not robot.ativo(projeto):
        return None
    modelo = robot.modelo_do_projeto(projeto)
    return modelo if modelo.get("nos") and modelo.get("barras") else None


def _familia(perfil: str, secao: str) -> str:
    nome = (perfil or secao).strip().upper()
    if nome.startswith("2L"):
        return 'Cantoneiras duplas "2L"'
    if nome.startswith("L"):
        return 'Cantoneiras "L" laminadas'
    for prefixo, rotulo in (
        ("W", 'Perfis "W" laminados'),
        ("HP", 'Perfis "HP" laminados'),
        ("U", 'Perfis "U" laminados'),
        ("C", 'Perfis "U" laminados'),
        ("I", 'Perfis "I" laminados'),
        ("TB", "Tubos"),
        ("TC", "Tubos circulares"),
    ):
        if nome.startswith(prefixo):
            return rotulo
    return "Outros perfis"


def _aco(material: str) -> tuple[str, str, str]:
    """(nome no programa, f_y, f_u) do aço do Robot."""
    from core import robot
    from core.contraventamento_barras import ACOS

    nome = robot.aco_do_robot(material)
    fy, fu = ACOS.get(nome, (None, None))
    return nome, (str(fy) if fy else "—"), (str(fu) if fu else "—")


def _vinculo_das_bases(modelo: Mapping[str, Any]) -> tuple[str, str]:
    """(vínculo, graus impedidos) das bases, quando todas iguais."""
    from core import robot_cargas as rc

    vinculos = rc.vinculos_dos_nos(modelo)
    apoios = modelo.get("apoios_robot") or {}
    condicoes = {
        apoios.get("condicoes", {}).get(nome, "") for nome in (apoios.get("nos") or {}).values()
    }
    tipos = {v for v in vinculos.values() if v}
    if len(tipos) == 1:
        return tipos.pop(), (condicoes.pop() if len(condicoes) == 1 else "")
    return "", ""


def resumo_da_geometria(modelo: Mapping[str, Any], est: fm.Estrutura) -> dict[str, Any]:
    (x0, x1), (y0, y1), (z0, z1) = fm.limites(est)
    tipos = Counter(b.tipo or "Outra" for b in est.barras)
    vinculo, graus = _vinculo_das_bases(modelo)
    inclinadas = [
        b
        for b in est.barras
        if fm._vertical(b) and math.hypot(b.fim[0] - b.inicio[0], b.fim[1] - b.inicio[1]) > 0.05
    ]
    planos_x = any(abs(b.fim[1] - b.inicio[1]) <= fm.TOLERANCIA_M for b in inclinadas)
    planos_y = any(abs(b.fim[0] - b.inicio[0]) <= fm.TOLERANCIA_M for b in inclinadas)
    return {
        "dx": x1 - x0,
        "dy": y1 - y0,
        "h": z1 - z0,
        "niveis": [z - z0 for z in fm.niveis(est)],
        "apoios": len(est.apoios),
        "vinculo": vinculo,
        "graus": graus,
        "nos": len(modelo.get("nos") or {}),
        "barras": len(est.barras),
        "secoes": est.secoes,
        "tipos": tipos,
        "contraventada_x": planos_x,
        "contraventada_y": planos_y,
        "espacial": (x1 - x0) > 0.05 and (y1 - y0) > 0.05,
    }


def premissas_do_modelo(projeto: Mapping[str, Any]) -> dict[str, str]:
    """O que as premissas do memorial podem dizer pelo modelo: programa, tipo de modelo, análise,
    sistema estrutural, vínculos e temperatura. Chave ausente = o modelo não diz."""
    modelo = _modelo(projeto)
    if modelo is None:
        return {}
    est = fm.da_estrutura_do_robot(modelo)
    if est is None:
        return {}
    g = resumo_da_geometria(modelo, est)
    saida = {"programa": "Autodesk Robot Structural Analysis"}
    saida["modelo"] = "pórtico espacial" if g["espacial"] else "pórtico plano"
    analises = {
        str(c.get("analise") or "")
        for c in (modelo.get("casos") or {}).values()
        if c.get("tipo") == "Casos"
    }
    if analises and all("primeira" in a for a in analises):
        saida["analise"] = "elástica de 1ª ordem"
    elif analises and all("segunda" in a for a in analises):
        saida["analise"] = "elástica de 2ª ordem"
    partes = [f"{g['tipos'].get('Pilar', 0)} pilares"] if g["tipos"].get("Pilar") else []
    if g["niveis"]:
        partes.append(f"vigas em {len(g['niveis'])} níveis")
    if g["tipos"].get("Contraventamento"):
        partes.append(f"{g['tipos']['Contraventamento']} barras de contraventamento")
    if partes:
        saida["sistema"] = "estrutura em " + saida["modelo"] + " com " + ", ".join(partes)
    saida["estabilidade_x"] = "contraventamento" if g["contraventada_x"] else "pórtico"
    saida["estabilidade_y"] = "contraventamento" if g["contraventada_y"] else "pórtico"
    if g["vinculo"] in ("rotulado", "engastado"):
        saida["bases"] = {"rotulado": "rotuladas", "engastado": "engastadas"}[g["vinculo"]]
    temperaturas = [
        c
        for c in (modelo.get("casos") or {}).values()
        if c.get("tipo") == "Casos" and "temperat" in str(c.get("natureza") or "").casefold()
    ]
    if temperaturas:
        valores = sorted(
            {
                abs(v)
                for carga in modelo.get("cargas") or []
                if "térmica" in str(carga.get("tipo"))
                for k, v in (carga.get("componentes") or {}).items()
                if k.startswith("T")
            }
        )
        saida["temperatura"] = "considerada" + (
            f" (±{_n(valores[0], 0)} °C)" if len(valores) == 1 else ""
        )
    return saida


# ---------------------------------------------------------------------------------------------
# Capítulos
# ---------------------------------------------------------------------------------------------
def materiais(modelo: Mapping[str, Any], est: fm.Estrutura) -> list[dict[str, Any]]:
    grupos: dict[tuple[str, str], list[str]] = {}
    for b in est.barras:
        grupos.setdefault((_familia(b.perfil, b.secao), b.material), []).append(b.secao)
    linhas = []
    for (familia, material), secoes in grupos.items():
        nome, fy, fu = _aco(material)
        linhas.append([familia, ", ".join(dict.fromkeys(secoes)), nome, fy, fu])
    return [
        _secao(
            "",
            [
                _paragrafo("Materiais das barras do modelo de cálculo:"),
                _tabela(
                    "Materiais dos perfis.",
                    ["Elemento", "Seções", "Material", "f_y (MPa)", "f_u (MPa)"],
                    linhas,
                    [2600, 3000, 2200, 800, 760],
                    8.0,
                ),
                _paragrafo(
                    "Chapas, eletrodos, parafusos e chumbadores: conforme os capítulos das "
                    "ligações e das bases."
                ),
            ],
            nivel=0,
        )
    ]


def _propriedades(est: fm.Estrutura) -> list[list[str]]:
    from core import cantoneiras as ct
    from core import section_catalog as sc

    linhas = []
    for secao in est.secoes:
        barra = next(b for b in est.barras if b.secao == secao)
        material = _aco(barra.material)[0]
        perfil = barra.perfil
        try:
            p = sc.obter_perfil(perfil) if perfil else None
        except (KeyError, ValueError):
            p = None
        if p is not None:
            linhas.append(
                [
                    secao,
                    material,
                    _n(p.area_mm2 / 100, 2),
                    _n(p.altura_mm, 1),
                    _n(p.largura_mm, 1),
                    _n(p.ix_mm4 / 1e4, 1),
                    _n(p.iy_mm4 / 1e4, 1),
                    _n(p.j_mm4 / 1e4, 2),
                    _n(p.zx_mm3 / 1e3, 1),
                    _n(p.massa_kg_m, 1),
                ]
            )
            continue
        try:
            c = ct.obter_cantoneira(perfil) if perfil else None
        except (KeyError, ValueError):
            c = None
        if c is not None:
            linhas.append(
                [
                    secao,
                    material,
                    _n(c.area_mm2 / 100, 2),
                    _n(c.b_mm, 1),
                    _n(c.b_mm, 1),
                    _n(c.i_x_mm4 / 1e4, 1),
                    _n(c.i_x_mm4 / 1e4, 1),
                    _n(c.j_mm4 / 1e4, 2),
                    "—",
                    _n(c.massa_tabelada_kg_m, 1),
                ]
            )
        else:
            linhas.append([secao, material, *["—"] * 8])
    return linhas


def _membros(est: fm.Estrutura, modelo: Mapping[str, Any]) -> dict[str, Any]:
    fichas = modelo.get("barras") or {}
    linhas = [
        [
            b.numero,
            str(fichas[b.numero]["nos"][0]),
            str(fichas[b.numero]["nos"][1]),
            b.secao,
            _n(b.comprimento, 3),
            _aco(b.material)[0],
        ]
        for b in est.barras
        if b.numero in fichas
    ]
    cab = ["Barra", "Nó 1", "Nó 2", "Seção", "L (m)", "Material"]
    larg = [520, 430, 430, 1180, 600, 1520]
    if len(linhas) > 24:
        # Duas listas lado a lado: a página inteira trabalha, como nas listas de membros à mão.
        meio = math.ceil(len(linhas) / 2)
        esquerda, direita = linhas[:meio], linhas[meio:]
        direita += [[""] * 6] * (len(esquerda) - len(direita))
        linhas = [a + b for a, b in zip(esquerda, direita, strict=True)]
        cab = cab + cab
        larg = larg + larg
    return _tabela("Lista de membros.", cab, linhas, larg, 7.0)


def estrutura(modelo: Mapping[str, Any], est: fm.Estrutura, descricao: str = "") -> list[dict]:
    g = resumo_da_geometria(modelo, est)
    itens = [
        f"Dimensões em planta = {_n(g['dx'])} m × {_n(g['dy'])} m; altura total = {_n(g['h'])} m;",
    ]
    if g["niveis"]:
        itens.append(
            "Níveis de piso e plataforma: "
            + "; ".join(f"El. {_n(z)}" for z in g["niveis"])
            + " m (em relação às bases);"
        )
    if g["apoios"]:
        vinculo = {"rotulado": "rotulada", "engastado": "engastada"}.get(g["vinculo"], "")
        itens.append(
            f"{g['apoios']} apoios (bases)"
            + (f" com vinculação {vinculo}" if vinculo else "")
            + (f" — graus de liberdade impedidos: {g['graus']}" if g["graus"] else "")
            + ";"
        )
    itens.append(
        f"Modelo de cálculo com {g['nos']} nós e {g['barras']} barras, perfis: "
        + ", ".join(g["secoes"])
        + ";"
    )
    composicao = [
        f"{n} {t.lower()}{'s' if n > 1 and not t.endswith('s') else ''}"
        for t, n in g["tipos"].items()
    ]
    if composicao:
        itens.append("Barras do modelo: " + ", ".join(composicao) + ".")
    blocos: list[dict[str, Any]] = []
    if descricao:
        blocos.append(_paragrafo(descricao))
    blocos += [_paragrafo("A estrutura possui as seguintes características:")]
    blocos.append({"tipo": "bullets", "itens": itens})
    blocos += _imagem(fm.modelo_3d(est), "Modelo de cálculo.", largura_cm=11.0)
    secoes = [_secao("", blocos, nivel=0)]
    secoes.append(
        _secao(
            "Seção das barras",
            _imagem(
                fm.secoes(est),
                "Modelo de cálculo – identificação das seções das barras.",
                largura_cm=11.0,
            ),
        )
    )
    secoes.append(
        _secao(
            "Propriedades das seções",
            [
                _tabela(
                    "Propriedades das seções (x = eixo de maior inércia).",
                    [
                        "Seção",
                        "Material",
                        "A (cm²)",
                        "d (mm)",
                        "b_f (mm)",
                        "I_x (cm⁴)",
                        "I_y (cm⁴)",
                        "J (cm⁴)",
                        "Z_x (cm³)",
                        "Peso (kg/m)",
                    ],
                    _propriedades(est),
                    [1300, 1500, 800, 800, 800, 900, 900, 800, 800, 760],
                    7.5,
                )
            ],
        )
    )
    figuras = []
    for eixo, nome in ((1, "Fila Y"), (0, "Eixo X")):
        for valor in fm.planos_de_elevacao(est, eixo):
            png = fm.elevacao(est, eixo, valor)
            if png:
                figuras.append(
                    {
                        "png": png,
                        "legenda": f"Elevação – {nome} = {_n(valor)} m – numeração das barras.",
                    }
                )
    if figuras:
        secoes.append(
            _secao(
                "Elevações – filas e eixos",
                [
                    _paragrafo(
                        "Elevações das filas (planos XZ) e dos eixos (planos YZ) com a numeração "
                        "das barras. A seção, o material e os nós de cada barra estão na lista de "
                        "membros."
                    ),
                    {"tipo": "galeria", "figuras": figuras[:12], "altura_max_cm": 19.0},
                ],
            )
        )
    (_, _), (_, _), (z0, _) = fm.limites(est)
    plantas = []
    for cota in fm.niveis(est):
        png = fm.planta(est, cota)
        if png:
            plantas.append(
                {"png": png, "legenda": f"Planta – El. {_n(cota - z0)} m – numeração das barras."}
            )
    if plantas:
        secoes.append(
            _secao(
                "Plantas por nível",
                [
                    {
                        "tipo": "galeria",
                        "figuras": plantas[:12],
                        "por_linha": 3,
                        "altura_max_cm": 7.0,
                    }
                ],
            )
        )
    secoes.append(_secao("Lista de membros", [_membros(est, modelo)]))
    return secoes


_VENTO = re.compile(r"vento\s*([XY])\s*([+\-−])", re.I)


def _descricao_da_carga(carga: Mapping[str, Any], modelo: Mapping[str, Any]) -> str:
    tipo = str(carga.get("tipo") or "")
    elementos = [str(e) for e in carga.get("elementos") or []]
    barras = set((modelo.get("barras") or {}).keys())
    em_barras = [e for e in elementos if e in barras]
    alvo = (
        f"nas barras {_lista(em_barras)}"
        if em_barras and len(em_barras) == len(elementos)
        else f"nos elementos {_lista(elementos)}"
    )
    comp = carga.get("componentes") or {}
    unidade = str(carga.get("unidade") or "")
    valores = " e ".join(f"{k} = {_n(v)} {unidade}".strip() for k, v in comp.items())
    if "peso" in tipo:
        fator = carga.get("fator_peso_proprio")
        return (
            "Peso próprio da estrutura metálica, lançado pelo programa a partir das seções das "
            f"barras, {alvo}" + (f", com fator {_n(fator)}" if fator else "") + "."
        )
    if "térmica" in tipo:
        return f"Variação uniforme de temperatura {valores} {alvo}."
    if "(ef)" in tipo:
        return f"Carga de superfície {valores} {alvo} (painéis)" + (
            ", nos eixos locais." if carga.get("local") else "."
        )
    rotulo = tipo[:1].upper() + tipo[1:] if tipo.startswith("carga") else f"Carga {tipo}"
    return f"{rotulo} {valores} {alvo}" + (
        " (eixos locais da barra)." if carga.get("local") else "."
    )


def carregamentos(modelo: Mapping[str, Any], est: fm.Estrutura) -> list[dict[str, Any]]:
    from core import robot_cargas as rc

    casos = [
        (codigo, c)
        for codigo, c in (modelo.get("casos") or {}).items()
        if c.get("tipo") == "Casos" and "/" not in codigo
    ]
    cargas = modelo.get("cargas") or []
    secoes = []
    for codigo, caso in sorted(casos, key=lambda kv: int(kv[0]) if kv[0].isdigit() else 10**9):
        legenda = str(caso.get("legenda") or "").strip()
        nome = str(caso.get("nome") or codigo).strip()
        titulo = f"{legenda} – {nome}" if legenda and legenda != nome else nome
        do_caso = [c for c in cargas if str(c.get("caso")) == codigo]
        blocos: list[dict[str, Any]] = []
        natureza = str(caso.get("natureza") or "").strip()
        if natureza:
            blocos.append(_paragrafo(f"Caso {codigo} · natureza: {natureza}."))
        nas_barras = rc.cargas_nas_barras(modelo, codigo)
        vento = _VENTO.search(nome)
        locais = [c for c in do_caso if c.get("local") and "uniforme" in str(c.get("tipo"))]
        if vento and len(locais) > 6:
            outras = [c for c in do_caso if c not in locais]
            blocos.append(
                _paragrafo(
                    f"Vento simulado pelo programa de cálculo: {len(locais)} cargas uniformes nos "
                    "eixos locais das barras. A figura mostra a carga de cada barra levada aos "
                    "eixos globais (kN/m)."
                )
            )
            blocos += [_paragrafo(_descricao_da_carga(c, modelo)) for c in outras]
        else:
            blocos += [_paragrafo(_descricao_da_carga(c, modelo)) for c in do_caso]
        if nas_barras:
            barras = {b.numero: b for b in est.barras}
            total = [
                math.fsum(v[i] * barras[b].comprimento for b, v in nas_barras if b in barras)
                for i in range(3)
            ]
            blocos.append(
                _paragrafo(
                    "Resultante das cargas nas barras: "
                    + "; ".join(f"F{'xyz'[i]} = {_n(total[i])} kN" for i in range(3))
                    + "."
                )
            )
            direcao = ""
            if vento:
                direcao = vento[1].upper() + ("+" if vento[2] == "+" else "−")
            rotulo = f"Modelo de cálculo – lançamento das cargas do caso {legenda or codigo}"
            blocos += _imagem(
                fm.cargas_do_caso(est, nas_barras, vento=direcao),
                f"{rotulo} ({nome}), carga nas barras em kN/m, eixos globais.",
                largura_cm=14.0,
                altura_max_cm=8.0,
            )
        if not do_caso:
            blocos.append(
                _paragrafo("Caso sem cargas listadas na remessa do Robot (tabela de cargas).")
            )
        # O texto do caso segue com a figura: título, descrição e desenho na mesma página.
        if any(bloco["tipo"] == "imagem" for bloco in blocos):
            for bloco in blocos:
                if bloco["tipo"] == "paragrafo":
                    bloco["manter_com_proximo"] = True
        secoes.append(_secao(titulo, blocos))
    return secoes


def combinacoes(modelo: Mapping[str, Any]) -> list[dict[str, Any]]:
    from core.memorial_modelo import _combinacoes_do_modelo

    casos = [
        (codigo, c)
        for codigo, c in (modelo.get("casos") or {}).items()
        if c.get("tipo") == "Casos" and "/" not in codigo
    ]
    casos.sort(key=lambda kv: int(kv[0]) if kv[0].isdigit() else 10**9)
    tabela_casos = _tabela(
        "Casos de carga do modelo.",
        ["Caso", "Legenda", "Carregamento", "Natureza"],
        [
            [codigo, c.get("legenda") or "—", c.get("nome") or "—", c.get("natureza") or "—"]
            for codigo, c in casos
        ],
        [700, 1300, 4300, 3060],
        8.0,
    )
    projeto = {"modelo_robot": modelo, "origem_do_modelo": "Robot"}
    combs = _combinacoes_do_modelo(projeto)

    def ordem(item: tuple[str, str, dict[str, float]]) -> tuple[int, str, int]:
        nome = item[0]
        familia, _, numero = nome.partition("/")
        servico = (
            1 if "ELS" in (item[1] or familia).upper() or "SERV" in (item[1] or "").upper() else 0
        )
        return (servico, familia, int(numero) if numero.isdigit() else 0)

    combs.sort(key=ordem)
    colunas = [codigo for codigo, _ in casos if any(codigo in f for _, _, f in combs)]
    rotulos = [str(modelo["casos"][c].get("legenda") or c) for c in colunas]

    def tipo(nome: str, estado: str) -> str:
        texto = (estado or nome).upper()
        return "ELS" if "ELS" in texto or "SERV" in texto else "ELU"

    linhas = [
        [
            nome,
            tipo(nome, estado),
            *[(_n(fatores[c]) if c in fatores and fatores[c] else "") for c in colunas],
        ]
        for nome, estado, fatores in combs
    ]
    blocos: list[dict[str, Any]] = [
        _paragrafo(
            "As combinações de ações seguem a ABNT NBR 8800 e a ABNT NBR 8681: as de estados-limites "
            "últimos (ELU) para a resistência das barras e das ligações, e as de serviço (ELS) para os "
            "deslocamentos. Em análise linear, os esforços de cada combinação são a soma dos casos "
            "simples multiplicados pelos coeficientes."
        ),
        tabela_casos,
    ]
    if linhas:
        n_col = len(colunas)
        resto = 9360 - 1300 - 800
        larg = [1300, 800, *([resto // max(n_col, 1)] * n_col)]
        larg[-1] += 9360 - sum(larg)
        blocos.append(
            _tabela(
                f"Combinações e coeficientes de cada caso ({len(linhas)} combinações).",
                ["Comb.", "Tipo", *rotulos],
                linhas,
                larg,
                7.0,
            )
        )
    return [_secao("", blocos, nivel=0)]


def grupos_de_barras(modelo: Mapping[str, Any], est: fm.Estrutura) -> list[dict[str, Any]]:
    """A figura de cada grupo de barras verificado (pilares, vigas, contraventamentos)."""
    grupos: dict[str, list[str]] = {}
    for b in est.barras:
        grupos.setdefault(b.tipo or "Outras barras", []).append(b.numero)
    plural = {"Pilar": "Pilares", "Viga": "Vigas", "Contraventamento": "Contraventamentos"}
    figuras = []
    for tipo, numeros in grupos.items():
        png = fm.grupo(est, numeros)
        if png:
            figuras.append(
                {
                    "png": png,
                    "legenda": f"{plural.get(tipo, tipo)} – identificação das barras "
                    f"({_lista(numeros)}).",
                }
            )
    if not figuras:
        return []
    return [
        _secao(
            "Identificação das barras por grupo",
            [
                _paragrafo(
                    "As barras verificadas, por grupo, com a numeração do modelo de cálculo. A "
                    "tabela de cada barra traz a combinação e o ponto que governam."
                ),
                {"tipo": "galeria", "figuras": figuras},
            ],
        )
    ]


def deslocamentos(modelo: Mapping[str, Any], est: fm.Estrutura) -> list[dict[str, Any]]:
    """Deslocamento horizontal no topo de cada pilar nas combinações de serviço, contra o limite
    do critério Anglo (Tabela 4, colunas ao nível das plataformas, com vento)."""
    from core import criterio_anglo as ca
    from core import robot_deslocamentos as rdl

    familias = rdl.familias_de_servico(modelo)
    servico = [f for f, nome in familias.items() if "ELS" in str(nome).upper()]
    if not servico:
        return []
    limite = ca.LIMITE_DO_TOPO_POR_TIPO[ca.TIPO_PLATAFORMA]
    pilares = [b for b in est.barras if b.tipo == "Pilar"]
    topos: dict[tuple[float, float], tuple[float, str]] = {}
    fichas = modelo.get("barras") or {}
    for b in pilares:
        for ponto, no in zip((b.inicio, b.fim), fichas[b.numero]["nos"], strict=True):
            chave = (round(ponto[0], 2), round(ponto[1], 2))
            if chave not in topos or ponto[2] > topos[chave][0]:
                topos[chave] = (ponto[2], str(no))
    nos_do_topo = {no for _, no in topos.values()}
    linhas = []
    for familia in servico:
        for linha in rdl.horizontais(modelo, familia, limite):
            if linha.elemento.removeprefix("Nó ") in nos_do_topo:
                linhas.append(linha)
    if not linhas:
        return []
    por_no: dict[str, Any] = {}
    for linha in linhas:
        if linha.elemento not in por_no or linha.razao > por_no[linha.elemento].razao:
            por_no[linha.elemento] = linha
    escolhidas = sorted(por_no.values(), key=lambda r: r.elemento)
    pior = max(escolhidas, key=lambda r: r.razao)
    situacao = "atende" if pior.status == rdl.OK else "não atende"
    return [
        _secao(
            "Deslocamentos horizontais no topo dos pilares",
            [
                _paragrafo(
                    "Deslocamentos horizontais no topo dos pilares nas combinações de estados-"
                    "limites de serviço, δ = √(u_x² + u_y²), contra o limite do critério de projeto "
                    f"Anglo ({limite.tabela}: {limite.descricao.lower()}, {limite.condicao}: "
                    f"{limite.texto})."
                ),
                _tabela(
                    "Deslocamentos horizontais no topo dos pilares (ELS).",
                    rdl.CABECALHOS,
                    rdl.linhas_da_tabela(escolhidas),
                    [1300, 1200, 1300, 2160, 1200, 1000, 1200],
                    8.0,
                ),
                _paragrafo(
                    f"Maior deslocamento: {_n(pior.deslocamento_mm, 1)} mm no {pior.elemento} "
                    f"({pior.combinacao}), limite {_n(pior.limite_mm, 1)} mm: {situacao}."
                ),
            ],
        )
    ]


def capitulos(projeto: Mapping[str, Any]) -> dict[str, list[dict[str, Any]]]:
    """Os capítulos do modelo para o memorial (vazio sem o modelo do Robot ativo)."""
    modelo = _modelo(projeto)
    if modelo is None:
        return {}
    est = fm.da_estrutura_do_robot(modelo)
    if est is None:
        return {}
    descricao = str(projeto.get("descricao") or "").strip()
    return {
        "materiais": materiais(modelo, est),
        "estrutura": estrutura(modelo, est, descricao),
        "cargas": carregamentos(modelo, est),
        "combinacoes": combinacoes(modelo),
        "grupos": grupos_de_barras(modelo, est),
        "deslocamentos": deslocamentos(modelo, est),
    }
