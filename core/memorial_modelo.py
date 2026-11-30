"""O modelo estrutural no memorial: de onde vieram os esforços e o que o modelo diz.

Duas peças, usadas pelo memorial Anglo e pelo relatório industrial:

* :func:`origem_dos_esforcos` — o bloco "Origem dos esforços" de cada cálculo: programa, modelo,
  revisão, elemento (barra ou nó), a combinação que governa e as tabelas usadas. Vale para o
  Autodesk Robot (gravado por ``core.robot_integracao.registrar``) e para o SolidWorks Simulation
  (gravado por :func:`com_origem_solidworks`).
* :func:`dados_do_modelo` — os quadros do modelo ativo: resumo (programa, nós, barras, perfis,
  apoios), casos simples, combinações com os fatores e os esforços nos apoios por combinação
  simultânea (a envoltória de cada pé nas combinações ELU).

Sem Streamlit.
"""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Mapping, Sequence
from typing import Any

#: Chaves de entrada que só alimentam o bloco de origem: não se repetem na lista de entradas.
CHAVES_DE_ORIGEM = frozenset(
    {
        "modelo_robot",
        "revisao_modelo_robot",
        "assinatura_remessa_robot",
        "tabelas_robot",
        "unidades_robot",
        "relatorio_robot",
        "barra_robot",
        "no_robot",
        "fonte_dos_esforcos_robot",
        "ajuste_dos_esforcos",
        "origem_combinacoes",
        "origem_solidworks",
        "casos_solidworks",
        "importacao_solidworks",
        "elemento_do_modelo",
    }
)
CABECALHOS_ORIGEM = ["Item", "Registro"]


def _n(valor: float, casas: int = 2) -> str:
    if round(valor, casas) == 0:
        valor = 0.0
    return f"{valor:.{casas}f}".replace(".", ",")


def _combinacao_que_governa(registro: Mapping[str, Any]) -> str:
    resultados = registro.get("resultados") or {}
    governa = resultados.get("combinacao_governante") if isinstance(resultados, Mapping) else None
    if governa:
        return str(governa)
    esforcos = (registro.get("fonte_robot") or {}).get("esforcos") or []
    tabelas = resultados.get("tabelas_memorial") or [] if isinstance(resultados, Mapping) else []
    linhas_esforcos = next(
        (
            t.get("linhas") or []
            for t in tabelas
            if isinstance(t, Mapping) and "Esforços simultâneos" in str(t.get("legenda"))
        ),
        [],
    )
    combinacoes = list(dict.fromkeys(str(linha[0]) for linha in linhas_esforcos if linha))
    if not combinacoes and esforcos:
        combinacoes = list(dict.fromkeys(str(e.get("combinacao")) for e in esforcos))
    if len(combinacoes) == 1:
        return combinacoes[0]
    if combinacoes:
        return f"{len(combinacoes)} combinações, todas verificadas (tabela de esforços)"
    return ""


def origem_dos_esforcos(registro: Mapping[str, Any]) -> list[list[str]]:
    """As linhas do bloco "Origem dos esforços" de um cálculo, ou vazio quando ele não usa o modelo."""
    entradas = registro.get("entradas")
    if not isinstance(entradas, Mapping):
        return []
    linhas: list[list[str]] = []
    if entradas.get("modelo_robot"):
        linhas += [
            ["Programa", "Autodesk Robot Structural Analysis"],
            [
                "Modelo",
                f"{entradas['modelo_robot']} · revisão {entradas.get('revisao_modelo_robot') or '—'}",
            ],
        ]
        if entradas.get("relatorio_robot"):
            linhas.append(["Relatório do modelo", str(entradas["relatorio_robot"])])
        elementos = []
        if entradas.get("barra_robot"):
            elementos.append(f"Barra {entradas['barra_robot']}")
        if entradas.get("no_robot") not in (None, ""):
            elementos.append(f"Nó {entradas['no_robot']}")
        linhas.append(["Elemento do modelo", " · ".join(elementos) or "Modelo inteiro"])
        combinacoes = str(entradas.get("origem_combinacoes") or "")
        if combinacoes:
            legivel = {
                "Robot": "Combinações do Robot (definição do modelo)",
                "Toolkit": "Combinadas no Toolkit pelo Plano de cargas",
            }.get(combinacoes, combinacoes)
            linhas.append(["Combinações", legivel])
        governa = _combinacao_que_governa(registro)
        if governa:
            linhas.append(["Combinação que governa", governa])
        tabelas = entradas.get("fonte_dos_esforcos_robot") or entradas.get("tabelas_robot")
        if tabelas:
            linhas.append(["Tabelas do modelo", str(tabelas)])
        if entradas.get("ajuste_dos_esforcos"):
            linhas.append(["Ajuste", str(entradas["ajuste_dos_esforcos"])])
    elif entradas.get("origem_solidworks"):
        linhas += [
            ["Programa", "SolidWorks Simulation"],
            ["Modelo", str(entradas["origem_solidworks"])],
        ]
        if entradas.get("elemento_do_modelo"):
            linhas.append(["Elemento do modelo", str(entradas["elemento_do_modelo"])])
        if entradas.get("casos_solidworks"):
            linhas.append(["Casos importados", str(entradas["casos_solidworks"])])
        if entradas.get("importacao_solidworks"):
            linhas.append(["Importação", str(entradas["importacao_solidworks"])])
        governa = _combinacao_que_governa(registro)
        if governa:
            linhas.append(["Combinação que governa", governa])
    return linhas


