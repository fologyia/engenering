"""Importação de tabelas do Autodesk Robot e preparação das verificações estáticas."""

from __future__ import annotations

import csv
import hashlib
import json
import math
import re
import unicodedata
from collections import defaultdict
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, replace
from io import BytesIO, StringIO
from pathlib import Path
from typing import Any

from openpyxl import load_workbook

from core import apoios_do_modelo as am
from core import esforcos_modelo as em
from core import exportacao_cargas as ex
from core import leitura_do_modelo as ld
from core import lista_de_material as lm
from core import load_combinations as comb
from core import plano_de_cargas as pc
from core import robot_documentos as rd
from core import section_catalog as sc

CAMPO = "modelo_robot"
CAMPO_ORIGEM = "origem_do_modelo"
ROBOT = "Robot"
SOLIDWORKS = "SolidWorks"
TOOLKIT = "Toolkit"
LINEAR = "Estática linear de primeira ordem"
SEGUNDA_ORDEM = "Estática de segunda ordem"
ANALISES = ("", LINEAR, SEGUNDA_ORDEM)
FORCAS = {"kN": 1.0, "N": 0.001, "MN": 1000.0, "kgf": 0.00980665, "tf": 9.80665}
MOMENTOS = {"kN·m": 1.0, "N·m": 0.001, "N·mm": 1e-6, "kN·mm": 0.001, "tf·m": 9.80665}
COMPRIMENTOS = {"m": 1.0, "cm": 0.01, "mm": 0.001}
POSICOES = ("Relativa (0–1)", "%", *COMPRIMENTOS)
COMPONENTES = ("FX", "FY", "FZ", "MX", "MY", "MZ")


class ImportacaoRobotInvalida(ValueError):
    """A remessa ou a seleção de combinações requer correção."""


@dataclass(frozen=True)
class Coluna:
    nome: str
    aliases: tuple[str, ...]
    obrigatoria: bool = True


def _coluna(nome: str, aliases: str = "", *, opcional: bool = False) -> Coluna:
    return Coluna(nome, tuple(aliases.split("|")) if aliases else (), not opcional)


NO = _coluna("Nó", "Node|Node no|Nº do nó|Número do nó|No de nó")
BARRA = _coluna("Barra", "Bar|Member|Bar no|Nº da barra|Número da barra|Elemento")
CASO = _coluna(
    "Caso",
    "Case|Load case|Case no|Nº do caso|Número do caso|Caso de carga|Combinação|Combinações|Combinations|"
    "Combinações/Comp.|Combinação/Comp.|Combinations/Comp.|Combination/Comp.",
)
NOME = _coluna("Nome", "Nome do caso|Case name|Name|Descrição|Description|Designação|Label")
ANALISE = _coluna("Análise", "Analysis|Analysis type|Tipo de análise", opcional=True)
ESTADO = _coluna(
    "Estado-limite", "Limit state|Tipo de combinação|Combination type|Type|Tipo", opcional=True
)
VETOR = tuple(_coluna(c, f"R{c}" if c.startswith("M") else f"R{c[-1]}|R{c}") for c in COMPONENTES)
ID_ESFORCO = _coluna(
    "Identificação da força",
    "Barra/Nó/Caso|Bar/Node/Case|Member/Node/Case|Barra/Ponto/Caso|Bar/Point/Case|"
    "Barra/Posição/Caso|Bar/Position/Case|Member/Position/Case",
    opcional=True,
)
ID_REACAO = _coluna("Identificação da reação", "Nó/Caso|Node/Case", opcional=True)
# A tabela Deflexões do Robot sem pontos de divisão: uma linha por barra e caso, com a maior
# deflexão da barra naquele caso.
ID_DEFLEXAO = _coluna("Identificação da deflexão", "Barra/Caso|Bar/Case|Member/Case", opcional=True)
#: Chave da posição quando a linha é a maior deflexão da barra, não um ponto dela.
MAXIMO_DA_BARRA = "máx"
DESLOCAMENTOS = tuple(_coluna(c, f"D{c[-1]}|{c[-1]}|{c.capitalize()}") for c in ("UX", "UY", "UZ"))
NATUREZA = _coluna(
    "Natureza", "Nature|Load nature|Case nature|Natureza do caso|Tipo", opcional=True
)
ESQUEMAS = {
    "Nós": (
        NO,
        _coluna("X"),
        _coluna("Y"),
        _coluna("Z"),
        _coluna("Apoio", "Support", opcional=True),
    ),
    "Barras": (
        BARRA,
        _coluna("Nó inicial", "Start|Start node|Node 1|Nó 1|Início|Node at start"),
        _coluna("Nó final", "End|End node|Node 2|Nó 2|Fim|Node at end"),
        _coluna("Seção", "Section|Secção|Perfil|Cross section|Section name"),
        _coluna("Material", "Material name|Aço"),
        _coluna("Gama", "Gamma|Rotação|Angle", opcional=True),
        _coluna("Eixo forte", "Strong axis|Major axis", opcional=True),
    ),
    "Casos": (CASO, NOME, ANALISE, NATUREZA, _coluna("Legenda", "Legend", opcional=True)),
    "Combinações": (
        CASO,
        replace(NOME, obrigatoria=False),
        ANALISE,
        ESTADO,
        NATUREZA,
        _coluna("Definição", "Definition|Expressão|Expression", opcional=True),
        _coluna("Caso base", "Component|Case component|Componente|Simple case", opcional=True),
        _coluna("Fator", "Factor|Coefficient|Coeficiente", opcional=True),
    ),
    "Esforços": (
        ID_ESFORCO,
        BARRA,
        CASO,
        _coluna("Posição", "Position|Point|Ponto|Abscissa|x|x/L|Rel. position"),
        _coluna("Lado", "Side", opcional=True),
        _coluna("Componente", "Component|Case component", opcional=True),
        *VETOR,
    ),
    "Reações": (ID_REACAO, NO, CASO, *VETOR),
    # Deslocamentos dos nós (Resultados → Deslocamentos, aba Valores), nos eixos globais.
    "Deslocamentos": (ID_REACAO, NO, CASO, *DESLOCAMENTOS),
    # Deflexões das barras (Resultados → Deflexões): deslocamento relativo à corda, eixos locais.
    "Deflexões": (
        ID_ESFORCO,
        ID_DEFLEXAO,
        BARRA,
        CASO,
        _coluna("Posição", "Position|Point|Ponto|Abscissa|x|x/L|Rel. position", opcional=True),
        *DESLOCAMENTOS,
    ),
    # Tabela "Membros - definição" do Robot: comprimentos de flambagem de cada membro.
    "Membros": (
        _coluna("Membro", "Member"),
        _coluna("Componentes", "Components|Lista de barras|Bar list", opcional=True),
        _coluna("Ly", "Ly (m)|Buckling length Y|Comprimento de flambagem Y"),
        _coluna("Lz", "Lz (m)|Buckling length Z|Comprimento de flambagem Z"),
    ),
    # Tabela de cargas do relatório (o que foi lançado em cada caso): só para o memorial.
    "Cargas": (
        CASO,
        _coluna("Tipo de carga", "Load type|Type of load"),
        _coluna("Lista", "List|Lista de elementos|Element list"),
        _coluna("Valores da carga", "Load values|Values|Valores"),
    ),
    # Tipos de apoio e os graus de liberdade impedidos: só para o memorial.
    "Apoios": (
        _coluna("Nome do apoio", "Support name|Support"),
        _coluna("Lista de nós", "Node list|Nodes", opcional=True),
        _coluna("Condições de apoio", "Support conditions|Conditions"),
    ),
}
#: Tabelas que só alimentam o memorial (figuras e premissas): ficam fora da assinatura da remessa,
#: para enviar o relatório de novo não deixar os cálculos já registrados desatualizados.
SO_PARA_O_MEMORIAL = ("Cargas", "Apoios")
#: Colunas agrupadas ("Barra/Ponto/Caso") que dispensam as separadas, por tipo de tabela.
IDENTIFICACOES: dict[str, tuple[tuple[str, set[str]], ...]] = {
    "Esforços": ((ID_ESFORCO.nome, {"Barra", "Caso", "Posição"}),),
    "Reações": ((ID_REACAO.nome, {"Nó", "Caso"}),),
    "Deslocamentos": ((ID_REACAO.nome, {"Nó", "Caso"}),),
    "Deflexões": ((ID_ESFORCO.nome, {"Barra", "Caso"}), (ID_DEFLEXAO.nome, {"Barra", "Caso"})),
}


@dataclass(frozen=True)
class Tabela:
    nome: str
    assinatura: str
    linhas: tuple[tuple[Any, ...], ...]


@dataclass(frozen=True)
class Selecao:
    tabela: Tabela
    cabecalho: int  # número de linha, a partir de 1
    colunas: Mapping[str, int]  # índice, a partir de 0

    def registros(self) -> Iterator[tuple[int, dict[str, Any]]]:
        for numero, linha in enumerate(
            self.tabela.linhas[self.cabecalho :], start=self.cabecalho + 1
        ):
            if not any(_texto(c) for c in linha):
                continue
            if linha == self.tabela.linhas[self.cabecalho - 1]:
                continue
            yield (
                numero,
                {campo: linha[i] if i < len(linha) else None for campo, i in self.colunas.items()},
            )


@dataclass(frozen=True)
class Unidades:
    comprimento: str = "m"
    posicao: str = POSICOES[0]
    forca_esforco: str = "kN"
    momento_esforco: str = "kN·m"
    forca_reacao: str = "kN"
    momento_reacao: str = "kN·m"
    decimal_virgula: bool = True


def _texto(valor: object) -> str:
    return str(valor).strip() if valor is not None else ""


def _chave(valor: object) -> str:
    texto = unicodedata.normalize("NFKD", _texto(valor).casefold())
    return "".join(c for c in texto if c.isascii() and c.isalnum())


