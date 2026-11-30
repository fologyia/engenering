"""Núcleo de reconhecimento da remessa do Autodesk Robot: o que a pessoa enviou, sem perguntar.

A pessoa arrasta o relatório (RTF, HTML, TXT, XLSX, CSV) e cola as tabelas que copiou do Robot,
uma de cada vez ou todas juntas, num campo só. Este módulo:

1. **separa** uma colagem com várias tabelas em tabelas avulsas, pelo cabeçalho de cada uma;
2. **reconhece** o tipo de cada tabela (nós, barras, casos, definição das combinações, forças,
   reações, deslocamentos, deflexões, membros) pelo cabeçalho e pelo conteúdo — o campo em que
   foi colada não importa;
3. **escolhe** a melhor fonte de cada tipo quando ela vem mais de uma vez (o relatório e a
   colagem): conteúdo igual é a mesma tabela; senão vale a mais completa;
4. **descobre** o separador decimal pelos próprios números;
5. **diagnostica** o que falta ou está na aba errada, com o caminho no Robot para corrigir.

As escolhas viram as ``robot.Selecao`` de sempre, então a importação é a mesma de antes. Sem
Streamlit.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace

from core import robot

#: Ordem e rótulo de cada tipo na lista de conferência.
TIPOS = {
    "Nós": "Nós",
    "Barras": "Barras",
    "Casos": "Casos de carga",
    "Combinações": "Definição das combinações",
    "Esforços": "Forças nas barras",
    "Reações": "Reações",
    "Deslocamentos": "Deslocamentos dos nós",
    "Deflexões": "Deflexões das barras",
    "Membros": "Membros (comprimentos de flambagem)",
    "Cargas": "Cargas lançadas (figuras do memorial)",
    "Apoios": "Condições de apoio",
}
OBRIGATORIOS = ("Nós", "Barras", "Casos", "Esforços", "Reações")

#: Onde achar cada tabela no Robot (para a dica de quem ainda não a enviou).
ONDE_NO_ROBOT = {
    "Nós": "Geometria → Tabelas → Nós (ou o relatório completo em RTF).",
    "Barras": "Geometria → Tabelas → Barras (ou o relatório completo em RTF).",
    "Casos": "Cargas → Tabela de cargas, aba Informações (ou o relatório completo em RTF).",
    "Combinações": "Cargas → Combinações de tabela: copie a coluna Definição (ELU/1 = 1*1.25 + …).",
    "Esforços": "Resultados → Forças, aba Valores, pontos de divisão n = 5: Ctrl+A e Ctrl+C.",
    "Reações": "Resultados → Reações, aba Valores, eixos globais (ou o relatório completo).",
    "Deslocamentos": "Resultados → Deslocamentos, aba Valores (para o deslocamento horizontal).",
    "Deflexões": "Resultados → Deflexões, aba Valores, com as envoltórias ELS+ e ELS− (para a "
    "flecha das vigas).",
    "Membros": "Relatório completo: Membros - definição (Ly e Lz de cada barra).",
    "Cargas": "Relatório completo: tabela de cargas (para o memorial desenhar cada carregamento).",
    "Apoios": "Relatório completo: Apoios (para o memorial dizer se as bases são rotuladas ou "
    "engastadas).",
}

OK = "ok"
FALTA = "falta"
OPCIONAL = "opcional"
ATENCAO = "atencao"
RECUSADA = "recusada"


@dataclass(frozen=True)
class Reconhecida:
    """Uma tabela com o tipo que ela é, a linha do cabeçalho e as colunas."""

    tabela: robot.Tabela
    tipo: str
    cabecalho: int  # linha do cabeçalho, a partir de 1
    colunas: Mapping[str, int]
    extremos: bool = False  # aba Envoltória/Extremos (>> e <<): não serve

    @property
    def linhas_de_dados(self) -> int:
        return sum(1 for linha in self.tabela.linhas[self.cabecalho :] if any(_t(c) for c in linha))

    @property
    def conteudo(self) -> tuple[tuple[str, ...], ...]:
        return tuple(
            tuple(_t(c) for c in linha)
            for linha in self.tabela.linhas[self.cabecalho - 1 :]
            if any(_t(c) for c in linha)
        )

    def selecao(self) -> robot.Selecao:
        return robot.Selecao(self.tabela, self.cabecalho, dict(self.colunas))


@dataclass(frozen=True)
class ItemDaConferencia:
    tipo: str
    rotulo: str
    estado: str  # OK, FALTA, OPCIONAL, ATENCAO, RECUSADA
    fonte: str = ""
    linhas: int = 0
    mensagem: str = ""


@dataclass(frozen=True)
class Remessa:
    """O que foi reconhecido de tudo o que a pessoa enviou."""

    escolhidas: Mapping[str, Reconhecida]
    alternativas: Mapping[str, tuple[Reconhecida, ...]]
    ignoradas: tuple[str, ...]  # tabelas do relatório que a importação não usa
    conferencia: tuple[ItemDaConferencia, ...]
    decimal_virgula: bool = True
    avisos: tuple[str, ...] = field(default_factory=tuple)

    @property
    def completa(self) -> bool:
        return all(i.estado not in (FALTA, RECUSADA) for i in self.conferencia)

    def selecoes(self) -> dict[str, robot.Selecao]:
        return {tipo: r.selecao() for tipo, r in self.escolhidas.items()}


def _t(valor: object) -> str:
    return str(valor).strip() if valor is not None else ""


def _cabecalhos(linha: Sequence[object]) -> set[str]:
    return {robot._cabecalho(c) for c in linha}


# ---------------------------------------------------------------------------------------------
# 2. Reconhecer o tipo de uma linha de cabeçalho
# ---------------------------------------------------------------------------------------------
def _tipo_do_cabecalho(linha: Sequence[object]) -> tuple[str, dict[str, int]] | None:
    """O tipo que o cabeçalho descreve, com as colunas; ``None`` quando não é cabeçalho do Robot.

    Um cabeçalho pode servir a mais de um esquema (a tabela de casos também tem a coluna Caso das
    combinações): vale o tipo cujos campos obrigatórios estão todos e que reconhece mais colunas,
    com as regras que separam os parecidos.
    """
    if not any(_t(c) for c in linha):
        return None
    chaves = _cabecalhos(linha)
    candidatos = []
    for tipo in robot.ESQUEMAS:
        colunas = robot.colunas_sugeridas(tipo, linha)
        if robot.campos_obrigatorios(tipo, colunas) - colunas.keys():
            continue
        if tipo == "Casos" and chaves & {
            "definicao",
            "definition",
            "tipodecombinacao",
            "combinationtype",
        }:
            continue
        if tipo == "Combinações" and not (
            {"Definição", "Estado-limite", "Fator", "Caso base"} & colunas.keys()
            or "combin" in _t(linha[0]).casefold()
        ):
            continue
        if tipo == "Casos" and not ({"Nome", "Análise", "Natureza"} & colunas.keys()):
            continue
        candidatos.append((len(colunas), tipo, colunas))
    if not candidatos:
        return None
    # Mais colunas reconhecidas vence; no empate, a tabela de casos (que é a mais específica).
    _, tipo, colunas = max(candidatos, key=lambda c: (c[0], c[1] == "Casos"))
    return tipo, colunas


def reconhecer(tabela: robot.Tabela) -> list[Reconhecida]:
    """Os trechos reconhecíveis de uma tabela: uma colagem pode trazer várias tabelas seguidas,
    cada uma começando pelo seu cabeçalho."""
    linhas = tabela.linhas
    inicios: list[tuple[int, str, dict[str, int]]] = []
    for indice, linha in enumerate(linhas[:5000]):
        achado = _tipo_do_cabecalho(linha)
        if achado and (not inicios or _linha_de_dados_vazia(linhas, indice, inicios)):
            inicios.append((indice, *achado))
    saida = []
    for k, (inicio, tipo, colunas) in enumerate(inicios):
        fim = inicios[k + 1][0] if k + 1 < len(inicios) else len(linhas)
        trecho = linhas[inicio:fim]
        if len(inicios) > 1:
            nome = f"{tabela.nome} · {TIPOS.get(tipo, tipo).lower()}"
            assinatura = hashlib.sha256(repr(trecho).encode()).hexdigest()
            parte = robot.Tabela(nome, assinatura, tuple(trecho))
            cabecalho = 1
        else:
            parte, cabecalho = tabela, inicio + 1
        saida.append(
            Reconhecida(parte, tipo, cabecalho, colunas, extremos=robot.de_extremos(parte))
        )
    return saida


def _linha_de_dados_vazia(
    linhas: Sequence[Sequence[object]],
    indice: int,
    inicios: Sequence[tuple[int, str, dict[str, int]]],
) -> bool:
    """Um novo cabeçalho só abre outra tabela se não for a repetição do cabeçalho da atual
    (o relatório repete o cabeçalho a cada página)."""
    anterior = linhas[inicios[-1][0]]
    return tuple(_t(c) for c in linhas[indice]) != tuple(_t(c) for c in anterior)


# ---------------------------------------------------------------------------------------------
# 1. Separar colagens; 3. escolher; 4. decimal; 5. diagnóstico
# ---------------------------------------------------------------------------------------------
def tabelas_coladas(textos: Sequence[str]) -> list[robot.Tabela]:
    """Cada colagem lida como texto tabular (tabulação, ponto e vírgula ou vírgula)."""
    saida = []
    for n, texto in enumerate(textos, 1):
        if not texto.strip():
            continue
        try:
            lidas = robot.ler_tabelas(f"Colagem {n}.tsv", texto.encode("utf-8"))
            # O nome que a pessoa vê na lista de conferência: "Colagem 2", sem a extensão.
            saida.extend(replace(t, nome=f"Colagem {n}") for t in lidas)
        except robot.ImportacaoRobotInvalida:
            continue
    return saida


_VIRGULA = re.compile(r"^-?\d+,\d+$")
_PONTO = re.compile(r"^-?\d+\.\d+$")


def _decimal_virgula(reconhecidas: Sequence[Reconhecida]) -> bool:
    virgula = ponto = 0
    for r in reconhecidas:
        if r.tipo == "Combinações":
            continue  # a definição (1*1.25) usa ponto em qualquer idioma
        for linha in r.tabela.linhas[r.cabecalho : r.cabecalho + 200]:
            for c in linha:
                texto = _t(c).rstrip("<>")
                virgula += bool(_VIRGULA.match(texto))
                ponto += bool(_PONTO.match(texto))
    return virgula >= ponto


def _melhor(candidatas: Sequence[Reconhecida]) -> tuple[Reconhecida, tuple[Reconhecida, ...]]:
    """A fonte de um tipo: fora a aba de extremos; conteúdo igual é a mesma tabela; senão a mais
    completa e, no empate, a enviada por último (a colagem que corrige o relatório)."""
    uteis = [r for r in candidatas if not r.extremos and r.linhas_de_dados > 0] or list(candidatas)
    unicas: dict[tuple[tuple[str, ...], ...], Reconhecida] = {}
    for r in uteis:
        unicas[r.conteudo] = r  # a última com o mesmo conteúdo fica
    ordem = list(unicas.values())
    melhor = max(enumerate(ordem), key=lambda kv: (kv[1].linhas_de_dados, kv[0]))[1]
    return melhor, tuple(r for r in ordem if r is not melhor)


def _casos_dos_esforcos(r: Reconhecida) -> tuple[set[str], int]:
    """Os identificadores de caso e o maior número de pontos por barra na tabela de forças."""
    coluna = r.colunas.get(robot.ID_ESFORCO.nome)
    casos: set[str] = set()
    pontos: dict[str, set[str]] = {}
    if coluna is None:
        return casos, 0
    for linha in r.tabela.linhas[r.cabecalho :]:
        if coluna >= len(linha):
            continue
        partes = re.split(r"\s*/\s+", _t(linha[coluna]), maxsplit=2)
        if len(partes) != 3:
            continue
        casos.add(partes[2])
        pontos.setdefault(partes[0], set()).add(partes[1])
    return casos, max((len(p) for p in pontos.values()), default=0)


def analisar(tabelas: Sequence[robot.Tabela], forcar: Mapping[str, str] | None = None) -> Remessa:
    """Reconhece tudo o que veio e monta a remessa.

    ``forcar`` (tipo → nome da tabela) é a escolha manual dos ajustes avançados.
    """
    reconhecidas: list[Reconhecida] = []
    ignoradas: list[str] = []
    for tabela in tabelas:
        partes = reconhecer(tabela)
        if partes:
            reconhecidas.extend(partes)
        elif tabela.linhas:
            ignoradas.append(tabela.nome)
    por_tipo: dict[str, list[Reconhecida]] = {}
    for r in reconhecidas:
        por_tipo.setdefault(r.tipo, []).append(r)
    escolhidas: dict[str, Reconhecida] = {}
    alternativas: dict[str, tuple[Reconhecida, ...]] = {}
    for tipo, candidatas in por_tipo.items():
        melhor, outras = _melhor(candidatas)
        pedida = (forcar or {}).get(tipo)
        if pedida:
            manual = next((r for r in candidatas if r.tabela.nome == pedida), None)
            if manual is not None:
                outras = tuple(r for r in (melhor, *outras) if r is not manual)
                melhor = manual
        if melhor.linhas_de_dados == 0:
            continue  # o relatório traz a tabela de combinações manuais vazia: não conta
        escolhidas[tipo] = melhor
        alternativas[tipo] = outras

    conferencia = []
    avisos = []
    for tipo, rotulo in TIPOS.items():
        r = escolhidas.get(tipo)
        if r is None:
            estado = FALTA if tipo in OBRIGATORIOS else OPCIONAL
            conferencia.append(
                ItemDaConferencia(tipo, rotulo, estado, mensagem=ONDE_NO_ROBOT[tipo])
            )
            continue
        if r.extremos:
            conferencia.append(
                ItemDaConferencia(
                    tipo,
                    rotulo,
                    RECUSADA,
                    r.tabela.nome,
                    r.linhas_de_dados,
                    "É a aba Envoltória/Extremos (valores com >> e <<). " + ONDE_NO_ROBOT[tipo],
                )
            )
            continue
        conferencia.append(ItemDaConferencia(tipo, rotulo, OK, r.tabela.nome, r.linhas_de_dados))

    forcas = escolhidas.get("Esforços")
    if forcas is not None and not forcas.extremos:
        casos, pontos = _casos_dos_esforcos(forcas)
        tem_componentes = any("/" in c for c in casos)
        envoltorias = {c for c in casos if c.endswith(("+", "-")) and not c[:-1].isdigit()}
        if envoltorias and not tem_componentes and "Combinações" not in escolhidas:
            conferencia = [
                ItemDaConferencia(
                    i.tipo,
                    i.rotulo,
                    FALTA,
                    mensagem=(
                        "As forças trazem só as envoltórias ("
                        + ", ".join(sorted(envoltorias))
                        + ") e os casos simples. Cole a definição das combinações: "
                        + ONDE_NO_ROBOT["Combinações"]
                    ),
                )
                if i.tipo == "Combinações"
                else i
                for i in conferencia
            ]
        if 0 < pontos <= 2:
            avisos.append(
                "As forças só trazem as duas pontas de cada barra: o momento do meio do vão fica de "
                "fora. No Robot, Forças → Seleção de valor da barra → Pontos → pontos de divisão n = 5."
            )
    deflexoes = escolhidas.get("Deflexões")
    if deflexoes is not None and not deflexoes.extremos:
        coluna = deflexoes.colunas.get(robot.ID_DEFLEXAO.nome)
        casos_def = {
            _t(linha[coluna]).rpartition("/")[2].strip()
            for linha in deflexoes.tabela.linhas[deflexoes.cabecalho :]
            if coluna is not None and coluna < len(linha) and "/" in _t(linha[coluna])
        }
        if casos_def and not any(c.endswith(("+", "-")) for c in casos_def):
            avisos.append(
                "As deflexões vieram só com o máximo de cada barra por caso, sem as envoltórias: o "
                "máximo de casos diferentes não se soma, então a flecha das combinações fica de fora. "
                "No Robot, inclua ELS+ e ELS− na tabela Deflexões."
            )
    decimal = _decimal_virgula([r for r in escolhidas.values()])
    return Remessa(
        escolhidas, alternativas, tuple(ignoradas), tuple(conferencia), decimal, tuple(avisos)
    )


def proxima_revisao(revisao: str) -> str:
    """A revisão seguinte à anterior: A → B, 0 → 1, R2 → R3; vazio fica A."""
    texto = (revisao or "").strip()
    if not texto:
        return "A"
    if len(texto) == 1 and texto.isalpha() and texto.upper() != "Z":
        return chr(ord(texto) + 1)
    achado = re.search(r"(\d+)$", texto)
    if achado:
        return texto[: achado.start()] + str(int(achado[1]) + 1)
    return texto