def bloco_de_origem(registro: Mapping[str, Any]) -> dict[str, Any] | None:
    linhas = origem_dos_esforcos(registro)
    if not linhas:
        return None
    return {
        "tipo": "tabela",
        "legenda": "Origem dos esforços.",
        "cabecalhos": CABECALHOS_ORIGEM,
        "linhas": linhas,
        "larguras": [2600, 6760],
        "fonte": 8.0,
    }


def contexto_solidworks(projeto: Mapping[str, Any]) -> dict[str, str]:
    """As entradas de origem de um cálculo feito sobre os resultados do SolidWorks."""
    from core import esforcos_modelo as em

    dados = em.de_dicionario(projeto.get("esforcos_do_modelo"))
    if not dados.casos:
        return {}
    datas = sorted({str(c.importado_em) for c in dados.casos.values() if c.importado_em})
    arquivos = sorted({str(c.arquivo) for c in dados.casos.values() if c.arquivo})
    origem = str(projeto.get("nome") or "Modelo do projeto")
    if arquivos:
        origem += f" · {len(arquivos)} arquivo(s) de resultados"
    return {
        "origem_solidworks": origem,
        "casos_solidworks": ", ".join(f"{c.codigo} ({c.estudo})" for c in dados.casos.values()),
        "importacao_solidworks": datas[-1] if datas else "",
    }


def com_origem_solidworks(
    registro: Mapping[str, Any], projeto: Mapping[str, Any], *, elemento: str = ""
) -> dict[str, Any]:
    contexto = contexto_solidworks(projeto)
    if not contexto:
        return dict(registro)
    if elemento:
        contexto["elemento_do_modelo"] = elemento
    return {**registro, "entradas": {**(registro.get("entradas") or {}), **contexto}}


# ---------------------------------------------------------------------------------------------
# Quadros do modelo ativo
# ---------------------------------------------------------------------------------------------
def _combinacoes_do_modelo(projeto: Mapping[str, Any]) -> list[tuple[str, str, dict[str, float]]]:
    """(nome, estado-limite, fatores por caso) de cada combinação do modelo ativo."""
    from core import plano_de_cargas as pc
    from core import robot

    if robot.ativo(projeto):
        modelo = robot.modelo_do_projeto(projeto)
        return [
            (c["nome"] or codigo, c.get("estado") or "", dict(c["componentes"]))
            for codigo, c in modelo["casos"].items()
            if c["tipo"] == "Combinações" and c.get("componentes")
        ]
    plano = pc.plano_do_projeto(projeto)
    if not plano.acoes:
        return []
    return [
        (c.nome or f"C{c.numero:02d}", c.estado_limite, dict(c.fatores))
        for c in pc.combinacoes(plano)
    ]