def _cabecalho(valor: object) -> str:
    return _chave(re.sub(r"\[[^\]]*\]|\([^)]*\)", "", _texto(valor)))


def _numero(valor: object, unidades: Unidades) -> float:
    if isinstance(valor, bool) or valor is None:
        raise ValueError("valor numérico ausente")
    if isinstance(valor, (int, float)):
        numero = float(valor)
    else:
        texto = _texto(valor).replace("−", "-").replace("\u00a0", "").replace(" ", "")
        decimal = "," if unidades.decimal_virgula else "."
        milhar = "." if unidades.decimal_virgula else ","
        grupo = rf"(?:\d+|\d{{1,3}}(?:{re.escape(milhar)}\d{{3}})+)"
        if not re.fullmatch(
            rf"[+-]?(?:{grupo}(?:{re.escape(decimal)}\d*)?|{re.escape(decimal)}\d+)(?:[eE][+-]?\d+)?",
            texto,
        ):
            raise ValueError(f"número inválido {valor!r} para o separador decimal escolhido")
        numero = float(texto.replace(milhar, "").replace(decimal, "."))
    if not math.isfinite(numero):
        raise ValueError(f"número não finito {valor!r}")
    return numero


def _inteiro(valor: object) -> int:
    texto = _texto(valor)
    if not re.fullmatch(r"\d+(?:[.,]0+)?", texto) or int(re.split(r"[.,]", texto)[0]) <= 0:
        raise ValueError(f"identificador numérico inválido {valor!r}")
    return int(re.split(r"[.,]", texto)[0])


def _caso(valor: object) -> str:
    texto = _texto(valor)
    if isinstance(valor, float) and valor.is_integer():
        texto = str(int(valor))
    achado = re.fullmatch(
        r"(\d+)(?:\s*[/.,]\s*(\d+))?(?:\s*(?:\([^)]*\)|[:\-]\s+.+|\s+.+))?", texto
    )
    if not achado or int(achado[1]) <= 0:
        raise ValueError(f"identificador de caso inválido {valor!r}")
    base = str(int(achado[1]))
    return f"{base}/{int(achado[2])}" if achado[2] and int(achado[2]) else base


def colunas_sugeridas(esquema: str, linha: Sequence[object]) -> dict[str, int]:
    chaves = [_cabecalho(c) for c in linha]
    saida: dict[str, int] = {}
    for coluna in ESQUEMAS[esquema]:
        for alias in (coluna.nome, *coluna.aliases):
            encontrados = [i for i, chave in enumerate(chaves) if chave == _chave(alias)]
            if encontrados:
                if len(encontrados) == 1 and encontrados[0] not in saida.values():
                    saida[coluna.nome] = encontrados[0]
                break
    return saida


def sugerir_cabecalho(esquema: str, tabela: Tabela) -> tuple[int, int]:
    obrigatorias = campos_obrigatorios(esquema)

    def nota(linha: Sequence[object]) -> int:
        mapeadas = colunas_sugeridas(esquema, linha)
        return len(obrigatorias) - len(campos_obrigatorios(esquema, mapeadas) - mapeadas.keys())

    return max(
        ((nota(linha), -i) for i, linha in enumerate(tabela.linhas[:30], 1)),
        default=(0, -1),
    )


def campos_obrigatorios(tipo: str, mapeadas: Mapping[str, int] | None = None) -> set[str]:
    campos = {c.nome for c in ESQUEMAS[tipo] if c.obrigatoria}
    if tipo in IDENTIFICACOES and mapeadas:
        for agrupada, separadas in IDENTIFICACOES[tipo]:
            if agrupada in mapeadas:
                return campos - separadas
    return campos


_NOME_DA_COMBINACAO = re.compile(r"^\s*[^\W\d][\w+-]*\s*/\s*$")


def _componente_junta(linha: tuple[str, ...]) -> tuple[str, ...]:
    """Na tabela de combinações copiada do Robot, "ELU/" e o número da componente vêm em
    colunas separadas por uma tabulação: junta de volta em "ELU/1"."""
    if len(linha) > 1 and _NOME_DA_COMBINACAO.match(linha[0]) and linha[1].strip().isdigit():
        return (f"{linha[0].strip()}{linha[1].strip()}", *linha[2:])
    return linha


def ler_tabelas(nome: str, conteudo: bytes) -> list[Tabela]:
    assinatura = hashlib.sha256(conteudo).hexdigest()
    formato = Path(nome).suffix.casefold()
    if formato == ".xlsx":
        try:
            livro = load_workbook(
                BytesIO(conteudo), read_only=True, data_only=True, keep_links=False
            )
            try:
                return [
                    Tabela(f"{nome} / {aba.title}", assinatura, tuple(aba.values))
                    for aba in livro.worksheets
                ]
            finally:
                livro.close()
        except Exception as erro:
            raise ImportacaoRobotInvalida(f"{nome}: não foi possível ler a pasta XLSX.") from erro
    for codificacao in ("utf-16", "utf-8-sig", "cp1252"):
        if codificacao == "utf-16" and not conteudo.startswith((b"\xff\xfe", b"\xfe\xff")):
            continue
        try:
            texto = conteudo.decode(codificacao)
        except UnicodeError:
            continue
        break
    else:
        raise ImportacaoRobotInvalida(f"{nome}: codificação do texto não reconhecida.")
    if formato in (".htm", ".html", ".rtf", ".xml"):
        try:
            if formato == ".xml":
                if re.search(
                    r"<robot\b(?:[^>]*\bgenerator\s*=\s*['\"]Robot\b|[^>]*>\s*<suite\b)",
                    texto,
                    re.I,
                ):
                    raise ValueError("arquivo de resultados de testes do Robot Framework")
                raise ValueError("envie uma tabela ou nota de cálculo do Autodesk Robot")
            extrair = rd.ler_rtf if formato == ".rtf" else rd.ler_html
            return [
                Tabela(
                    f"{nome} / Tabela {i}" + (f" · {titulo}" if titulo else ""), assinatura, linhas
                )
                for i, (titulo, linhas) in enumerate(extrair(texto), 1)
            ]
        except ValueError as erro:
            raise ImportacaoRobotInvalida(f"{nome}: {erro}.") from erro
    alternativas = []
    for sep in ("\t", ";", ","):
        try:
            linhas = tuple(
                _componente_junta(tuple(r))
                for r in csv.reader(StringIO(texto), delimiter=sep, strict=True)
            )
        except csv.Error:
            continue
        tabela = Tabela(nome, assinatura, linhas)
        aliases = max(sugerir_cabecalho(e, tabela)[0] for e in ESQUEMAS)
        alternativas.append((aliases, max((len(l) for l in linhas[:30]), default=0), tabela))
    if not alternativas:
        raise ImportacaoRobotInvalida(f"{nome}: texto tabular inválido.")
    return [max(alternativas, key=lambda a: a[:2])[2]]


def _unidade_declarada(cabecalho: object, fatores: Mapping[str, float]) -> str | None:
    partes = re.findall(r"\[([^]]+)\]|\(([^)]+)\)", _texto(cabecalho))
    for colchetes, parenteses in partes:
        chave = _chave(colchetes or parenteses)
        for nome in fatores:
            if chave == _chave(nome):
                return nome
        if chave:
            raise ValueError(f"unidade não suportada em {cabecalho!r}")
    return None


def _fatores(
    selecao: Selecao,
    campos: Sequence[str],
    padrao: str,
    unidades: Mapping[str, float],
) -> tuple[float, ...]:
    linha = selecao.tabela.linhas[selecao.cabecalho - 1]
    try:
        return tuple(
            unidades[_unidade_declarada(linha[selecao.colunas[c]], unidades) or padrao]
            for c in campos
        )
    except (ValueError, KeyError) as erro:
        raise ImportacaoRobotInvalida(f"{selecao.tabela.nome}: {erro}") from erro


def _eixo_forte(valor: object) -> str:
    chave = _chave(valor)
    if chave in {"y", "my", "1", "momento1", "localy"}:
        return em.EIXO_M1
    if chave in {"z", "mz", "2", "momento2", "localz"}:
        return em.EIXO_M2
    return ""


_PERFIL_ROBOT = re.compile(r"^\s*(W|HP|I|U|C)\s*(\d+)\s*[xX×]\s*(\d+(?:[.,]\d+)?)\s*$")
_CANTONEIRA_ROBOT = re.compile(
    r"^\s*L\s*(\d+(?:[.,]\d+)?)\s*[xX×]\s*(\d+(?:[.,]\d+)?)\s*[xX×]\s*(\d+(?:[.,]\d+)?)\s*$"
)
_PERFIL_CATALOGO = re.compile(r"^(W|HP|I|U|C)\s*(\d+)\s*x\s*(\d+(?:,\d+)?)")
# Famílias de seção cujo eixo de maior inércia é o y local do Robot (Momento 1 = MY).
_EIXO_Y_FORTE = ("W", "HP", "I")


def perfil_do_robot(secao: str) -> str:
    """O perfil do catálogo pelo nome da base do Robot: "W 200x22.5" → "W 200 x 22,5".
    Só aceita quando altura e massa batem com um único perfil; senão fica para confirmar."""
    cantoneira = _CANTONEIRA_ROBOT.match(secao)
    if cantoneira:
        # Base Gerdau do Robot: L aba x aba x massa (kg/m), como o W é altura x massa.
        from core import cantoneiras as ct

        aba, outra, massa_l = (float(v.replace(",", ".")) for v in cantoneira.groups())
        iguais = [
            c.nome
            for c in ct.CATALOGO_CANTONEIRAS.values()
            if aba == outra
            and abs(c.b_mm - aba) <= 1.0
            and abs(c.massa_tabelada_kg_m - massa_l) < 0.05
        ]
        return iguais[0] if len(iguais) == 1 else ""
    achado = _PERFIL_ROBOT.match(secao)
    if not achado:
        return ""
    familia, altura, massa = achado[1], achado[2], float(achado[3].replace(",", "."))
    candidatos = []
    for nome in sc.listar_perfis():
        outro = _PERFIL_CATALOGO.match(nome)
        if (
            outro
            and outro[1] == familia
            and outro[2] == altura
            and abs(float(outro[3].replace(",", ".")) - massa) < 0.05
        ):
            candidatos.append(nome)
    return candidatos[0] if len(candidatos) == 1 else ""


