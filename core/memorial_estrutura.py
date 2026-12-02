"""Os capítulos do memorial tirados do modelo estrutural: o do Autodesk Robot ou o do SolidWorks.

Um memorial de estrutura metálica começa pelo que o modelo é, antes das verificações: os
materiais, a geometria (dimensões, níveis, apoios, perfis, elevações, plantas e a lista das
barras), as cargas lançadas em cada caso, as combinações, os grupos de barras verificados e os
deslocamentos. Este módulo monta esses capítulos como seções do memorial (``titulo``, ``nivel`` e
``blocos``, os mesmos de :mod:`core.memorial_blocos`), com as figuras de
:mod:`core.figuras_do_modelo`. O que o modelo não traz não é inventado: o capítulo sai sem a
parte que falta.

As duas origens do modelo dão o mesmo memorial. Cada uma vira uma :class:`Fonte` (a estrutura
desenhável, a lista das barras, os casos, as cargas de cada caso, as combinações, os esforços ao
longo de uma barra e as reações nos pés) e os capítulos saem dela, iguais:

* **Robot** — o modelo gravado pela página Enviar do Robot (nós, barras, casos, combinações,
  cargas e apoios da remessa);
* **SolidWorks** — o esqueleto da macro (pontas e perfil de cada corpo), os estudos do Simulation
  importados na página Esforços do modelo (um por caso), o plano de cargas do projeto (o que foi
  lançado em cada caso e as combinações) e as Reações nas bases. As barras levam o número da viga
  do Simulation ("Viga-12(…)" → 12).

Tipos de bloco usados além dos de sempre:

* ``galeria`` — ``figuras``: lista de ``{"png", "legenda"}`` lado a lado, duas por linha;
* ``imagem`` com ``largura_cm`` e ``altura_max_cm``.

Sem Streamlit.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from types import SimpleNamespace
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


ROBOT = "Autodesk Robot Structural Analysis"
SOLIDWORKS = "SolidWorks Simulation"


@dataclass
class Fonte:
    """O modelo estrutural do memorial, qualquer que seja o programa que o calculou."""

    programa: str
    est: fm.Estrutura
    nos: int
    membros: dict[str, Any]  # o bloco da tabela "Lista de membros"
    casos: list[tuple[str, str, str, str]]  # código, legenda, carregamento, natureza
    combinacoes: list[tuple[str, str, dict[str, float]]]  # nome, estado-limite, fatores
    texto_das_combinacoes: str
    #: As seções do capítulo Carregamentos (só montadas quando pedidas: as figuras pesam).
    carregamentos: Callable[[], list[dict[str, Any]]]
    vinculo: str = ""
    graus: str = ""
    analise: str = ""
    temperatura: str = ""
    #: O nome da barra nos registros (a tabela da verificação das barras) → o número no desenho.
    numero_da_barra: Mapping[str, str] = field(default_factory=dict)
    #: (número da barra, linha da verificação) → os pontos ao longo da barra (``elemento`` = x/L,
    #: ``n``, ``v1``, ``v2``, ``m1``, ``m2``) na combinação que governa, ou ``None``.
    esforcos: Callable[[str, Mapping[str, Any]], Sequence[Any] | None] = lambda *_: None
    #: O que os índices 1 e 2 dos esforços querem dizer (o texto do diagrama).
    eixos: Callable[[fm.Barra], str] = lambda _b: fm.EIXOS_DO_ROBOT
    pontas: tuple[str, str] = ("nó inicial", "nó final")
    reacoes: Any = None  # core.reacoes_nas_bases.ReacoesNasBases
    deslocamentos: Callable[[], list[dict[str, Any]]] = list

    @property
    def legendas(self) -> dict[str, str]:
        return {codigo: legenda or codigo for codigo, legenda, _, _ in self.casos}


def _vinculo_dos_apoios(est: fm.Estrutura) -> str:
    tipos = {v for _, _, v in est.apoios if v}
    return tipos.pop() if len(tipos) == 1 else ""


def _nos_das_barras(est: fm.Estrutura) -> int:
    return len({tuple(round(c, 3) for c in p) for b in est.barras for p in (b.inicio, b.fim)})


def fonte_do_robot(modelo: Mapping[str, Any] | None) -> Fonte | None:
    """O modelo do Robot (o gravado no projeto) como :class:`Fonte`."""
    from core import reacoes_nas_bases as rb
    from core.memorial_modelo import _combinacoes_do_modelo

    if not modelo or not modelo.get("nos") or not modelo.get("barras"):
        return None
    est = fm.da_estrutura_do_robot(modelo)
    if est is None:
        return None
    vinculo, graus = _vinculo_das_bases(modelo)
    casos = [
        (codigo, c)
        for codigo, c in (modelo.get("casos") or {}).items()
        if c.get("tipo") == "Casos" and "/" not in codigo
    ]
    casos.sort(key=lambda kv: int(kv[0]) if kv[0].isdigit() else 10**9)
    analises = {str(c.get("analise") or "") for _, c in casos}
    analise = ""
    if analises and all("primeira" in a for a in analises):
        analise = "elástica de 1ª ordem"
    elif analises and all("segunda" in a for a in analises):
        analise = "elástica de 2ª ordem"
    temperatura = ""
    if any("temperat" in str(c.get("natureza") or "").casefold() for _, c in casos):
        valores = sorted(
            {
                abs(v)
                for carga in modelo.get("cargas") or []
                if "térmica" in str(carga.get("tipo"))
                for k, v in (carga.get("componentes") or {}).items()
                if k.startswith("T")
            }
        )
        temperatura = "considerada" + (f" (±{_n(valores[0], 0)} °C)" if len(valores) == 1 else "")
    try:
        reacoes = rb.montar_do_robot(modelo)
    except (ArithmeticError, KeyError, TypeError, ValueError):
        reacoes = None
    from core import robot

    dados = robot.dados_do_modelo(modelo)

    def esforcos(numero: str, verificada: Mapping[str, Any]) -> Sequence[Any] | None:
        caso = dados.casos.get(str(verificada.get("codigo") or ""))
        if caso is None or numero not in caso.membros:
            return None
        return caso.membros[numero]

    return Fonte(
        programa=ROBOT,
        est=est,
        nos=len(modelo.get("nos") or {}),
        membros=_membros(est, modelo),
        casos=[
            (codigo, c.get("legenda") or "—", c.get("nome") or "—", c.get("natureza") or "—")
            for codigo, c in casos
        ],
        combinacoes=_combinacoes_do_modelo({"modelo_robot": modelo, "origem_do_modelo": "Robot"}),
        texto_das_combinacoes=(
            "As combinações de ações seguem a ABNT NBR 8800 e a ABNT NBR 8681: as de estados-limites "
            "últimos (ELU) para a resistência das barras e das ligações, e as de serviço (ELS) para os "
            "deslocamentos. Em análise linear, os esforços de cada combinação são a soma dos casos "
            "simples multiplicados pelos coeficientes."
        ),
        carregamentos=lambda: carregamentos(modelo, est),
        vinculo=vinculo,
        graus=graus,
        analise=analise,
        temperatura=temperatura,
        numero_da_barra={b.numero: b.numero for b in est.barras},
        esforcos=esforcos,
        reacoes=reacoes,
        deslocamentos=lambda: deslocamentos(modelo, est),
    )


def _estados_da_verificacao(projeto: Mapping[str, Any]) -> list[str]:
    """Os estados-limites últimos da verificação das barras registrada (dão a numeração das
    combinações: "C11-ELU")."""
    from core import load_combinations as comb

    for registro in reversed(_registros_da_verificacao(projeto)):
        texto = str((registro.get("entradas") or {}).get("estados_limites") or "")
        estados = [e for e in comb.COMBINACOES_ULTIMAS if e in texto]
        if estados:
            return estados
    return [comb.ELU_NORMAL]


def _do_solidworks(projeto: Mapping[str, Any]) -> Fonte | None:
    from core import emendas_do_modelo as emd
    from core import esforcos_modelo as em
    from core import exportacao_cargas as ex
    from core import load_combinations as comb
    from core import plano_de_cargas as pc
    from core import reacoes_nas_bases as rb

    dados = em.esforcos_do_projeto(projeto)
    if not dados.casos:
        return None
    est = fm.da_estrutura_do_solidworks(projeto)
    if est is None or not est.barras:
        return None
    plano = pc.plano_do_projeto(projeto)
    importados = [a for a in plano.acoes if a.codigo in dados.casos]
    plano_usado = pc.PlanoDeCargas(
        acoes=tuple(importados), fator_peso_proprio=plano.fator_peso_proprio
    )
    elu = _estados_da_verificacao(projeto)
    combinacoes: list[tuple[str, str, dict[str, float]]] = []
    for estados in (elu, [e for e in comb.ESTADOS_PADRAO if e in comb.COMBINACOES_DE_SERVICO]):
        lista = pc.combinacoes(plano_usado, estados) if importados else []
        combinacoes += [
            (ex.nome_da_combinacao(c, len(lista)), c.estado_limite, dict(c.fatores)) for c in lista
        ]
    com_b2 = [
        f"{tipo.lower()}s: B₂ = {_n(p.b2)}"
        for tipo, p in dados.parametros.items()
        if abs(p.b2 - 1.0) > 1e-9
    ]
    try:
        reacoes = rb.do_projeto(projeto)
    except (ArithmeticError, KeyError, TypeError, ValueError):
        reacoes = None
    preparo: list[Any] = []

    def esforcos(numero: str, verificada: Mapping[str, Any]) -> Sequence[Any] | None:
        barra = next((b for b in est.barras if b.numero == numero), None)
        if barra is None or barra.nome not in dados.membros:
            return None
        if not preparo:
            preparo.append(em.preparar_combinacoes(dados, plano, elu))
        if preparo[0] is None:
            return None
        combinados, metodo, _ = em.combinados_do_membro(barra.nome, preparo[0])
        if metodo not in ("ponto a ponto", "pela ordem dos elementos"):
            return None
        nome = str(verificada.get("combinacao") or "")
        vetores = [v for c, _, v in combinados if c == nome]
        pontos = preparo[0].casos[0].membros.get(barra.nome, ())
        if len(vetores) != len(pontos) or len(pontos) < 2:
            return None
        posicoes = emd.posicoes_dos_pontos(pontos, barra.comprimento)
        return [
            SimpleNamespace(
                elemento=str(x / barra.comprimento), n=v[0], v1=v[1], v2=v[2], m1=v[3], m2=v[4]
            )
            for x, v in zip(posicoes, vetores, strict=True)
        ]

    def eixos(barra: fm.Barra) -> str:
        cfg = dados.membros.get(barra.nome)
        forte = "2" if cfg is None or cfg.eixo_forte == em.EIXO_M2 else "1"
        fraco = "1" if forte == "2" else "2"
        return f"direções da seção no Simulation, {forte} = eixo forte, {fraco} = eixo fraco"

    texto = (
        "As combinações de ações seguem a ABNT NBR 8800 e a ABNT NBR 8681: as de estados-limites "
        "últimos (ELU) para a resistência das barras e das ligações, e as de serviço (ELS) para os "
        "deslocamentos. Cada caso simples é um estudo estático linear do SolidWorks Simulation; os "
        "esforços de cada combinação são a soma dos casos multiplicados pelos coeficientes"
        + (
            f", com os esforços de primeira ordem amplificados pelo B₂ ({'; '.join(com_b2)})."
            if com_b2
            else "."
        )
    )
    return Fonte(
        programa=SOLIDWORKS,
        est=est,
        nos=_nos_das_barras(est),
        membros=_membros_do_solidworks(est),
        casos=[(a.codigo, a.codigo, a.nome or a.codigo, a.categoria or "—") for a in importados],
        combinacoes=combinacoes,
        texto_das_combinacoes=texto,
        carregamentos=lambda: _carregamentos_do_solidworks(projeto, est, dados, plano_usado),
        vinculo=_vinculo_dos_apoios(est),
        analise="elástica de 1ª ordem",
        temperatura="considerada"
        if any(em.e_caso_de_temperatura(a.codigo, plano) for a in importados)
        else "",
        numero_da_barra={b.nome: b.numero for b in est.barras if b.nome},
        esforcos=esforcos,
        eixos=eixos,
        pontas=("início", "fim"),
        reacoes=reacoes,
    )


def tem_modelo(projeto: Mapping[str, Any]) -> bool:
    """O projeto tem um modelo estrutural para os capítulos (o Robot ativo, ou os estudos do
    SolidWorks importados com o esqueleto da macro)."""
    from core import robot

    if robot.ativo(projeto):
        return _modelo(projeto) is not None
    esforcos = projeto.get("esforcos_do_modelo")
    geometria = projeto.get("geometria_do_modelo")
    return bool(
        isinstance(esforcos, Mapping)
        and esforcos.get("casos")
        and isinstance(geometria, Mapping)
        and geometria.get("corpos")
    )


def fonte_do_projeto(projeto: Mapping[str, Any]) -> Fonte | None:
    """O modelo do projeto como :class:`Fonte` (``None`` sem modelo)."""
    from core import robot

    if robot.ativo(projeto):
        return fonte_do_robot(_modelo(projeto))
    return _do_solidworks(projeto)


def resumo_da_geometria(fonte: Fonte) -> dict[str, Any]:
    est = fonte.est
    (x0, x1), (y0, y1), (z0, z1) = fm.limites(est)
    tipos = Counter(b.tipo or "Outra" for b in est.barras)
    vinculo, graus = fonte.vinculo, fonte.graus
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
        "nos": fonte.nos,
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
    fonte = fonte_do_projeto(projeto)
    if fonte is None:
        return {}
    g = resumo_da_geometria(fonte)
    saida = {"programa": fonte.programa}
    saida["modelo"] = "pórtico espacial" if g["espacial"] else "pórtico plano"
    if fonte.analise:
        saida["analise"] = fonte.analise
    partes = [f"{g['tipos'].get('Pilar', 0)} pilares"] if g["tipos"].get("Pilar") else []
    if g["niveis"]:
        partes.append(f"vigas em {len(g['niveis'])} níve{'l' if len(g['niveis']) == 1 else 'is'}")
    if g["tipos"].get("Contraventamento"):
        partes.append(f"{g['tipos']['Contraventamento']} barras de contraventamento")
    if partes:
        saida["sistema"] = "estrutura em " + saida["modelo"] + " com " + ", ".join(partes)
    saida["estabilidade_x"] = "contraventamento" if g["contraventada_x"] else "pórtico"
    saida["estabilidade_y"] = "contraventamento" if g["contraventada_y"] else "pórtico"
    if g["vinculo"] in ("rotulado", "engastado"):
        saida["bases"] = {"rotulado": "rotuladas", "engastado": "engastadas"}[g["vinculo"]]
    if fonte.temperatura:
        saida["temperatura"] = fonte.temperatura
    return saida


# ---------------------------------------------------------------------------------------------
# Capítulos
# ---------------------------------------------------------------------------------------------
def materiais(est: fm.Estrutura) -> list[dict[str, Any]]:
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


def _membros_do_solidworks(est: fm.Estrutura) -> dict[str, Any]:
    """A lista de membros do SolidWorks: o número da barra (a viga do Simulation), o corpo do
    esqueleto, a seção, o comprimento e o material."""
    linhas = [
        [b.numero, b.corpo or b.nome or "—", b.secao, _n(b.comprimento, 3), _aco(b.material)[0]]
        for b in est.barras
    ]
    cab = ["Barra", "Corpo no modelo", "Seção", "L (m)", "Material"]
    larg = [600, 2900, 2100, 800, 2960]
    if len(linhas) > 24 and max(len(str(l[1])) for l in linhas) <= 22:
        meio = math.ceil(len(linhas) / 2)
        esquerda, direita = linhas[:meio], linhas[meio:]
        direita += [[""] * 5] * (len(esquerda) - len(direita))
        linhas = [a + b for a, b in zip(esquerda, direita, strict=True)]
        cab = cab + cab
        larg = [480, 1400, 1300, 600, 900] * 2
    return _tabela("Lista de membros.", cab, linhas, larg, 7.0)


def estrutura(fonte: Fonte, descricao: str = "") -> list[dict]:
    est = fonte.est
    g = resumo_da_geometria(fonte)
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
                        "das barras. A seção, o material e "
                        + ("os nós" if fonte.programa == ROBOT else "o corpo do modelo")
                        + " de cada barra estão na lista de membros."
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
    secoes.append(_secao("Lista de membros", [fonte.membros]))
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


def _sentido(valor: float, direcao: str) -> str:
    """O sentido da linha do plano: o sinal do valor manda (como no lançamento no modelo); a
    vertical positiva é a da gravidade."""
    eixo = direcao.replace("−", "-").strip().lstrip("+-")[:1].upper()
    if eixo == "Z":
        return "vertical, para baixo" if valor >= 0 else "vertical, para cima"
    if eixo in ("X", "Y"):
        return ("+" if valor >= 0 else "−") + eixo
    return direcao.strip() or "—"


def _direcao_do_vento(nome: str, total: Sequence[float]) -> str:
    """ "X+", "Y−"… pela resultante horizontal do caso, ou pelo nome ("(+X)", "W90")."""
    if math.hypot(total[0], total[1]) > 1e-6:
        eixo = 0 if abs(total[0]) >= abs(total[1]) else 1
        return "XY"[eixo] + ("+" if total[eixo] > 0 else "−")
    achado = re.search(r"\(([+\-−])\s*([XY])\)", nome)
    return f"{achado[2]}{'+' if achado[1] == '+' else '−'}" if achado else ""


def _carregamentos_do_solidworks(
    projeto: Mapping[str, Any], est: fm.Estrutura, dados: Any, plano: Any
) -> list[dict[str, Any]]:
    """Um item por caso importado do SolidWorks: o que o plano de cargas mandou lançar no estudo
    do caso, nas barras do desenho (kN/m em pente, kN em seta), e a resultante."""
    from core import cena_do_modelo as cm
    from core import leitura_do_modelo as ld

    g = ld.geometria_do_projeto(projeto)
    corpos = cm._corpos(g)
    nomes = cm.Nomes.do_projeto(g, dados)
    por_corpo = {b.corpo: b for b in est.barras if b.corpo}
    secoes = []
    for acao in plano.acoes:
        estudo = dados.casos[acao.codigo].estudo if acao.codigo in dados.casos else ""
        titulo = (
            f"{acao.codigo} – {acao.nome}"
            if acao.nome and acao.nome != acao.codigo
            else acao.codigo
        )
        natureza = f"Caso {acao.codigo} · natureza: {acao.categoria}"
        blocos: list[dict[str, Any]] = [
            _paragrafo(
                natureza + (f" · estudo do SolidWorks Simulation: {estudo}." if estudo else ".")
            )
        ]
        if acao.descricao:
            blocos.append(_paragrafo(acao.descricao.strip()))
        distribuidas: dict[str, list[float]] = {}
        pontuais: dict[str, list[float]] = {}
        grupos: dict[tuple[str, str, str], list[str]] = {}
        fora: list[str] = []
        total = [0.0, 0.0, 0.0]
        for carga in acao.cargas:
            corpo = nomes.corpo_do_elemento(carga.elemento, corpos)
            vetor = cm._vetor_da_carga(carga)
            barra = por_corpo.get(corpo)
            if vetor is not None and carga.unidade == "kN/m":
                comprimento = (
                    cm._trecho_da_carga(carga, corpos[corpo])[2]
                    if corpo in corpos
                    else carga.comprimento_m
                )
                resultante = [v * comprimento * carga.quantidade for v in vetor]
            elif vetor is not None and carga.unidade == "kN":
                resultante = [v * carga.quantidade for v in vetor]
            else:
                resultante = [0.0, 0.0, 0.0]
            total = [total[k] + resultante[k] for k in range(3)]
            if barra is None or vetor is None or carga.unidade not in ("kN/m", "kN"):
                quantos = f" em {carga.quantidade} pontos" if carga.quantidade > 1 else ""
                fora.append(
                    f"Carga de {_n(abs(carga.valor))} {carga.unidade} "
                    f"({_sentido(carga.valor, carga.direcao)}) em «{carga.elemento}»{quantos}"
                    + (f" ({carga.observacao.strip()})" if carga.observacao.strip() else "")
                    + "."
                )
                continue
            if carga.unidade == "kN/m":
                soma = distribuidas.setdefault(barra.numero, [0.0, 0.0, 0.0])
                for k in range(3):
                    soma[k] += resultante[k] / max(barra.comprimento, 1e-9)
                rotulo = "Carga uniforme"
                if 0 < carga.comprimento_m < barra.comprimento - 1e-3:
                    rotulo = f"Carga uniforme num trecho de {_n(carga.comprimento_m)} m"
            else:
                soma = pontuais.setdefault(barra.numero, [0.0, 0.0, 0.0])
                for k in range(3):
                    soma[k] += resultante[k]
                rotulo = "Força concentrada"
            chave = (
                rotulo,
                f"{_n(abs(carga.valor))} {carga.unidade}",
                _sentido(carga.valor, carga.direcao),
            )
            grupos.setdefault(chave, []).append(barra.numero)
        e_vento = "vento" in (acao.categoria or "").casefold()
        peso_proprio = "peso próprio" in (acao.categoria or "").casefold()
        if peso_proprio and not acao.cargas:
            fator = plano.fator_peso_proprio
            blocos.append(
                _paragrafo(
                    "Peso próprio da estrutura metálica, lançado pelo programa de análise pela "
                    "gravidade sobre as seções das barras"
                    + (
                        f", com fator {_n(fator)} (ligações e peças não modeladas)"
                        if abs(fator - 1.0) > 1e-9
                        else ""
                    )
                    + "."
                )
            )
        if e_vento and len(distribuidas) > 6:
            blocos.append(
                _paragrafo(
                    f"Vento aplicado barra a barra: {len(distribuidas)} barras com carga uniforme. "
                    "A figura mostra a carga de cada barra nos eixos globais (kN/m)."
                )
            )
        else:
            for (rotulo, valor, direcao), numeros in grupos.items():
                barras = "na barra" if len(numeros) == 1 else "nas barras"
                blocos.append(
                    _paragrafo(f"{rotulo} de {valor} ({direcao}) {barras} {_lista(numeros)}.")
                )
        blocos += [_paragrafo(texto) for texto in fora]
        if any(abs(v) > 1e-9 for v in total):
            blocos.append(
                _paragrafo(
                    "Resultante das cargas do caso: "
                    + "; ".join(f"F{'xyz'[i]} = {_n(total[i])} kN" for i in range(3))
                    + "."
                )
            )
        if distribuidas or pontuais:
            unidades = " e ".join(u for u, tem in (("kN/m", distribuidas), ("kN", pontuais)) if tem)
            blocos += _imagem(
                fm.cargas_do_caso(
                    est,
                    [(k, tuple(v)) for k, v in distribuidas.items()],
                    vento=_direcao_do_vento(acao.nome or "", total) if e_vento else "",
                    pontuais=[(k, tuple(v)) for k, v in pontuais.items()],
                ),
                f"Modelo de cálculo – lançamento das cargas do caso {acao.codigo} "
                f"({acao.nome or acao.codigo}), cargas nas barras em {unidades}, eixos globais.",
                largura_cm=14.0,
                altura_max_cm=8.0,
            )
        if len(blocos) == 1 and not acao.cargas and not peso_proprio:
            blocos.append(_paragrafo("Caso sem cargas listadas no plano de cargas."))
        if any(bloco["tipo"] == "imagem" for bloco in blocos):
            for bloco in blocos:
                if bloco["tipo"] == "paragrafo":
                    bloco["manter_com_proximo"] = True
        secoes.append(_secao(titulo, blocos))
    return secoes


def combinacoes(fonte: Fonte) -> list[dict[str, Any]]:
    tabela_casos = _tabela(
        "Casos de carga do modelo.",
        ["Caso", "Legenda", "Carregamento", "Natureza"],
        [list(caso) for caso in fonte.casos],
        [700, 1300, 4300, 3060],
        8.0,
    )
    combs = list(fonte.combinacoes)

    def ordem(item: tuple[str, str, dict[str, float]]) -> tuple[int, str, int]:
        nome = item[0]
        familia, _, numero = nome.partition("/")
        servico = (
            1 if "ELS" in (item[1] or familia).upper() or "SERV" in (item[1] or "").upper() else 0
        )
        if not numero:
            achado = re.match(r"C(\d+)", nome)
            numero = achado[1] if achado else ""
        return (servico, familia if "/" in nome else "", int(numero) if numero.isdigit() else 0)

    combs.sort(key=ordem)
    legendas = fonte.legendas
    colunas = [codigo for codigo, *_ in fonte.casos if any(codigo in f for _, _, f in combs)]
    rotulos = [legendas.get(c, c) for c in colunas]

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
    blocos: list[dict[str, Any]] = [_paragrafo(fonte.texto_das_combinacoes), tabela_casos]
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


def grupos_de_barras(est: fm.Estrutura) -> list[dict[str, Any]]:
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


_COMBINACAO_DO_ROBOT = re.compile(r"Robot\s+(\d+/\d+)")


def _registros_da_verificacao(projeto: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    return [
        r
        for r in projeto.get("registros_tecnicos") or []
        if isinstance(r, Mapping)
        and r.get("modulo_id") == "esforcos_modelo"
        and str(r.get("titulo") or "").startswith("Verificação das barras")
    ]


def barras_verificadas(projeto: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    """Da verificação das barras registrada (a mais nova): barra (o nome na tabela) →
    aproveitamento (fração), situação, tipo, perfil, a combinação que governa e o código dela
    no Robot ("6/4"; vazio no SolidWorks)."""
    for registro in reversed(_registros_da_verificacao(projeto)):
        for tabela in (registro.get("resultados") or {}).get("tabelas_memorial") or []:
            cab = list(tabela.get("cabecalhos") or [])
            if "Barra" not in cab or "Aprov." not in cab:
                continue
            saida: dict[str, dict[str, Any]] = {}
            for linha in tabela.get("linhas") or []:
                v = dict(zip(cab, linha, strict=False))
                texto = str(v.get("Aprov.") or "").replace("%", "").replace(",", ".").strip()
                try:
                    aprov = float(texto) / 100
                except ValueError:
                    continue
                achado = _COMBINACAO_DO_ROBOT.search(str(v.get("Combinação") or ""))
                saida[str(v.get("Barra"))] = {
                    "aproveitamento": aprov,
                    "situacao": str(v.get("Situação") or ""),
                    "tipo": str(v.get("Tipo") or ""),
                    "perfil": str(v.get("Perfil") or ""),
                    "combinacao": str(v.get("Combinação") or ""),
                    "codigo": achado[1] if achado else "",
                }
            if saida:
                return saida
    return {}


def aproveitamento_das_barras(
    fonte: Fonte, verificadas: Mapping[str, Mapping[str, Any]]
) -> list[dict[str, Any]]:
    """O mapa de cores do aproveitamento, o gráfico de barras e os esforços na barra que governa
    cada grupo (pilares, vigas, contraventamentos)."""
    from core.memorial_verificacoes import _bloco_da_imagem

    est = fonte.est
    verificadas = {
        fonte.numero_da_barra[nome]: v
        for nome, v in verificadas.items()
        if nome in fonte.numero_da_barra
    }
    if not verificadas:
        return []
    blocos: list[dict[str, Any]] = []
    blocos += _imagem(
        fm.aproveitamento_3d(est, {k: v["aproveitamento"] for k, v in verificadas.items()}),
        "Aproveitamento de cada barra no modelo (escala de cores; acima de 100 %, o número).",
        largura_cm=11.0,
    )
    # O gráfico de barras do aproveitamento já sai no capítulo da verificação das barras.
    secoes = [_secao("Aproveitamento das barras", blocos)] if blocos else []
    por_numero = {b.numero: b for b in est.barras}
    diagramas = []
    eixos = ""
    for tipo in dict.fromkeys(v["tipo"] for v in verificadas.values()):
        do_tipo = [(k, v) for k, v in verificadas.items() if v["tipo"] == tipo and v["combinacao"]]
        if not do_tipo:
            continue
        numero, v = max(do_tipo, key=lambda kv: kv[1]["aproveitamento"])
        barra = por_numero.get(numero)
        pontos = fonte.esforcos(numero, v) if barra is not None else None
        if barra is None or not pontos:
            continue
        eixos = fonte.eixos(barra)
        imagem = fm.diagramas_da_barra(
            barra, pontos, v["combinacao"], eixos=eixos, pontas=fonte.pontas
        )
        if imagem is not None:
            diagramas.append(_bloco_da_imagem(imagem))
    if diagramas:
        secoes.append(
            _secao(
                "Esforços na barra que governa cada grupo",
                [
                    _paragrafo(
                        "Força normal, cortantes e momentos ao longo da barra de maior "
                        f"aproveitamento de cada grupo, na combinação que governa ({eixos})."
                    ),
                    *diagramas,
                ],
            )
        )
    return secoes


def fundacoes(fonte: Fonte) -> list[dict[str, Any]]:
    """O plano de bases (cada pé com as maiores ações) e o gráfico da força vertical de cada pé
    em cada caso (característica, sem combinar)."""
    from core import reacoes_nas_bases as rb
    from core import vento_por_barras as vpb
    from core.graficos_memorial import grafico_de_colunas
    from core.memorial_verificacoes import _bloco_da_imagem

    est = fonte.est
    r = fonte.reacoes
    if r is None or not r.acoes:
        return []
    resumo = {linha[0]: linha for linha in rb.linhas_do_resumo(r)}
    textos = {}
    for pe in r.pes:
        linha = resumo.get(pe.rotulo)
        if linha is None or pe.ponto is None:
            continue
        partes = [pe.rotulo]
        if linha[2] != "—":
            partes.append(f"C {_n(float(str(linha[2])), 1)}")
        if linha[4] != "—":
            partes.append(f"T {_n(float(str(linha[4])), 1)}")
        partes.append(f"H {_n(float(str(linha[6])), 1)} kN")
        textos[pe.rotulo] = " · ".join(partes)
    pontos = {
        pe.rotulo: vpb.para_a_planta(pe.ponto, r.eixo_vertical)
        for pe in r.pes
        if pe.ponto is not None
    }
    blocos: list[dict[str, Any]] = []
    blocos += _imagem(
        fm.planta_das_bases(est, textos, pontos),
        "Plano de bases: cada pé com a maior compressão (C), o maior arrancamento (T) e a maior "
        "força horizontal (H) entre os casos, característicos (kN).",
        largura_cm=14.0,
        altura_max_cm=12.0,
    )
    legendas = fonte.legendas
    grupos = []
    for pe in r.pes:
        itens = []
        for caso in r.casos:
            acao = r.acao(pe.rotulo, caso)
            if acao is None:
                continue
            vertical = rb.nos_eixos(acao.forca_kN, r.eixo_vertical, rb.EIXOS_FUNDACAO)[2]
            itens.append((legendas.get(caso, caso), -vertical))
        if itens:
            grupos.append((pe.rotulo, itens))
    grafico = grafico_de_colunas(
        grupos,
        titulo="Força vertical em cada pé, por caso",
        legenda=(
            "Força vertical da estrutura na fundação em cada pé e caso de carga (característica, "
            "sem combinar); positiva = compressão, negativa = arrancamento."
        ),
        unidade="N (kN)",
    )
    if grafico is not None:
        blocos.append(_bloco_da_imagem(grafico))
    return [_secao("Plano de bases e forças nos pés", blocos)] if blocos else []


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
    codigo = next(
        (k for k, c in (modelo.get("casos") or {}).items() if c.get("nome") == pior.combinacao),
        "",
    )
    figura = _imagem(
        fm.deformada(
            est,
            (modelo.get("deslocamentos") or {}).get(codigo) or {},
            modelo.get("nos") or {},
        ),
        f"Deformada da combinação de serviço que governa ({pior.combinacao}), exagerada.",
        largura_cm=11.0,
        altura_max_cm=14.0,
    )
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
                *figura,
            ],
        )
    ]


def capitulos(projeto: Mapping[str, Any]) -> dict[str, list[dict[str, Any]]]:
    """Os capítulos do modelo para o memorial (vazio sem modelo): os mesmos para o Robot e para o
    SolidWorks."""
    fonte = fonte_do_projeto(projeto)
    if fonte is None:
        return {}
    descricao = str(projeto.get("descricao") or "").strip()
    return {
        "materiais": materiais(fonte.est),
        "estrutura": estrutura(fonte, descricao),
        "cargas": fonte.carregamentos(),
        "combinacoes": combinacoes(fonte),
        "grupos": grupos_de_barras(fonte.est)
        + aproveitamento_das_barras(fonte, barras_verificadas(projeto)),
        "deslocamentos": fonte.deslocamentos(),
        "fundacoes": fundacoes(fonte),
    }