def _apoios_por_combinacao(
    projeto: Mapping[str, Any], extremos: dict[str, Any] | None = None
) -> tuple[list[list[Any]], int]:
    """Envoltória de cada pé nas combinações ELU: N máx. e mín., H máx. e M máx., com a combinação."""
    from core import load_combinations as comb
    from core import reacoes_nas_bases as rb

    try:
        reacoes = rb.do_projeto(projeto)
    except (ArithmeticError, ValueError, KeyError):
        return [], 0
    if not reacoes.acoes:
        return [], 0
    vertical = {"X": 0, "Y": 1, "Z": 2}.get(reacoes.eixo_vertical, 2)
    horizontais = [i for i in range(3) if i != vertical]
    elu = [
        (nome, fatores)
        for nome, estado, fatores in _combinacoes_do_modelo(projeto)
        if estado in comb.COMBINACOES_ULTIMAS or (not estado and nome.upper().startswith("ELU"))
    ]
    linhas = []
    for pe in reacoes.pes:
        valores = []
        for nome, fatores in elu:
            acoes = [(reacoes.acao(pe.rotulo, caso), f) for caso, f in fatores.items()]
            if not acoes or any(a is None for a, _ in acoes):
                continue
            forca = [math.fsum(f * a.forca_kN[i] for a, f in acoes) for i in range(3)]  # type: ignore[union-attr]
            momento = [math.fsum(f * a.momento_kNm[i] for a, f in acoes) for i in range(3)]  # type: ignore[union-attr]
            # Ação da estrutura na fundação: compressão é a força vertical para baixo.
            n = -forca[vertical]
            h = math.hypot(*(forca[i] for i in horizontais))
            m = math.hypot(*(momento[i] for i in horizontais))
            valores.append((nome, n, h, m, forca, momento))
        if not valores:
            continue
        n_max = max(valores, key=lambda v: v[1])
        n_min = min(valores, key=lambda v: v[1])
        h_max = max(valores, key=lambda v: v[2])
        m_max = max(valores, key=lambda v: v[3])
        rotulo = pe.rotulo + (f" ({pe.apoio})" if pe.apoio and pe.apoio not in pe.rotulo else "")
        if extremos is not None:
            for extremo, coluna in ((n_max, 4), (n_min, 5)):
                nome, n, _, _, forca, momento = extremo
                linha = [
                    rotulo,
                    nome,
                    _n(-forca[horizontais[0]]),
                    _n(-forca[horizontais[1]]),
                    "—",
                    "—",
                ]
                linha[coluna] = _n(n)
                linhas_extremos = extremos.setdefault("linhas", [])
                linhas_extremos.append(
                    [*linha, _n(-momento[horizontais[0]]), _n(-momento[horizontais[1]])]
                )
        linhas.append(
            [
                rotulo,
                (_n(n_max[1]), n_max[0]),
                (_n(n_min[1]), n_min[0]),
                (_n(h_max[2]), h_max[0]),
                (_n(m_max[3]), m_max[0]),
            ]
        )
    return linhas, len(elu)


CABECALHOS_APOIOS = [
    "Apoio",
    "N máx. (kN)",
    "N mín. (kN)",
    "H máx. (kN)",
    "M máx. (kN·m)",
]