def aco_do_robot(material: str) -> str:
    """ "ASTM A572 Gr.50" do Robot → "ASTM A572 Gr 50" do programa (só pontuação diferente)."""
    from core.contraventamento_barras import ACOS

    return next((aco for aco in ACOS if _chave(aco) == _chave(material)), material)


def _eixo_do_perfil(perfil: str) -> str:
    """Nas seções I e H do Robot, o y local é o eixo de maior inércia (Momento 1 = MY). Na
    cantoneira de abas iguais os dois eixos geométricos são iguais: qualquer um serve."""
    if perfil.split(" ", 1)[0] in _EIXO_Y_FORTE:
        return em.EIXO_M1
    from core import cantoneiras as ct

    return em.EIXO_M1 if perfil in ct.CATALOGO_CANTONEIRAS else ""


def _lista_de_barras(valor: object) -> list[str]:
    """Lista do Robot: "1para13 16 20para30Por2" → barras 1…13, 16, 20, 22…30."""
    barras: list[str] = []
    for termo in _texto(valor).replace(",", " ").split():
        achado = re.fullmatch(r"(\d+)(?:(?:para|to|a)(\d+)(?:(?:por|by)(\d+))?)?", termo, re.I)
        if not achado:
            raise ValueError(f"lista de barras inválida {valor!r}")
        inicio, fim, passo = int(achado[1]), int(achado[2] or achado[1]), int(achado[3] or 1)
        barras += [str(n) for n in range(inicio, fim + 1, passo)]
    return barras


def _ler_membros(
    tabela: Selecao,
    unidades: Unidades,
    configuracoes: dict[str, em.ConfiguracaoDoMembro],
) -> list[str]:
    """Ly e Lz do Robot nos comprimentos de flambagem das barras: o Ly do Robot é em torno do
    y local, então vale L_x (eixo forte) quando o eixo forte é o Momento 1 e L_y quando é o 2.
    Só preenche o que está vazio, para não desfazer o que a pessoa já confirmou."""
    fy, fz = _fatores(tabela, ("Ly", "Lz"), unidades.comprimento, COMPRIMENTOS)
    preenchidas = []
    for numero, linha in tabela.registros():
        with _na_linha(tabela, numero):
            if not _texto(linha.get("Membro")).isdigit():
                continue
            ly, lz = _numero(linha["Ly"], unidades) * fy, _numero(linha["Lz"], unidades) * fz
            if not (ly > 0 and lz > 0):
                continue
            barras = _lista_de_barras(linha.get("Componentes") or linha["Membro"])
            for barra in barras:
                cfg = configuracoes.get(barra)
                if cfg is None or (cfg.lx_m and cfg.ly_m):
                    continue
                forte, fraco = (lz, ly) if cfg.eixo_forte == em.EIXO_M2 else (ly, lz)
                configuracoes[barra] = replace(cfg, lx_m=cfg.lx_m or forte, ly_m=cfg.ly_m or fraco)
                preenchidas.append(barra)
    return preenchidas


def _analise(valor: object) -> str:
    chave = _chave(valor)
    if chave in {
        "linear",
        "linearstatic",
        "staticlinear",
        "estaticalinear",
        "estaticolinear",
        "analiseestaticalinear",
        "estaticalineardeprimeiraordem",
        "combinacaolinear",
        "linearcombination",
        "combinationlinear",
    }:
        return LINEAR
    if chave in {"pdelta", "segundaordem", "estaticadesegundaordem", "secondorderstatic"}:
        return SEGUNDA_ORDEM
    return ""


def _estado(valor: object) -> str:
    alias = {
        "ulsnormal": comb.ELU_NORMAL,
        "slsrare": comb.ELS_RARA,
        "slsfrequent": comb.ELS_FREQUENTE,
        "slsquasipermanent": comb.ELS_QUASE_PERMANENTE,
        "elu": comb.ELU_NORMAL,
        "uls": comb.ELU_NORMAL,
    }
    chave = _chave(valor)
    return next((e for e in comb.TODOS_OS_ESTADOS if _chave(e) == chave), alias.get(chave, ""))


def ativo(projeto: Mapping[str, Any]) -> bool:
    return projeto.get(CAMPO_ORIGEM) == ROBOT and bool(modelo_do_projeto(projeto))


def assinatura_da_remessa(
    tabelas: Mapping[str, Selecao], unidades: Unidades, modelo: str, revisao: str
) -> str:
    dados = {
        "modelo": modelo,
        "revisao": revisao,
        "unidades": vars(unidades),
        "tabelas": {
            tipo: [s.tabela.nome, s.tabela.assinatura, s.cabecalho, dict(s.colunas)]
            for tipo, s in tabelas.items()
            if tipo not in SO_PARA_O_MEMORIAL
        },
    }
    return hashlib.sha256(json.dumps(dados, sort_keys=True).encode()).hexdigest()


@contextmanager
def _na_linha(tabela: Selecao, numero: int):
    try:
        yield
    except (ArithmeticError, ValueError) as erro:
        raise ImportacaoRobotInvalida(f"{tabela.tabela.nome}, linha {numero}: {erro}.") from erro


def _validar_selecoes(tabelas: Mapping[str, Selecao]) -> None:
    for tipo in ("Nós", "Barras", "Casos", "Esforços", "Reações"):
        if tipo not in tabelas:
            raise ImportacaoRobotInvalida(f"Selecione a tabela de {tipo.lower()}.")
    for tipo, selecao in tabelas.items():
        if not 1 <= selecao.cabecalho <= len(selecao.tabela.linhas):
            raise ImportacaoRobotInvalida(
                f"{selecao.tabela.nome}: número da linha do cabeçalho inválido."
            )
        faltam = sorted(campos_obrigatorios(tipo, selecao.colunas) - selecao.colunas.keys())
        if faltam:
            raise ImportacaoRobotInvalida(f"{selecao.tabela.nome}: mapeie {', '.join(faltam)}.")
        if len(set(selecao.colunas.values())) != len(selecao.colunas):
            raise ImportacaoRobotInvalida(
                f"{selecao.tabela.nome}: uma coluna foi associada a mais de um campo."
            )
        colunas = len(selecao.tabela.linhas[selecao.cabecalho - 1])
        if any(not 0 <= indice < colunas for indice in selecao.colunas.values()):
            raise ImportacaoRobotInvalida(
                f"{selecao.tabela.nome}: índice de coluna fora do cabeçalho."
            )


def _ler_nos(
    tabela: Selecao,
    unidades: Unidades,
) -> tuple[dict[int, tuple[float, float, float]], list[int]]:
    fx, fy, fz = _fatores(tabela, ("X", "Y", "Z"), unidades.comprimento, COMPRIMENTOS)
    nos = {}
    apoios = []
    for numero, linha in tabela.registros():
        with _na_linha(tabela, numero):
            no = _inteiro(linha["Nó"])
            if no in nos:
                raise ValueError(f"nó {no} repetido")
            nos[no] = (
                _numero(linha["X"], unidades) * fx,
                _numero(linha["Y"], unidades) * fy,
                _numero(linha["Z"], unidades) * fz,
            )
            if _chave(linha.get("Apoio")) not in {"", "none", "nenhum", "semapoio"}:
                apoios.append(no)
    if not nos:
        raise ImportacaoRobotInvalida(f"{tabela.tabela.nome}: tabela sem nós.")
    return nos, apoios


def _ler_barras(
    tabela: Selecao,
    unidades: Unidades,
    nos: Mapping[int, tuple[float, float, float]],
) -> tuple[
    dict[str, dict[str, Any]], dict[str, ld.CorpoDoModelo], dict[str, em.ConfiguracaoDoMembro]
]:
    barras = {}
    corpos = {}
    configuracoes = {}
    for numero, linha in tabela.registros():
        with _na_linha(tabela, numero):
            barra = str(_inteiro(linha["Barra"]))
            if barra in barras:
                raise ValueError(f"barra {barra} repetida")
            inicio, fim = (_inteiro(linha[c]) for c in ("Nó inicial", "Nó final"))
            if inicio not in nos or fim not in nos:
                raise ValueError(f"barra {barra} faz referência a um nó ausente ({inicio}, {fim})")
            secao, material = (_texto(linha[c]) for c in ("Seção", "Material"))
            if not secao or not material:
                raise ValueError(f"informe a seção e o material da barra {barra}")
            comprimento = math.dist(nos[inicio], nos[fim])
            if not math.isfinite(comprimento) or comprimento <= 0:
                raise ValueError(f"barra {barra} com comprimento inválido")
            gama = _numero(linha["Gama"], unidades) if _texto(linha.get("Gama")) else None
            perfil = perfil_do_robot(secao)
            if not perfil:
                perfil_catalogo = lm.perfil_conhecido(secao)
                perfil = perfil_catalogo.nome if perfil_catalogo else ""
            barras[barra] = {
                "nos": [inicio, fim],
                "secao": secao,
                "material": material,
                "gama": gama,
            }
            corpo = ld.CorpoDoModelo(
                barra,
                barra,
                secao,
                nos[inicio],
                nos[fim],
                comprimento,
                forma=ld.FORMA_BARRA,
                perfil_declarado=secao,
            )
            corpos[barra] = corpo
            tipo, _ = ld.tipo_pela_geometria(corpo, "Z")
            configuracoes[barra] = em.ConfiguracaoDoMembro(
                perfil=perfil,
                tipo=tipo if tipo in em.TIPOS_DE_BARRA else "—",
                aco=aco_do_robot(material),
                eixo_forte=_eixo_forte(linha.get("Eixo forte")) or _eixo_do_perfil(perfil),
            )
    if not barras:
        raise ImportacaoRobotInvalida(f"{tabela.tabela.nome}: tabela sem barras.")
    return barras, corpos, configuracoes


def _ler_casos(tabelas: Mapping[str, Selecao], unidades: Unidades) -> dict[str, dict[str, Any]]:
    casos: dict[str, dict[str, Any]] = {}
    for tipo in ("Casos", "Combinações"):
        tabela = tabelas.get(tipo)
        if tabela is None:
            continue
        for numero, linha in tabela.registros():
            with _na_linha(tabela, numero):
                codigo = _caso_da_tabela(linha["Caso"], casos, combinacao=tipo == "Combinações")
                tipo_analise = _chave(linha.get("Análise"))
                combinado = tipo == "Combinações" or tipo_analise.startswith(
                    ("combinacao", "combination", "linearcombination")
                )
                classe = "Combinações" if combinado else "Casos"
                anterior = casos.get(codigo, {})
                if anterior and (not combinado or anterior["tipo"] != classe):
                    raise ValueError(
                        f"identificador de caso {codigo} repetido em classes diferentes ou nos casos simples"
                    )
                nome = _texto(linha.get("Nome")) or _texto(anterior.get("nome"))
                if not nome and not combinado:
                    raise ValueError(f"informe o nome do caso {codigo}")
                caso_base = _texto(linha.get("Caso base"))
                fator = _texto(linha.get("Fator"))
                if bool(caso_base) != bool(fator):
                    raise ValueError(
                        f"a combinação {codigo} precisa do caso base e do fator na mesma linha"
                    )
                componentes = anterior.get("componentes", {})
                if not caso_base and not componentes and tipo == "Combinações":
                    componentes = _fatores_da_definicao(linha.get("Definição"), casos)
                if "/" in codigo and not nome and codigo.split("/")[0] in casos:
                    familia = casos[codigo.split("/")[0]]
                    nome = f"{familia['nome']}/{codigo.split('/')[1]}"
                if caso_base:
                    chave = _caso(caso_base)
                    if chave not in casos or casos[chave]["tipo"] != "Casos":
                        raise ValueError(
                            f"caso base {chave} da combinação {codigo} ausente dos casos simples"
                        )
                    valor = _numero(linha["Fator"], unidades)
                    if chave in componentes and componentes[chave] != valor:
                        raise ValueError(
                            f"fator conflitante para o caso {chave} da combinação {codigo}"
                        )
                    componentes[chave] = valor
                estado = _estado(linha.get("Estado-limite")) or (_estado(nome) if combinado else "")
                analise = _analise(linha.get("Análise"))
                if estado and anterior.get("estado") not in (None, "", estado):
                    raise ValueError(f"estado-limite conflitante para {codigo}")
                if analise and anterior.get("analise") not in (None, "", analise):
                    raise ValueError(f"tipo de análise conflitante para {codigo}")
                casos[codigo] = {
                    "tipo": classe,
                    "nome": nome,
                    "estado": estado or anterior.get("estado", ""),
                    "analise": analise or anterior.get("analise", ""),
                    "analise_robot": _texto(linha.get("Análise"))
                    or anterior.get("analise_robot", ""),
                    "natureza": _texto(linha.get("Natureza")) or anterior.get("natureza", ""),
                    "legenda": _texto(linha.get("Legenda")) or anterior.get("legenda", ""),
                    "codigo_plano": "",
                    "definicao": _texto(linha.get("Definição")) or anterior.get("definicao", ""),
                    "componentes": componentes,
                }
    _marcar_combinacoes_automaticas(casos)
    for codigo, caso in casos.items():
        mae = casos.get(codigo.split("/")[0]) if "/" in codigo else None
        if mae and mae.get("automatica"):
            caso["automatica"] = True
            caso["estado"] = caso["estado"] or mae["estado"]
            caso["analise"] = caso["analise"] or mae["analise"]
            caso["analise_robot"] = caso["analise_robot"] or mae.get("analise_robot", "")
    if not any(c["tipo"] == "Casos" for c in casos.values()):
        raise ImportacaoRobotInvalida("A remessa precisa de pelo menos um caso simples.")
    return casos


ENVOLTORIA = "Envoltória"
# Nomes que o Robot dá às combinações automáticas por norma (Cargas → Combinações automáticas).
NOMES_AUTOMATICOS = {"elu", "els", "uls", "sls", "acc", "elsr", "elsf", "elsqp", "sis", "seis"}


def _rotulo(valor: object) -> str:
    """Nome ou legenda para comparar, sem acento e sem espaço, mas guardando + e -."""
    texto = unicodedata.normalize("NFKD", _texto(valor).replace("−", "-").casefold())
    return "".join(c for c in texto if c.isascii() and (c.isalnum() or c in "+-"))


def _marcar_combinacoes_automaticas(casos: dict[str, dict[str, Any]]) -> None:
    """As combinações automáticas do Robot vêm na tabela de casos como se fossem casos: "ELU",
    "ELS" e as envoltórias "ELU+", "ELU-". Sem natureza de carga, são combinações (as
    componentes vêm nos resultados como ELU/1, ELU/2…) e as de sinal são envoltórias."""
    sem_natureza = {
        codigo: _rotulo(c["nome"])
        for codigo, c in casos.items()
        if c["tipo"] == "Casos" and not _chave(c.get("natureza")) and "/" not in codigo
    }
    rotulos = set(sem_natureza.values())
    familias = {r for r in rotulos if r in NOMES_AUTOMATICOS}
    familias |= {r[:-1] for r in rotulos if r[-1:] in ("+", "-") and r[:-1] in rotulos}
    for codigo, rotulo in sem_natureza.items():
        caso = casos[codigo]
        if rotulo in familias:
            caso["tipo"] = "Combinações"
            caso["automatica"] = True
            caso["estado"] = caso["estado"] or _estado(rotulo)
        elif rotulo[-1:] in ("+", "-") and rotulo[:-1] in familias:
            caso["tipo"] = ENVOLTORIA


def _caso_da_tabela(
    valor: object, casos: Mapping[str, Mapping[str, Any]], *, combinacao: bool
) -> str:
    """O ID de uma linha da tabela de casos ou de combinações; na tabela "Combinações de
    tabela" o Robot escreve a componente pelo nome da combinação: "ELU/ 1" → "6/1"."""
    try:
        return _caso(valor)
    except ValueError:
        if not combinacao:
            raise
        texto = _texto(valor).replace("\\t", "").replace("\t", " ")
        pelo_nome = _codigo_pelo_nome(texto, casos)
        if pelo_nome is None:
            raise
        return pelo_nome


_TERMO_DA_DEFINICAO = re.compile(r"^\s*(\d+)\s*\*\s*([-+]?\d+(?:[.,]\d+)?)\s*$")


def _fatores_da_definicao(
    valor: object, casos: Mapping[str, Mapping[str, Any]]
) -> dict[str, float]:
    """ "1*1.25 + 2*1.25 + 21*1.40" → {"1": 1.25, "2": 1.25, "21": 1.4}, só com casos simples.
    Qualquer termo fora desse formato (outra combinação, sinal, função) deixa a definição sem
    fatores: a combinação então precisa vir com os esforços próprios."""
    texto = _texto(valor)
    if not texto:
        return {}
    fatores: dict[str, float] = {}
    for termo in texto.split("+"):
        achado = _TERMO_DA_DEFINICAO.match(termo)
        if not achado:
            return {}
        caso, fator = str(int(achado[1])), float(achado[2].replace(",", "."))
        if casos.get(caso, {}).get("tipo") != "Casos" or caso in fatores:
            return {}
        fatores[caso] = fator
    return fatores


def _por_superposicao(
    casos: Mapping[str, dict[str, Any]],
    esforcos: dict[str, dict[str, tuple[em.PontoDeEsforco, ...]]],
) -> list[str]:
    """Os esforços de cada combinação que veio só com a definição, somando os casos simples
    multiplicados pelos fatores. Vale só em análise linear de primeira ordem, quando todos os
    casos simples da definição têm esforços nos mesmos pontos de cada barra."""
    montadas = []
    for codigo, caso in casos.items():
        fatores = caso.get("componentes") or {}
        if caso["tipo"] != "Combinações" or codigo in esforcos or not fatores:
            continue
        if any(casos[c]["analise"] != LINEAR or c not in esforcos for c in fatores):
            continue
        if caso["analise"] not in ("", LINEAR):
            continue
        barras = set.intersection(*(set(esforcos[c]) for c in fatores))
        membros = {}
        for barra in barras:
            por_caso = {c: {(p.elemento, p.fim): p for p in esforcos[c][barra]} for c in fatores}
            chaves = set.intersection(*(set(v) for v in por_caso.values()))
            pontos = []
            for chave in sorted(chaves, key=lambda k: (float(k[0]), k[1] == "direita")):
                soma = [
                    math.fsum(f * getattr(por_caso[c][chave], campo) for c, f in fatores.items())
                    for campo in ("n", "v1", "v2", "m1", "m2", "t")
                ]
                pontos.append(em.PontoDeEsforco(chave[0], chave[1], *soma))
            if pontos:
                membros[barra] = tuple(pontos)
        if membros:
            esforcos[codigo] = membros
            caso["analise"] = caso["analise"] or LINEAR
            caso["por_superposicao"] = True
            montadas.append(codigo)
    return montadas