def dados_do_modelo(projeto: Mapping[str, Any]) -> dict[str, Any] | None:
    """Os quadros do modelo ativo para o memorial, ou ``None`` sem modelo importado."""
    from core import esforcos_modelo as em
    from core import robot

    if robot.ativo(projeto):
        modelo = robot.modelo_do_projeto(projeto)
        secoes = Counter(f["secao"] for f in modelo["barras"].values())
        materiais = Counter(f["material"] for f in modelo["barras"].values())
        analises = Counter(
            c.get("analise") or "—" for c in modelo["casos"].values() if c["tipo"] == "Casos"
        )
        n_comb = Counter(
            (c.get("estado") or c["nome"].split("/")[0])
            for k, c in modelo["casos"].items()
            if c["tipo"] == "Combinações" and "/" in k
        )
        resumo = [
            ["Programa", "Autodesk Robot Structural Analysis"],
            ["Modelo", f"{modelo['nome']} · revisão {modelo['revisao']}"],
            ["Nós e barras", f"{len(modelo['nos'])} nós · {len(modelo['barras'])} barras"],
            ["Perfis", "; ".join(f"{s} ({n})" for s, n in secoes.most_common())],
            ["Materiais", "; ".join(f"{m} ({n})" for m, n in materiais.most_common())],
            [
                "Apoios",
                ", ".join(f"nó {n}" for n in modelo.get("nos_apoiados", ())) or "—",
            ],
            ["Análise", "; ".join(analises)],
            [
                "Combinações",
                "; ".join(f"{e}: {n}" for e, n in n_comb.items()) or "Calculadas no Robot",
            ],
        ]
        if modelo.get("combinacoes_por_superposicao"):
            resumo.append(
                [
                    "Esforços das combinações",
                    "Soma dos casos simples com os fatores de cada combinação (análise linear).",
                ]
            )
        if modelo.get("envoltorias_ignoradas"):
            resumo.append(["Envoltórias não usadas", ", ".join(modelo["envoltorias_ignoradas"])])
        if modelo.get("relatorio"):
            r = modelo["relatorio"]
            resumo.append(
                ["Relatório do modelo", f"{r['codigo']} · {r['titulo']} · rev. {r['revisao']}"]
            )
        quadro_casos = robot.tabela_dos_casos(modelo)
        casos = [linha for linha in quadro_casos["linhas"] if linha[4] == "Caso simples"]
        tabela_casos = {
            "legenda": "Casos de carga simples do modelo.",
            "cabecalhos": ["ID", "Legenda", "Nome", "Natureza", "Análise"],
            "linhas": [[l[0], l[1], l[2], l[3], l[6]] for l in casos],
            "larguras": [700, 1100, 3600, 2300, 1660],
            "fonte": 7.6,
        }
        tabela_comb = robot.tabela_das_combinacoes(modelo)
        programa = "Autodesk Robot"
    else:
        dados = em.de_dicionario(projeto.get("esforcos_do_modelo"))
        if not dados.casos:
            return None
        tipos = Counter(c.tipo for c in dados.membros.values())
        perfis = Counter(c.perfil for c in dados.membros.values() if c.perfil)
        resumo = [
            ["Programa", "SolidWorks Simulation"],
            ["Modelo", str(projeto.get("nome") or "—")],
            [
                "Barras",
                f"{len(dados.membros)} · " + "; ".join(f"{t} ({n})" for t, n in tipos.items()),
            ],
            ["Perfis", "; ".join(f"{p} ({n})" for p, n in perfis.most_common()) or "—"],
            ["Eixo vertical", dados.eixo_vertical],
            ["Casos importados", str(len(dados.casos))],
            ["Combinações", "Plano de cargas do projeto (Toolkit)"],
        ]
        tabela_casos = {
            "legenda": "Casos de carga importados do modelo.",
            "cabecalhos": ["Código", "Nome", "Arquivo"],
            "linhas": [[c.codigo, c.estudo, c.arquivo or "—"] for c in dados.casos.values()],
            "larguras": [1400, 3800, 4160],
            "fonte": 7.6,
        }
        combinacoes = _combinacoes_do_modelo(projeto)
        tabela_comb = (
            {
                "legenda": "Combinações do plano de cargas e seus fatores.",
                "cabecalhos": ["Combinação", "Estado-limite", "Definição"],
                "linhas": [
                    [
                        nome,
                        estado or "—",
                        " + ".join(
                            f"{f:.2f}".replace(".", ",") + f" × {k}" for k, f in fat.items()
                        ),
                    ]
                    for nome, estado, fat in combinacoes
                ],
                "larguras": [1600, 1800, 5960],
                "fonte": 7.4,
            }
            if combinacoes
            else None
        )
        programa = "SolidWorks Simulation"
    extremos: dict[str, Any] = {}
    apoios, n_elu = _apoios_por_combinacao(projeto, extremos)
    tabela_apoios = (
        {
            "legenda": f"Esforços nos apoios por combinação simultânea: envoltória das {n_elu} "
            "combinações ELU (ação da estrutura na fundação; N positivo é compressão). Abaixo de "
            "cada valor, a combinação que o produz.",
            "cabecalhos": CABECALHOS_APOIOS,
            "linhas": apoios,
            "larguras": [1300, 2015, 2015, 2015, 2015],
            "fonte": 7.4,
        }
        if apoios
        else None
    )
    return {
        "programa": programa,
        "resumo": {
            "legenda": "Modelo estrutural usado nesta emissão.",
            "cabecalhos": CABECALHOS_ORIGEM,
            "linhas": resumo,
            "larguras": [2600, 6760],
            "fonte": 8.0,
        },
        "casos": tabela_casos,
        "combinacoes": tabela_comb,
        "apoios": tabela_apoios,
        # Quadro do modelo Anglo completo: uma linha por apoio e extremo (Fz máx. e Fz mín.).
        "reacoes_extremas": extremos.get("linhas", []),
    }