def _vetor_mm(tabela: Selecao, linha: Mapping[str, Any], unidades: Unidades) -> tuple[float, ...]:
    fatores = _fatores(tabela, ("UX", "UY", "UZ"), "mm", COMPRIMENTOS)
    return tuple(
        _numero(linha[c], unidades) * f * 1000
        for c, f in zip(("UX", "UY", "UZ"), fatores, strict=True)
    )


def _ler_deslocamentos(
    tabela: Selecao, unidades: Unidades, nos: Mapping[int, Any], casos: dict[str, dict[str, Any]]
) -> dict[str, dict[str, list[float]]]:
    """Deslocamento global de cada nó, caso a caso, em mm."""
    _recusar_extremos(tabela)
    saida: dict[str, dict[str, list[float]]] = defaultdict(dict)
    for numero, linha in tabela.registros():
        with _na_linha(tabela, numero):
            if ID_REACAO.nome in linha:
                identificacao = _texto(linha[ID_REACAO.nome])
                if not re.match(r"^\s*\d+\s*/", identificacao):
                    continue  # linhas de máximo, mínimo e soma
                id_no, id_caso = _separar_identificacao(identificacao, 2)
            else:
                id_no, id_caso = linha["Nó"], linha["Caso"]
            no = _inteiro(id_no)
            if no not in nos:
                raise ValueError(f"nó {no} ausente da tabela de nós")
            caso = _caso_do_resultado(id_caso, None, casos)
            if caso is not None:
                saida[caso][str(no)] = list(_vetor_mm(tabela, linha, unidades))
    return dict(saida)


def _familia_da_envoltoria(codigo: str, casos: Mapping[str, Mapping[str, Any]]) -> str | None:
    """ "ELS+" → o código da família "ELS" (a envoltória é o máximo das combinações dela)."""
    rotulo = _rotulo(casos.get(codigo, {}).get("nome"))
    if rotulo[-1:] not in ("+", "-"):
        return None
    achados = [
        k for k, c in casos.items() if "/" not in k and _rotulo(c.get("nome")) == rotulo[:-1]
    ]
    return achados[0] if len(achados) == 1 else None


def _ler_deflexoes(
    tabela: Selecao,
    unidades: Unidades,
    corpos: Mapping[str, ld.CorpoDoModelo],
    barras: Mapping[str, Mapping[str, Any]],
    casos: dict[str, dict[str, Any]],
) -> tuple[dict[str, dict[str, dict[str, list[float]]]], dict[str, dict[str, list[float]]]]:
    """Deflexão de cada barra (relativa à corda, eixos locais), em mm: caso → barra → x/L e, à
    parte, a envoltória de cada família (ELS+ e ELS− → família ELS → barra → maior |U|).

    Sem pontos de divisão (identificação Barra/Caso), cada linha é a maior deflexão da barra no
    caso, guardada na posição ``MAXIMO_DA_BARRA``.
    """
    _recusar_extremos(tabela)
    agrupada = tabela.colunas.get(ID_ESFORCO.nome)
    curta = tabela.colunas.get(ID_DEFLEXAO.nome)
    com_posicao = agrupada is not None or "Posição" in tabela.colunas
    unidade_posicao = _unidade_da_posicao(tabela, unidades.posicao) if com_posicao else ""
    saida: dict[str, dict[str, dict[str, list[float]]]] = defaultdict(lambda: defaultdict(dict))
    envoltorias: dict[str, dict[str, list[float]]] = defaultdict(dict)
    for numero, linha in tabela.registros():
        with _na_linha(tabela, numero):
            ponto = ""
            if agrupada is not None:
                texto = _texto(linha[ID_ESFORCO.nome])
                if not re.match(r"^\s*\d+\s*/", texto):
                    continue
                id_barra, ponto, id_caso = _separar_identificacao(texto, 3)
            elif curta is not None:
                texto = _texto(linha[ID_DEFLEXAO.nome])
                if not re.match(r"^\s*\d+\s*/", texto):
                    continue
                id_barra, id_caso = _separar_identificacao(texto, 2)
            else:
                id_barra, id_caso = linha["Barra"], linha["Caso"]
            barra = str(_inteiro(id_barra))
            if barra not in corpos:
                raise ValueError(f"barra {barra} ausente da tabela de barras")
            vetor = list(_vetor_mm(tabela, linha, unidades))
            codigo = _codigo_do_resultado(id_caso, casos)
            if casos.get(codigo.split("/")[0], {}).get("tipo") == ENVOLTORIA:
                familia = _familia_da_envoltoria(codigo.split("/")[0], casos)
                if familia is not None:
                    previo = envoltorias[familia].get(barra, [0.0, 0.0, 0.0])
                    envoltorias[familia][barra] = [
                        max(a, abs(b)) for a, b in zip(previo, vetor, strict=True)
                    ]
                continue
            caso = _caso_do_resultado(id_caso, None, casos)
            if caso is None:
                continue
            comprimento = corpos[barra].comprimento_m
            if "Posição" in linha:
                posicao = _posicao(linha["Posição"], unidade_posicao, unidades, comprimento)
            elif agrupada is not None:
                posicao = _posicao_na_identificacao(
                    ponto,
                    barras[barra],
                    por_posicao=False,
                    unidade=unidade_posicao,
                    unidades=unidades,
                    comprimento=comprimento,
                )
            else:
                posicao = MAXIMO_DA_BARRA
            saida[caso][barra][posicao] = vetor
    return (
        {c: {b: dict(p) for b, p in v.items()} for c, v in saida.items()},
        {f: dict(v) for f, v in envoltorias.items()},
    )


def so_maximos_da_barra(deflexoes: Mapping[str, Mapping[str, Mapping[str, Any]]]) -> bool:
    """A tabela veio sem pontos de divisão: cada valor é o máximo da barra no caso."""
    return any(MAXIMO_DA_BARRA in pontos for v in deflexoes.values() for pontos in v.values())


def _soma_de_vetores(
    casos: Mapping[str, dict[str, Any]], valores: dict[str, Any], folhas: int
) -> None:
    """Superposição nos deslocamentos (folhas=1: nó) e nas deflexões (folhas=2: barra, ponto)."""

    def combinar(partes: list[Any], fatores: list[float], nivel: int) -> Any:
        if nivel == 0:
            return [
                math.fsum(f * p[i] for p, f in zip(partes, fatores, strict=True)) for i in range(3)
            ]
        chaves = set.intersection(*(set(p) for p in partes))
        return {k: combinar([p[k] for p in partes], fatores, nivel - 1) for k in chaves}

    for codigo, caso in casos.items():
        fatores = caso.get("componentes") or {}
        if caso["tipo"] != "Combinações" or codigo in valores or not fatores:
            continue
        if any(casos[c]["analise"] != LINEAR or c not in valores for c in fatores):
            continue
        valores[codigo] = combinar([valores[c] for c in fatores], list(fatores.values()), folhas)


def _reacoes_por_superposicao(
    casos: Mapping[str, dict[str, Any]], reacoes: am.ApoiosDoModelo
) -> am.ApoiosDoModelo:
    """As reações de cada combinação que veio só com a definição: soma das reações dos casos
    simples com os fatores, nó a nó (análise linear). A placa de base usa as combinações."""
    novos = dict(reacoes.casos)
    for codigo, caso in casos.items():
        fatores = caso.get("componentes") or {}
        if caso["tipo"] != "Combinações" or codigo in novos or not fatores:
            continue
        if any(casos[c]["analise"] != LINEAR or c not in reacoes.casos for c in fatores):
            continue
        por_caso = {c: {n.no: n for n in reacoes.casos[c].nos} for c in fatores}
        nos = set.intersection(*(set(v) for v in por_caso.values()))
        linhas = []
        for no in sorted(nos):
            primeiro = next(iter(por_caso.values()))[no]

            def soma(campo: str, i: int, no: int = no, por_caso=por_caso, fatores=fatores) -> float:
                return math.fsum(f * getattr(por_caso[c][no], campo)[i] for c, f in fatores.items())

            forca = (soma("forca_N", 0), soma("forca_N", 1), soma("forca_N", 2))
            momento = (soma("momento_Nm", 0), soma("momento_Nm", 1), soma("momento_Nm", 2))
            linhas.append(am.ReacaoNoNo(no, primeiro.ponto, forca, momento))
        if linhas:
            fonte = "Soma das reações dos casos simples com os fatores da combinação"
            novos[codigo] = am.ApoiosDoCaso(codigo, caso["nome"], fonte, tuple(linhas))
    return am.ApoiosDoModelo(novos)


def _codigo_pelo_nome(texto: str, casos: Mapping[str, Mapping[str, Any]]) -> str | None:
    """ "ELU/4" → "6/4" e "ELU+" → "7": o Robot escreve as combinações automáticas pelo nome."""
    base, _, sub = texto.rpartition("/") if "/" in texto else (texto, "", "")
    alvo = _rotulo(base)
    if not alvo:
        return None
    achados = [
        codigo
        for codigo, c in casos.items()
        if "/" not in codigo and alvo in {_rotulo(c.get("nome")), _rotulo(c.get("legenda"))}
    ]
    if len(achados) != 1:
        return None
    if not sub.strip():
        return achados[0]
    if not sub.strip().isdigit() or int(sub) <= 0:
        return None
    return f"{achados[0]}/{int(sub)}"


def _codigo_do_resultado(valor: object, casos: Mapping[str, Mapping[str, Any]]) -> str:
    """O código como vem na linha: "3", "6/4", ou pelo nome ("ELU/4" → "6/4", "ELS+" → "10")."""
    try:
        return _caso(valor)
    except ValueError:
        pelo_nome = _codigo_pelo_nome(_texto(valor), casos)
        if pelo_nome is None:
            raise
        return pelo_nome


def _caso_do_resultado(
    valor: object,
    componente: object,
    casos: dict[str, dict[str, Any]],
) -> str | None:
    """O caso de uma linha de resultado; ``None`` quando é uma envoltória (ELU+, ELU-)."""
    codigo = _codigo_do_resultado(valor, casos)
    if casos.get(codigo.split("/")[0], {}).get("tipo") == ENVOLTORIA:
        return None
    if _texto(componente) not in ("", "-", "0", "0.0"):
        subcaso = str(_inteiro(componente))
        chave = f"{codigo.split('/')[0]}/{subcaso}"
        if "/" in codigo and codigo != chave:
            raise ValueError(f"componente conflitante para o caso {codigo}")
        codigo = chave
    if codigo not in casos:
        pai = casos.get(codigo.split("/")[0])
        if pai and pai["tipo"] == "Casos" and not _chave(pai.get("natureza")):
            # Caso sem natureza com componentes nos resultados: combinação automática.
            pai.update(
                tipo="Combinações", automatica=True, estado=pai["estado"] or _estado(pai["nome"])
            )
        if not pai or pai["tipo"] != "Combinações":
            raise ValueError(f"caso ou combinação {codigo} ausente das tabelas de identificação")
        casos[codigo] = dict(pai)
        if pai.get("automatica"):
            casos[codigo]["nome"] = f"{pai['nome']}/{codigo.split('/')[1]}"
    return codigo


def _lado(valor: object) -> str:
    chave = _chave(valor)
    texto = _texto(valor)
    if texto in ("", "—"):
        return ""
    if chave in {"left", "l", "esq", "esquerda", "minus", "e", "xminus"} or texto in ("-", "−"):
        return "esquerda"
    if chave in {"right", "r", "dir", "direita", "plus", "d", "xplus"} or texto == "+":
        return "direita"
    raise ValueError(f"lado de corte desconhecido {valor!r}")


def _posicao(valor: object, unidade: str, unidades: Unidades, comprimento: float) -> str:
    numero = _numero(valor, unidades)
    if unidade == "%":
        numero /= 100
    elif unidade in COMPRIMENTOS:
        numero = numero * COMPRIMENTOS[unidade] / comprimento
    if not -1e-6 <= numero <= 1 + 1e-6:
        raise ValueError(f"posição {valor!r} fora da barra na unidade selecionada")
    return f"{min(max(numero, 0.0), 1.0):.9f}".rstrip("0").rstrip(".")


def _unidade_da_posicao(tabela: Selecao, padrao: str) -> str:
    coluna = tabela.colunas.get("Posição", tabela.colunas.get(ID_ESFORCO.nome))
    assert coluna is not None
    cabecalho = _texto(tabela.tabela.linhas[tabela.cabecalho - 1][coluna])
    if "%" in cabecalho:
        return "%"
    if _cabecalho(cabecalho) in {"xl", "relposition"}:
        return POSICOES[0]
    try:
        return _unidade_declarada(cabecalho, {**COMPRIMENTOS, "-": 1.0}) or padrao
    except ValueError as erro:
        raise ImportacaoRobotInvalida(f"{tabela.tabela.nome}: {erro}") from erro


def _separar_identificacao(valor: object, campos: int) -> list[str]:
    texto = _texto(valor)
    # O TXT nativo separa os campos com barra e espaço. A fração interna 2/5
    # de um ponto e o identificador de um componente mantêm a barra sem espaço.
    partes = re.split(r"\s*/\s+", texto, maxsplit=campos - 1)
    if len(partes) != campos:
        partes = texto.split("/", maxsplit=campos - 1)
    if len(partes) != campos or any(not p.strip() for p in partes):
        raise ValueError(f"identificação inválida {valor!r}")
    return partes


def _posicao_na_identificacao(
    ponto: str,
    barra: Mapping[str, Any],
    *,
    por_posicao: bool,
    unidade: str,
    unidades: Unidades,
    comprimento: float,
) -> str:
    if por_posicao:
        return _posicao(ponto, unidade, unidades, comprimento)
    fracao = re.fullmatch(r"\s*(\d+)\s*/\s*(\d+)\s*", ponto)
    if fracao:
        ordem, divisoes = (int(v) for v in fracao.groups())
        if not 1 < ordem < divisoes:
            raise ValueError(f"ponto de divisão inválido {ponto!r}")
        return _posicao((ordem - 1) / (divisoes - 1), POSICOES[0], unidades, comprimento)
    no = _inteiro(ponto)
    if no not in barra["nos"]:
        raise ValueError(f"nó {no} não é uma extremidade da barra")
    return "0" if no == barra["nos"][0] else "1"


def de_extremos(tabela: Tabela) -> bool:
    """Tabela da aba Envoltória ou Extremos globais: o Robot marca o máximo com >> e o mínimo
    com <<. Cada componente vem de um caso diferente, então ela não serve para verificar."""
    return any(
        isinstance(c, str) and c.rstrip().endswith((">>", "<<"))
        for linha in tabela.linhas
        for c in linha
    )


def _recusar_extremos(tabela: Selecao) -> None:
    if de_extremos(tabela.tabela):
        raise ImportacaoRobotInvalida(
            f"{tabela.tabela.nome} é a aba Envoltória ou Extremos do Robot (valores marcados com "
            ">> e <<): cada componente vem de um caso diferente. Exporte a aba Valores."
        )


def _ler_esforcos(
    tabela: Selecao,
    unidades: Unidades,
    corpos: Mapping[str, ld.CorpoDoModelo],
    barras: Mapping[str, Mapping[str, Any]],
    casos: dict[str, dict[str, Any]],
) -> dict[str, dict[str, tuple[em.PontoDeEsforco, ...]]]:
    fatores = (
        *_fatores(tabela, COMPONENTES[:3], unidades.forca_esforco, FORCAS),
        *_fatores(tabela, COMPONENTES[3:], unidades.momento_esforco, MOMENTOS),
    )
    _recusar_extremos(tabela)
    unidade_posicao = _unidade_da_posicao(tabela, unidades.posicao)
    agrupada = tabela.colunas.get(ID_ESFORCO.nome)
    por_posicao = agrupada is not None and any(
        termo in _cabecalho(tabela.tabela.linhas[tabela.cabecalho - 1][agrupada])
        for termo in ("posicao", "position")
    )
    pontos: dict[tuple[str, str], dict[tuple[str, str], em.PontoDeEsforco]] = defaultdict(dict)
    for numero, linha in tabela.registros():
        with _na_linha(tabela, numero):
            if agrupada is None:
                id_barra, ponto, id_caso = linha["Barra"], linha["Posição"], linha["Caso"]
            else:
                id_barra, ponto, id_caso = _separar_identificacao(linha[ID_ESFORCO.nome], 3)
            barra = str(_inteiro(id_barra))
            if barra not in corpos:
                raise ValueError(f"barra {barra} ausente da tabela de barras")
            caso = _caso_do_resultado(id_caso, linha.get("Componente"), casos)
            if caso is None:
                continue
            comprimento = corpos[barra].comprimento_m
            posicao = (
                _posicao(linha["Posição"], unidade_posicao, unidades, comprimento)
                if "Posição" in linha
                else _posicao_na_identificacao(
                    ponto,
                    barras[barra],
                    por_posicao=por_posicao,
                    unidade=unidade_posicao,
                    unidades=unidades,
                    comprimento=comprimento,
                )
            )
            lado = _lado(linha.get("Lado"))
            chave = (posicao, lado)
            if chave in pontos[caso, barra]:
                raise ValueError(
                    f"barra {barra}, caso {caso}, x/L {posicao} repetido; confira o lado do corte"
                )
            fx, fy, fz, mx, my, mz = (
                _numero(linha[c], unidades) * f for c, f in zip(COMPONENTES, fatores, strict=True)
            )
            # x local é longitudinal. V1 acompanha MY/MZ conforme o braço local
            # do cortante: FY ↔ MZ e FZ ↔ MY.
            pontos[caso, barra][chave] = em.PontoDeEsforco(posicao, lado, -fx, fy, fz, my, mz, mx)
    if not pontos:
        raise ImportacaoRobotInvalida(f"{tabela.tabela.nome}: tabela sem esforços.")
    por_caso: dict[str, dict[str, tuple[em.PontoDeEsforco, ...]]] = defaultdict(dict)
    for (caso, barra), valores in pontos.items():
        por_caso[caso][barra] = tuple(
            valores[k] for k in sorted(valores, key=lambda k: (float(k[0]), k[1] == "direita"))
        )
    return dict(por_caso)


def _ler_reacoes(
    tabela: Selecao,
    unidades: Unidades,
    nos: Mapping[int, tuple[float, float, float]],
    casos: dict[str, dict[str, Any]],
) -> am.ApoiosDoModelo:
    fatores = (
        *_fatores(tabela, COMPONENTES[:3], unidades.forca_reacao, FORCAS),
        *_fatores(tabela, COMPONENTES[3:], unidades.momento_reacao, MOMENTOS),
    )
    _recusar_extremos(tabela)
    reacoes: dict[str, dict[int, am.ReacaoNoNo]] = defaultdict(dict)
    for numero, linha in tabela.registros():
        with _na_linha(tabela, numero):
            if ID_REACAO.nome in linha:
                identificacao = _texto(linha[ID_REACAO.nome])
                chave = _chave(identificacao)
                if chave.startswith(
                    (
                        "soma",
                        "sum",
                        "total",
                        "verificar",
                        "verification",
                        "precision",
                        "precisao",
                        "residuo",
                        "residuum",
                        "check",
                        "caso",
                        "case",
                    )
                ):
                    continue
                id_no, id_caso = _separar_identificacao(identificacao, 2)
            else:
                id_no, id_caso = linha["Nó"], linha["Caso"]
                if _chave(id_no) in {"soma", "sum", "total"}:
                    continue
            no = _inteiro(id_no)
            if no not in nos:
                raise ValueError(f"nó de apoio {no} ausente da tabela de nós")
            caso = _caso_do_resultado(id_caso, None, casos)
            if caso is None:
                continue
            if no in reacoes[caso]:
                raise ValueError(f"reação repetida para o nó {no} no caso {caso}")
            fx, fy, fz, mx, my, mz = (
                _numero(linha[c], unidades) * f * 1000
                for c, f in zip(COMPONENTES, fatores, strict=True)
            )
            reacoes[caso][no] = am.ReacaoNoNo(no, nos[no], (fx, fy, fz), (mx, my, mz))
    if not reacoes:
        raise ImportacaoRobotInvalida(f"{tabela.tabela.nome}: tabela sem reações.")
    return am.ApoiosDoModelo(
        {
            codigo: am.ApoiosDoCaso(
                codigo, casos[codigo]["nome"], tabela.tabela.nome, tuple(linhas.values())
            )
            for codigo, linhas in reacoes.items()
        }
    )