def tabelas_do_modelo(projeto: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Os quadros do modelo na ordem do memorial, sem os ausentes."""
    dados = dados_do_modelo(projeto)
    if not dados:
        return []
    return [
        t for t in (dados["resumo"], dados["casos"], dados["combinacoes"], dados["apoios"]) if t
    ]


# ---------------------------------------------------------------------------------------------
# Quadros do memorial Anglo (colunas dos quadros do Word de referência)
# ---------------------------------------------------------------------------------------------
def _membros(projeto: Mapping[str, Any]) -> dict[str, Any]:
    from core import esforcos_modelo as em
    from core import robot

    if robot.ativo(projeto):
        return dict(robot.dados_do_modelo(robot.modelo_do_projeto(projeto)).membros)
    return dict(em.de_dicionario(projeto.get("esforcos_do_modelo")).membros)


def _lista_compacta(ids: Sequence[str]) -> str:
    """["1", "2", "3", "5"] → "1 a 3, 5"."""
    numeros = sorted({int(i) for i in ids if str(i).isdigit()})
    outros = sorted(i for i in ids if not str(i).isdigit())
    partes, inicio = [], None
    for k, n in enumerate(numeros):
        if inicio is None:
            inicio = n
        if k + 1 == len(numeros) or numeros[k + 1] != n + 1:
            partes.append(str(inicio) if inicio == n else f"{inicio} a {n}")
            inicio = None
    return ", ".join(partes + outros)


def _mm(valor: float | None) -> str:
    return "—" if not valor else f"{valor * 1000:.0f}"


def _ultimo_registro(
    projeto: Mapping[str, Any], modulo_id: str, prefixo: str
) -> Mapping[str, Any] | None:
    from core.technical_records import registro_superado

    candidatos = [
        r
        for r in projeto.get("registros_tecnicos", [])
        if isinstance(r, Mapping)
        and not registro_superado(r)
        and r.get("modulo_id") == modulo_id
        and str(r.get("titulo") or "").startswith(prefixo)
    ]
    return candidatos[-1] if candidatos else None


def quadros_anglo(
    projeto: Mapping[str, Any], dados: Mapping[str, Any]
) -> dict[str, list[list[Any]]]:
    """As linhas dos quadros do memorial Anglo completo tiradas do modelo ativo."""
    membros = _membros(projeto)
    grupos: dict[tuple[str, str, str], list[str]] = {}
    for barra, cfg in membros.items():
        grupos.setdefault((cfg.tipo, cfg.perfil or "—", cfg.aco or "—"), []).append(barra)
    perfis = [
        [f"{tipo} ({len(ids)})", perfil, aco, f"Barras {_lista_compacta(ids)}"]
        for (tipo, perfil, aco), ids in sorted(grupos.items())
    ]
    travas: dict[tuple[str, str, float | None, float | None], list[str]] = {}
    for barra, cfg in membros.items():
        travas.setdefault((cfg.tipo, cfg.perfil or "—", cfg.lx_m, cfg.ly_m), []).append(barra)
    travamentos = []
    for (tipo, perfil, lx, ly), ids in sorted(travas.items(), key=lambda kv: kv[0][:2]):
        elemento = f"{tipo} {perfil}: barras {_lista_compacta(ids)}"
        travamentos.append([elemento, "Forte (x)", _mm(lx), "KL informado", "—", "—"])
        travamentos.append([elemento, "Fraco (y)", _mm(ly), "KL informado", "—", "—"])
    # Robot: ID, legenda, nome, natureza, análise; SolidWorks: código, estudo, arquivo.
    casos = [
        [l[0], l[2], l[3], l[4] if len(l) > 4 else "—"]
        if len(l) >= 4
        else [l[0], l[1] if len(l) > 1 else "—", dados["programa"], l[2] if len(l) > 2 else "—"]
        for l in dados["casos"]["linhas"]
    ]
    combinacoes = (dados.get("combinacoes") or {}).get("linhas", [])
    elu = [l for l in combinacoes if "ELU" in str(l[0]).upper() or "ELU" in str(l[1]).upper()]
    els = [l for l in combinacoes if l not in elu]
    barras_modelo: list[list[Any]] = []
    registro = _ultimo_registro(projeto, "esforcos_modelo", "Verificação das barras do modelo")
    if registro:
        tabela = next(
            (
                t
                for t in (registro.get("resultados") or {}).get("tabelas_memorial", [])
                if "Barra" in t.get("cabecalhos", [])
            ),
            None,
        )
        if tabela:
            cab = tabela["cabecalhos"]
            for linha in tabela["linhas"]:
                v = dict(zip(cab, linha, strict=False))
                barras_modelo.append(
                    [
                        v.get("Barra", "—"),
                        v.get("Tipo", "—"),
                        v.get("Perfil", "—"),
                        v.get("Combinação", "—"),
                        v.get("Posição", "—"),
                        v.get("N (kN)", "—"),
                        v.get("M forte", "—"),
                        v.get("Aprov.", "—"),
                        v.get("Situação", "—"),
                    ]
                )
    return {
        "modelo": dados["resumo"]["linhas"],
        "perfis": perfis,
        "travamentos": travamentos,
        "casos": casos,
        "elu_comb": [[l[0], l[1], l[2], l[3] if len(l) > 3 else "—"] for l in elu],
        "els_comb": [
            [
                l[0],
                l[0].split("/")[0],
                l[1] if l[1] != "—" else "a classificar",
                l[2],
                "Deslocamentos",
            ]
            for l in els
        ],
        "reacoes": dados.get("reacoes_extremas") or [],
        "barras_modelo": barras_modelo,
    }