def modelo_do_projeto(projeto: Mapping[str, Any]) -> Mapping[str, Any]:
    modelo = projeto.get(CAMPO)
    return modelo if isinstance(modelo, Mapping) else {}


def dados_do_modelo(modelo: Mapping[str, Any]) -> em.EsforcosDoModelo:
    dados = em.de_dicionario(modelo.get("esforcos"))
    membros = {
        barra: replace(cfg, eixo_forte="") if barra in modelo.get("eixos_pendentes", ()) else cfg
        for barra, cfg in dados.membros.items()
    }
    return replace(dados, membros=membros)


def com_configuracao(modelo: Mapping[str, Any], dados: em.EsforcosDoModelo) -> dict[str, Any]:
    return {
        **modelo,
        "esforcos": em.para_dicionario(dados, preservar_precisao=True),
        "eixos_pendentes": [b for b, cfg in dados.membros.items() if not cfg.eixo_forte],
    }


def _dados_do_memorial(tabelas: Mapping[str, Selecao], unidades: Unidades) -> dict[str, Any]:
    """Cargas lançadas e condições de apoio (tabelas opcionais do relatório), para as figuras e
    as premissas do memorial. Tabela ilegível fica de fora sem impedir a importação."""
    from core import robot_cargas as rc

    saida: dict[str, Any] = {}
    if "Cargas" in tabelas:
        linhas = [linha for _, linha in tabelas["Cargas"].registros()]
        saida["cargas"] = rc.ler_cargas(linhas, decimal_virgula=unidades.decimal_virgula)
    apoios = [linha for _, linha in tabelas["Apoios"].registros()] if "Apoios" in tabelas else []
    nos = [linha for _, linha in tabelas["Nós"].registros()]
    lidos = rc.ler_apoios(nos, apoios)
    if lidos["nos"] or lidos["condicoes"]:
        saida["apoios_robot"] = lidos
    return saida


def importar(
    tabelas: Mapping[str, Selecao],
    unidades: Unidades,
    nome: str,
    revisao: str,
    *,
    anterior: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    nome, revisao = nome.strip(), revisao.strip()
    if not nome or not revisao:
        raise ImportacaoRobotInvalida("Informe o nome e a revisão do modelo do Robot.")
    _validar_selecoes(tabelas)
    assinatura = assinatura_da_remessa(tabelas, unidades, nome, revisao)
    anterior = anterior or {}
    do_memorial = _dados_do_memorial(tabelas, unidades)
    if anterior.get("assinatura") == assinatura:
        return {**anterior, **do_memorial}
    nos, nos_apoiados = _ler_nos(tabelas["Nós"], unidades)
    barras, corpos, configuracoes = _ler_barras(tabelas["Barras"], unidades, nos)
    casos = _ler_casos(tabelas, unidades)
    esforcos = _ler_esforcos(tabelas["Esforços"], unidades, corpos, barras, casos)
    superpostas = _por_superposicao(casos, esforcos)
    reacoes = _reacoes_por_superposicao(
        casos, _ler_reacoes(tabelas["Reações"], unidades, nos, casos)
    )
    deslocamentos = (
        _ler_deslocamentos(tabelas["Deslocamentos"], unidades, nos, casos)
        if "Deslocamentos" in tabelas
        else {}
    )
    deflexoes, envoltorias_das_deflexoes = (
        _ler_deflexoes(tabelas["Deflexões"], unidades, corpos, barras, casos)
        if "Deflexões" in tabelas
        else ({}, {})
    )
    _soma_de_vetores(casos, deslocamentos, 1)
    if not so_maximos_da_barra(deflexoes):
        # O máximo de cada caso cai num ponto diferente da barra: somar máximos não é a deflexão
        # da combinação. Sem pontos de divisão, a flecha vem das envoltórias do Robot.
        _soma_de_vetores(casos, deflexoes, 2)
    envoltorias = [f"{k} · {c['nome']}" for k, c in casos.items() if c["tipo"] == ENVOLTORIA]
    casos = {k: c for k, c in casos.items() if c["tipo"] != ENVOLTORIA}
    mesmo_modelo = anterior.get("nome") == nome
    dados_anteriores = dados_do_modelo(anterior) if mesmo_modelo else em.EsforcosDoModelo()
    if mesmo_modelo:
        for barra in configuracoes.keys() & dados_anteriores.membros.keys():
            ficha = barras[barra]
            if ficha != anterior.get("barras", {}).get(barra):
                continue
            if any(list(nos[n]) != anterior.get("nos", {}).get(str(n)) for n in ficha["nos"]):
                continue
            configuracoes[barra] = dados_anteriores.membros[barra]
        for codigo, caso in casos.items():
            previo = anterior.get("casos", {}).get(codigo, {})
            if (caso["nome"], caso["tipo"]) == (previo.get("nome"), previo.get("tipo")):
                caso["codigo_plano"] = previo.get("codigo_plano", "")
                if caso["analise_robot"] == previo.get("analise_robot"):
                    caso["analise"] = caso["analise"] or previo.get("analise", "")
                if caso["definicao"] == previo.get("definicao"):
                    caso["estado"] = caso["estado"] or previo.get("estado", "")
    comprimentos_do_robot = (
        _ler_membros(tabelas["Membros"], unidades, configuracoes) if "Membros" in tabelas else []
    )
    data = em.agora()
    dados = em.EsforcosDoModelo(
        casos={
            codigo: em.CasoImportado(
                codigo,
                casos[codigo]["nome"],
                tabelas["Esforços"].tabela.nome,
                data,
                tabelas["Esforços"].tabela.assinatura,
                membros,
            )
            for codigo, membros in esforcos.items()
        },
        membros=configuracoes,
        eixo_vertical="Z",
        parametros=dados_anteriores.parametros,
        norma=dados_anteriores.norma,
    )
    origem = anterior.get("origem_combinacoes")
    if origem not in (ROBOT, TOOLKIT):
        origem = ROBOT if any(casos[k]["tipo"] == "Combinações" for k in esforcos) else TOOLKIT
    return com_configuracao(
        {
            "nome": nome,
            "revisao": revisao,
            "assinatura": assinatura,
            "data": data,
            "origem_combinacoes": origem,
            "relatorio": anterior.get("relatorio", {})
            if anterior.get("nome") == nome and anterior.get("revisao") == revisao
            else {},
            "arquivos": {
                tipo: {"tabela": s.tabela.nome, "sha256": s.tabela.assinatura}
                for tipo, s in tabelas.items()
            },
            "unidades": vars(unidades),
            "nos": {str(n): list(p) for n, p in nos.items()},
            "nos_apoiados": nos_apoiados,
            "barras": barras,
            "casos": casos,
            "envoltorias_ignoradas": envoltorias,
            "combinacoes_por_superposicao": superpostas,
            "comprimentos_do_robot": comprimentos_do_robot,
            "deslocamentos": deslocamentos,
            "deflexoes": deflexoes,
            "deflexoes_envoltorias": envoltorias_das_deflexoes,
            "reacoes": am.para_dicionario(reacoes),
            **do_memorial,
            "geometria": ld.para_dicionario(
                ld.GeometriaDoModelo(
                    tuple(corpos.values()),
                    tabelas["Barras"].tabela.nome,
                    data,
                    nome,
                    revisao,
                )
            ),
        },
        dados,
    )


def tabela_dos_casos(modelo: Mapping[str, Any]) -> dict[str, Any]:
    """Casos e combinações do Robot para o memorial; as componentes de uma combinação
    automática (ELU/1, ELU/2…) ficam resumidas na linha da família."""
    casos = modelo.get("casos", {})
    componentes: dict[str, list[str]] = defaultdict(list)
    for codigo in casos:
        if "/" in codigo:
            componentes[codigo.split("/")[0]].append(codigo)
    linhas = []
    for codigo, c in casos.items():
        if "/" in codigo and codigo.split("/")[0] in casos:
            continue
        if c["tipo"] == "Casos":
            tipo = "Caso simples"
        elif c.get("automatica"):
            n = len(componentes.get(codigo, ()))
            tipo = f"Combinação automática ({n} componentes)" if n else "Combinação automática"
        else:
            tipo = "Combinação"
        linhas.append(
            [
                codigo,
                c.get("legenda") or "—",
                c["nome"],
                c.get("natureza") or "—",
                tipo,
                c.get("estado") or "—",
                c.get("analise") or c.get("analise_robot") or "—",
            ]
        )
    legenda = f"Casos e combinações do modelo {modelo['nome']}, revisão {modelo['revisao']} (Autodesk Robot)."
    ignoradas = modelo.get("envoltorias_ignoradas") or []
    if ignoradas:
        legenda += f" Envoltórias do Robot não usadas na verificação: {', '.join(ignoradas)}."
    return {
        "legenda": legenda,
        "cabecalhos": ["ID", "Legenda", "Nome", "Natureza", "Tipo", "Estado-limite", "Análise"],
        "linhas": linhas,
        "larguras": [600, 900, 2200, 1700, 1500, 1060, 1400],
        "fonte": 7.2,
    }


def tabela_das_combinacoes(modelo: Mapping[str, Any]) -> dict[str, Any] | None:
    """Definição de cada combinação do Robot (ELU/1 = 1,25·PP + …) para o memorial."""
    casos = modelo.get("casos", {})
    linhas = []
    for codigo, c in casos.items():
        fatores = c.get("componentes") or {}
        if c["tipo"] != "Combinações" or not fatores:
            continue
        termos = " + ".join(
            f"{f:.2f}".replace(".", ",") + f" × {casos[k].get('legenda') or casos[k]['nome']}"
            for k, f in fatores.items()
        )
        origem = "Soma dos casos simples" if c.get("por_superposicao") else "Esforços do Robot"
        linhas.append([c["nome"] or codigo, c.get("estado") or "—", termos, origem])
    if not linhas:
        return None
    return {
        "legenda": "Combinações do Autodesk Robot e seus fatores. Em análise linear, os esforços "
        "de cada combinação são a soma dos casos simples multiplicados pelos fatores.",
        "cabecalhos": ["Combinação", "Estado-limite", "Definição", "Esforços"],
        "linhas": linhas,
        "larguras": [1100, 1300, 5160, 1800],
        "fonte": 7.0,
    }


def contexto(modelo: Mapping[str, Any]) -> dict[str, str]:
    relatorio = modelo.get("relatorio", {})
    origem = {
        "modelo_robot": str(modelo["nome"]),
        "revisao_modelo_robot": str(modelo["revisao"]),
        "assinatura_remessa_robot": str(modelo["assinatura"]),
        "tabelas_robot": ", ".join(a["tabela"] for a in modelo["arquivos"].values()),
        "unidades_robot": "Coordenadas em m, esforços em kN e kN·m, posição em x/L.",
    }
    if relatorio:
        origem["relatorio_robot"] = (
            f"{relatorio['codigo']} · {relatorio['titulo']} · revisão {relatorio['revisao']}"
        )
    return origem


def atualizar_casos(
    modelo: Mapping[str, Any],
    ajustes: Mapping[str, Mapping[str, str]],
    origem: str,
) -> dict[str, Any]:
    if origem not in (ROBOT, TOOLKIT):
        raise ImportacaoRobotInvalida("Escolha a origem das combinações.")
    casos = {}
    for codigo, caso in modelo["casos"].items():
        # A componente de uma combinação automática (ELU/4) segue a linha da família (ELU).
        ajuste = ajustes.get(codigo) or ajustes.get(codigo.split("/")[0], {})
        analise = ajuste.get("analise", caso["analise"])
        estado = ajuste.get("estado", caso["estado"]) if caso["tipo"] == "Combinações" else ""
        if analise not in ANALISES or estado not in ("", *comb.TODOS_OS_ESTADOS):
            raise ImportacaoRobotInvalida(
                f"Caso {codigo}: tipo de análise ou estado-limite inválido."
            )
        casos[codigo] = {
            **caso,
            "analise": analise,
            "estado": estado,
            "codigo_plano": ajuste.get("codigo_plano", caso["codigo_plano"])
            if caso["tipo"] == "Casos"
            else "",
        }
    return {**modelo, "origem_combinacoes": origem, "casos": casos}


def _pontos(
    dados: em.EsforcosDoModelo,
    barra: str,
    codigo: str,
) -> dict[tuple[str, str], em.PontoDeEsforco]:
    caso = dados.casos.get(codigo)
    pontos = caso.membros.get(barra, ()) if caso else ()
    if not {"0", "1"} <= {p.elemento for p in pontos}:
        raise ImportacaoRobotInvalida(
            f"Barra {barra}, caso {codigo}: faltam esforços nas extremidades (x/L = 0 e 1)."
        )
    return {p.chave: p for p in pontos}


def _rotulo_ponto(chave: tuple[str, str]) -> str:
    posicao, lado = chave
    return f"x/L = {posicao}" + (f" ({lado})" if lado else "")


def _combinacoes_robot(
    modelo: Mapping[str, Any], dados: em.EsforcosDoModelo, estados: Sequence[str]
):
    casos = modelo["casos"]
    familias = {c.split("/")[0] for c in dados.casos if "/" in c}
    combinacoes = {
        codigo: caso
        for codigo, caso in casos.items()
        if caso["tipo"] == "Combinações" and (codigo not in familias or codigo in dados.casos)
    }
    sem_estado = [codigo for codigo, caso in combinacoes.items() if not caso["estado"]]
    if not any(e.startswith("ELS") for e in estados):
        # Uma combinação automática "ELS" não classificada não pode ser ELU: não trava o ELU.
        sem_estado = [
            codigo
            for codigo in sem_estado
            if not (
                casos[codigo].get("automatica")
                and _rotulo(casos[codigo]["nome"]).startswith(("els", "sls"))
            )
        ]
    if sem_estado:
        rotulos = dict.fromkeys(
            casos.get(c.split("/")[0], casos[c])["nome"] if casos[c].get("automatica") else c
            for c in sem_estado
        )
        raise ImportacaoRobotInvalida(
            f"Classifique o estado-limite das combinações {', '.join(str(r) for r in rotulos)}."
        )
    escolhidas = {codigo: caso for codigo, caso in combinacoes.items() if caso["estado"] in estados}
    ausentes = [e for e in estados if all(c["estado"] != e for c in escolhidas.values())]
    if ausentes:
        raise ImportacaoRobotInvalida(f"Faltam combinações do Robot para {', '.join(ausentes)}.")
    sem_analise = [codigo for codigo, caso in escolhidas.items() if not caso["analise"]]
    if sem_analise:
        raise ImportacaoRobotInvalida(
            f"Confirme o tipo de análise das combinações {', '.join(sem_analise)}."
        )
    nomes = {
        codigo: f"Robot {codigo}" + (f" · {caso['nome']}" if caso["nome"] else "")
        for codigo, caso in escolhidas.items()
    }
    resultados = {
        barra: tuple(
            (nomes[codigo], _rotulo_ponto(chave), ponto.vetor())
            for codigo in escolhidas
            for chave, ponto in _pontos(dados, barra, codigo).items()
        )
        for barra in modelo["barras"]
    }
    segunda_ordem = frozenset(
        nomes[c] for c, v in escolhidas.items() if v["analise"] == SEGUNDA_ORDEM
    )
    return em.PreparoDasCombinacoes(
        tuple(escolhidas),
        tuple(nomes.values()),
        (),
        (),
        resultados,
        "Combinações calculadas no Robot",
        segunda_ordem,
    )


def _combinacoes_toolkit(
    modelo: Mapping[str, Any],
    dados: em.EsforcosDoModelo,
    plano: pc.PlanoDeCargas,
    estados: Sequence[str],
) -> em.PreparoDasCombinacoes:
    lista = pc.combinacoes(plano, estados)
    ausentes = [e for e in estados if all(c.estado_limite != e for c in lista)]
    if ausentes or not lista:
        raise ImportacaoRobotInvalida(
            f"O Plano de cargas precisa gerar combinações para {', '.join(ausentes or estados)}."
        )
    exigidos = {codigo for c in lista for codigo, f in c.fatores.items() if f != 0}
    vinculos: dict[str, str] = {}
    for codigo, caso in modelo["casos"].items():
        codigo_plano = caso["codigo_plano"]
        if caso["tipo"] != "Casos" or codigo_plano not in exigidos:
            continue
        if codigo_plano in vinculos:
            raise ImportacaoRobotInvalida(
                f"Há mais de um caso do Robot vinculado a {codigo_plano}."
            )
        if caso["analise"] != LINEAR:
            raise ImportacaoRobotInvalida(
                f"Caso {codigo} ({codigo_plano}): a superposição exige análise linear."
            )
        vinculos[codigo_plano] = codigo
    falta = exigidos - vinculos.keys()
    if falta:
        raise ImportacaoRobotInvalida(
            f"Vincule os casos do Robot a {', '.join(sorted(falta))} no Plano de cargas."
        )

    nomes = tuple(ex.nome_da_combinacao(c, len(lista)) for c in lista)
    resultados = {}
    for barra in modelo["barras"]:
        pontos = {codigo: _pontos(dados, barra, bruto) for codigo, bruto in vinculos.items()}
        valores: list[em.Combinado] = []
        for nome, combinacao in zip(nomes, lista, strict=True):
            participantes = [(codigo, f) for codigo, f in combinacao.fatores.items() if f]
            if not participantes:
                continue
            base = pontos[participantes[0][0]]
            for codigo, _ in participantes:
                if pontos[codigo].keys() != base.keys():
                    raise ImportacaoRobotInvalida(
                        f"Barra {barra}, {nome}: as posições ou lados do corte do caso "
                        f"{vinculos[codigo]} ({codigo}) diferem dos demais casos."
                    )
            for chave in base:
                vetores = [(f, pontos[codigo][chave].vetor()) for codigo, f in participantes]
                valor = tuple(math.fsum(f * v[i] for f, v in vetores) for i in range(6))
                valores.append((nome, _rotulo_ponto(chave), valor))
        resultados[barra] = tuple(valores)
    return em.PreparoDasCombinacoes(
        tuple(k for k in plano.codigos if k in exigidos),
        nomes,
        (),
        (),
        resultados,
        "Combinações do Plano de cargas aplicadas aos casos do Robot",
    )


def preparar_combinacoes(
    modelo: Mapping[str, Any],
    dados: em.EsforcosDoModelo,
    plano: pc.PlanoDeCargas,
    estados: Sequence[str],
) -> em.PreparoDasCombinacoes:
    if not estados:
        raise ImportacaoRobotInvalida("Selecione pelo menos um estado-limite.")
    if modelo["origem_combinacoes"] == ROBOT:
        return _combinacoes_robot(modelo, dados, estados)
    return _combinacoes_toolkit(modelo, dados, plano, estados)
