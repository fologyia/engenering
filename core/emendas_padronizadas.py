"""Emendas de pilar padronizadas: todas as emendas do modelo (Robot ou SolidWorks), agrupadas pelo
perfil da coluna, cada grupo com a mesma tala.

**Onde ficam no Robot.** Dois pilares em pé (barras do tipo Pilar, verticais) que se encontram num
nó que não é apoio: o de baixo chega no nó pela ponta de cima e o de cima sai dele pela ponta de
baixo. A base (nó de apoio) não é emenda — é a Placa de base. Os esforços são os das combinações do
Robot (ou do plano) na ponta de baixo do pilar de **cima**, como em "Trazer do modelo", com o B₂ do
tipo Pilar; K·L_x e K·L_y são os da tabela das barras (ou do tipo), e, sem eles, o comprimento da
barra; o N_c,Rd do pilar de cima vem da Flambagem de colunas; a emenda fica no travamento de baixo do
trecho (a = 0, vão da situação b = comprimento da barra de cima).

**No SolidWorks** as emendas e as entradas são as de :mod:`core.emendas_do_modelo`.

**Padronizada.** As emendas com o mesmo par de perfis (de cima / de baixo) formam um grupo. A tala
do grupo é a sugerida por :func:`core.emenda_pilar.sugerir_talas` para a envoltória do grupo (todas
as combinações de todas as emendas, o maior K·L e o maior N_c,Rd, que dá o maior esforço mínimo de
6.1.6.2) e cada emenda é verificada com essa tala, com os próprios esforços.

Sem Streamlit.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, fields, replace
from typing import Any

from core import colunas_do_modelo as cdm
from core import emenda_pilar as ep
from core import emendas_do_modelo as edm
from core import esforcos_modelo as em
from core import leitura_do_modelo as ld
from core import plano_de_cargas as pc
from core import robot
from core import robot_integracao as ri

ORIGEM_ROBOT = "Autodesk Robot"
ORIGEM_SOLIDWORKS = "SolidWorks"

#: O que vem do modelo em cada emenda; o resto (parafuso, talas, tipo de emenda) vem da página.
CAMPOS_DO_MODELO = (
    "perfil_superior", "perfil_inferior", "aco_perfis", "Lx", "Kx", "Ly", "Ky", "a", "vao_b",
    "Nc_Rd_informado", "casos",
)  # fmt: skip
#: As talas (o que a sugestão escolhe).
CAMPOS_DAS_TALAS = (
    "bp", "tp", "nl", "nr", "g", "s", "ep", "ec", "bw", "twp", "nc", "m", "sh", "sv", "ewv",
    "ewc", "x1_u",
)  # fmt: skip


def _n(valor: float, casas: int = 2) -> str:
    return f"{valor:.{casas}f}".replace(".", ",")


# ---------------------------------------------------------------------------------------------
# As emendas do Robot
# ---------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class EmendaDoRobot(edm.EmendaDoModelo):
    """Uma emenda no nó ``no``: ``barra`` é o pilar de cima, ``barra_inferior`` o de baixo e
    ``ponta`` a ponta do pilar de cima que fica no nó ("0" ou "1")."""

    no: int = 0
    ponta: str = "0"

    @property
    def chave(self) -> str:
        return f"robot:{self.no}:{self.barra}"

    @property
    def nome(self) -> str:
        cota = "" if self.cota_m is None else f", cota {_n(self.cota_m)} m"
        return f"Nó {self.no} · barra {self.barra_inferior} → {self.barra}{cota}"


def _vertical(p1: Sequence[float], p2: Sequence[float]) -> bool:
    return abs(p1[2] - p2[2]) > 1e-9 and math.dist(p1[:2], p2[:2]) <= 1e-7


def _apoiados(modelo: Mapping[str, Any]) -> set[int]:
    apoiados = {int(n) for n in modelo.get("nos_apoiados", ())}
    for caso in (modelo.get("reacoes") or {}).get("casos", {}).values():
        apoiados.update(int(p[0]) for p in caso.get("nos", ()))
    return apoiados


def emendas_do_robot(modelo: Mapping[str, Any], dados: em.EsforcosDoModelo) -> list[EmendaDoRobot]:
    """Os nós (fora dos apoios) em que um pilar em pé termina e outro começa."""
    apoiados = _apoiados(modelo)
    chegam: dict[int, list[str]] = {}  # nó → pilares que chegam nele por cima (ponta de cima)
    saem: dict[int, list[tuple[str, str]]] = {}  # nó → (pilar, ponta) que saem dele para cima
    for barra, cfg in dados.membros.items():
        ficha = modelo["barras"].get(barra)
        if cfg.tipo != ld.TIPO_PILAR or ficha is None:
            continue
        n1, n2 = (int(n) for n in ficha["nos"])
        p1, p2 = (modelo["nos"][str(n)] for n in (n1, n2))
        if not _vertical(p1, p2):
            continue
        (de_baixo, ponta), de_cima = ((n1, "0"), n2) if p1[2] < p2[2] else ((n2, "1"), n1)
        saem.setdefault(de_baixo, []).append((barra, ponta))
        chegam.setdefault(de_cima, []).append(barra)
    saida = []
    for no, acima in saem.items():
        abaixo = chegam.get(no, [])
        if no in apoiados or len(acima) != 1 or len(abaixo) != 1:
            continue
        (barra, ponta), inferior = acima[0], abaixo[0]
        p_sup = dados.membros[barra].perfil
        p_inf = dados.membros[inferior].perfil
        saida.append(
            EmendaDoRobot(
                barra,
                0.0,
                p_sup,
                p_inf,
                edm.ORIGEM_TROCA if p_sup != p_inf else edm.ORIGEM_ENCONTRO,
                inferior,
                float(modelo["nos"][str(no)][2]),
                no=no,
                ponta=ponta,
            )  # fmt: skip
        )
    return sorted(saida, key=lambda e: (e.cota_m or 0.0, e.no))


def _eixos(cfg: em.ConfiguracaoDoMembro) -> tuple[int, int]:
    if cfg.eixo_forte not in (em.EIXO_M1, em.EIXO_M2):
        raise robot.ImportacaoRobotInvalida("confirme o eixo forte da barra em Enviar do Robot")
    return (2, 3) if cfg.eixo_forte == em.EIXO_M1 else (1, 4)


def casos_no_robot(
    modelo: Mapping[str, Any],
    dados: em.EsforcosDoModelo,
    plano: pc.PlanoDeCargas,
    emenda: EmendaDoRobot,
    estados: Sequence[str],
) -> tuple[ep.CasoEsforco, ...]:
    """N (+ compressão), M_x, V e M_y de cada combinação na ponta de baixo do pilar de cima, nos
    eixos da seção (como "Trazer do modelo" da página)."""
    iv, im = _eixos(dados.membros[emenda.barra])
    casos = []
    for estado in estados:
        for s in ri.selecionar(modelo, dados, plano, emenda.barra, emenda.ponta, "", estado):
            v = s.vetor
            casos.append(ep.CasoEsforco(s.combinacao, -v[0], v[im], v[iv], v[7 - im]))
    return tuple(casos)


def montar_do_robot(
    modelo: Mapping[str, Any],
    dados: em.EsforcosDoModelo,
    plano: pc.PlanoDeCargas,
    emenda: EmendaDoRobot,
    estados: Sequence[str],
    padrao: ep.EntradaEmenda,
) -> edm.EmendaMontada:
    faltam = [p for p in (emenda.perfil_superior, emenda.perfil_inferior) if p not in ep.PERFIS]
    if faltam:
        return edm.EmendaMontada(
            emenda, None,
            motivo="perfil fora das famílias da Emenda de pilar (W, HP e U): " + ", ".join(
                p or "sem perfil na tabela das barras" for p in faltam),
        )  # fmt: skip
    if ep.PERFIS[emenda.perfil_superior].familia != ep.PERFIS[emenda.perfil_inferior].familia:
        return edm.EmendaMontada(emenda, None, motivo="os dois pilares são de famílias diferentes")
    try:
        casos = casos_no_robot(modelo, dados, plano, emenda, estados)
    except robot.ImportacaoRobotInvalida as falha:
        return edm.EmendaMontada(emenda, None, motivo=str(falha))
    if not casos:
        return edm.EmendaMontada(emenda, None, motivo="nenhuma combinação no estado-limite")
    cfg = dados.membros[emenda.barra]
    tipo = dados.parametros_do_tipo(ld.TIPO_PILAR)
    n1, n2 = modelo["barras"][emenda.barra]["nos"]
    comprimento = math.dist(modelo["nos"][str(n1)], modelo["nos"][str(n2)])
    lx = cfg.lx_m or tipo.lx_m or comprimento
    ly = cfg.ly_m or tipo.ly_m or comprimento
    notas = []
    aco = cfg.aco or tipo.aco
    if aco not in ep.ACOS:
        notas.append(f"Aço {aco} fora da lista da emenda: usei {padrao.aco_perfis}.")
        aco = padrao.aco_perfis
    nc_rd = edm.nc_rd_do_pilar(
        emenda.perfil_superior, ep.ACOS[aco][0], lx * 1000, ly * 1000, dados.norma
    )
    if nc_rd is None:
        notas.append("Sem o N_c,Rd da Flambagem de colunas: vale a estimativa da Emenda de pilar.")
    notas.append(
        f"K·L_x = {_n(lx)} m e K·L_y = {_n(ly)} m "
        + ("da tabela das barras" if cfg.lx_m or tipo.lx_m else "(comprimento da barra de cima)")
        + "; emenda no nó, no travamento de baixo do trecho (a = 0)."
    )
    entrada = replace(
        padrao,
        perfil_superior=emenda.perfil_superior, perfil_inferior=emenda.perfil_inferior,
        aco_perfis=aco, Lx=lx * 1000, Kx=1.0, Ly=ly * 1000, Ky=1.0, a=0.0,
        vao_b=comprimento * 1000, Nc_Rd_informado=nc_rd, casos=casos,
    )  # fmt: skip
    return edm.EmendaMontada(emenda, entrada, tuple(notas))


# ---------------------------------------------------------------------------------------------
# As emendas do projeto (Robot ou SolidWorks)
# ---------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class EmendasDoProjeto:
    origem: str  # ORIGEM_ROBOT, ORIGEM_SOLIDWORKS ou "" (sem modelo)
    montadas: tuple[edm.EmendaMontada, ...] = ()
    avisos: tuple[str, ...] = ()
    motivo: str = ""  # por que não há emendas

    @property
    def com_entrada(self) -> list[edm.EmendaMontada]:
        return [m for m in self.montadas if m.entrada is not None]


def emendas_do_projeto(
    projeto: Mapping[str, Any] | None,
    estados: Sequence[str],
    padrao: ep.EntradaEmenda,
    *,
    base: str = cdm.BASE_ROTULADA,
) -> EmendasDoProjeto:
    if not projeto:
        return EmendasDoProjeto("", motivo="sem projeto ativo")
    if robot.ativo(projeto):
        modelo = robot.modelo_do_projeto(projeto)
        dados = robot.dados_do_modelo(modelo)
        plano = pc.plano_do_projeto(projeto)
        achadas = emendas_do_robot(modelo, dados)
        if not achadas:
            return EmendasDoProjeto(
                ORIGEM_ROBOT,
                motivo="nenhum nó (fora dos apoios) em que um pilar em pé termina e outro começa; "
                "confira o tipo Pilar das barras em Enviar do Robot",
            )
        return EmendasDoProjeto(
            ORIGEM_ROBOT,
            tuple(montar_do_robot(modelo, dados, plano, e, estados, padrao) for e in achadas),
        )
    from core import tratamento_do_modelo as tm

    dados_sw = tm.do_projeto(projeto).dados
    geometria = ld.geometria_do_projeto(projeto)
    plano = pc.plano_do_projeto(projeto)
    if dados_sw is None or not dados_sw.casos or not geometria.corpos:
        return EmendasDoProjeto("", motivo="o projeto ativo não tem modelo (Robot ou SolidWorks)")
    leituras = ld.ler_barras(dados_sw, geometria, plano)
    emendas = edm.achar_emendas(dados_sw, leituras)
    if not emendas:
        return EmendasDoProjeto(ORIGEM_SOLIDWORKS, motivo="nenhuma emenda no modelo do SolidWorks")
    preparo = edm.preparar(dados_sw, plano, estados)
    if preparo is None:
        return EmendasDoProjeto(
            ORIGEM_SOLIDWORKS, motivo="nenhum caso do plano de cargas foi importado"
        )
    montadas, avisos = [], []
    for esforcos in edm.ler_esforcos(dados_sw, leituras, preparo, emendas):
        avisos += esforcos.avisos
        montadas.append(
            edm.montar_entrada(esforcos, dados_sw, geometria, leituras, padrao, base=base)
        )
    return EmendasDoProjeto(ORIGEM_SOLIDWORKS, tuple(montadas), tuple(avisos))


# ---------------------------------------------------------------------------------------------
# Os grupos (mesmo perfil de coluna = mesma tala)
# ---------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class GrupoDeEmendas:
    perfil_superior: str
    perfil_inferior: str
    montadas: tuple[edm.EmendaMontada, ...]

    @property
    def chave(self) -> str:
        return f"{self.perfil_superior}|{self.perfil_inferior}"

    @property
    def perfis(self) -> str:
        if self.perfil_superior == self.perfil_inferior:
            return self.perfil_superior
        return f"{self.perfil_superior} sobre {self.perfil_inferior}"

    @property
    def nome(self) -> str:
        return f"{self.perfis} ({len(self.montadas)} emenda(s))"


def agrupar(montadas: Sequence[edm.EmendaMontada]) -> list[GrupoDeEmendas]:
    """As emendas com entrada, por par de perfis (de cima / de baixo), na ordem em que aparecem."""
    grupos: dict[tuple[str, str], list[edm.EmendaMontada]] = {}
    for m in montadas:
        if m.entrada is not None:
            grupos.setdefault((m.entrada.perfil_superior, m.entrada.perfil_inferior), []).append(m)
    return [GrupoDeEmendas(s, i, tuple(lista)) for (s, i), lista in grupos.items()]


def _curto(emenda: edm.EmendaDoModelo) -> str:
    if isinstance(emenda, EmendaDoRobot):
        return f"Nó {emenda.no}"
    return emenda.nome


def entrada_do_grupo(grupo: GrupoDeEmendas, pagina: ep.EntradaEmenda) -> ep.EntradaEmenda:
    """A envoltória do grupo: as combinações de todas as emendas (com o nome da emenda), o maior
    K·L, o maior N_c,Rd (maior esforço mínimo) e a geometria do pilar da emenda desse N_c,Rd; o
    parafuso, as talas e o tipo de emenda são os da página."""
    entradas = [m.entrada for m in grupo.montadas if m.entrada is not None]
    nc = [e.Nc_Rd_informado for e in entradas]
    if all(x is not None for x in nc):
        referencia = max(entradas, key=lambda e: e.Nc_Rd_informado or 0.0)
    else:
        referencia = entradas[0]
    casos = tuple(
        replace(c, nome=f"{_curto(m.emenda)} · {c.nome}")
        for m in grupo.montadas
        if m.entrada is not None
        for c in m.entrada.casos
    )
    return replace(
        com_o_modelo(pagina, referencia),
        Lx=max(e.Lx * e.Kx for e in entradas), Kx=1.0,
        Ly=max(e.Ly * e.Ky for e in entradas), Ky=1.0,
        Nc_Rd_informado=referencia.Nc_Rd_informado if all(x is not None for x in nc) else None,
        casos=casos,
    )  # fmt: skip


def com_o_modelo(pagina: ep.EntradaEmenda, do_modelo: ep.EntradaEmenda) -> ep.EntradaEmenda:
    """A entrada da página com os perfis, o pilar e os esforços de uma emenda do modelo."""
    return replace(pagina, **{c: getattr(do_modelo, c) for c in CAMPOS_DO_MODELO})


def talas(de: ep.EntradaEmenda) -> dict[str, Any]:
    """Os campos das talas (e as internas) de uma entrada."""
    nomes = {f.name for f in fields(ep.EntradaEmenda)}
    extras = ("talas_internas", "bi", "ti", "raio_u")
    return {c: getattr(de, c) for c in (*CAMPOS_DAS_TALAS, *extras) if c in nomes}


def sugerir_do_grupo(grupo: GrupoDeEmendas, pagina: ep.EntradaEmenda) -> ep.Sugestao:
    """A tala padronizada do grupo: a sugerida para a envoltória."""
    return ep.sugerir_talas(entrada_do_grupo(grupo, pagina))


def _status(r: ep.ResultadoEmenda) -> str:
    if r.situacao != "ATENDE":
        return "NÃO OK"
    return "ALERTA" if r.itens_a_verificar else "OK"


def verificar_com(grupo: GrupoDeEmendas, pagina: ep.EntradaEmenda) -> list[edm.EmendaVerificada]:
    """Cada emenda do grupo com as talas (e o parafuso) da página e os próprios esforços."""
    saida = []
    for m in grupo.montadas:
        assert m.entrada is not None
        entrada = com_o_modelo(pagina, m.entrada)
        erros = ep.validar(entrada)
        if erros:
            saida.append(
                edm.EmendaVerificada(
                    m.emenda, edm.STATUS_PENDENTE, notas=m.notas, motivo=" ".join(erros)
                )  # fmt: skip
            )
            continue
        r = ep.calcular(entrada)
        saida.append(
            edm.EmendaVerificada(
                m.emenda, _status(r), None, ep.Sugestao(entrada, r, (), True), m.notas
            )
        )
    return saida


@dataclass(frozen=True)
class GrupoVerificado:
    grupo: GrupoDeEmendas
    sugestao: ep.Sugestao
    verificadas: tuple[edm.EmendaVerificada, ...]


def verificar_todas(
    projeto: EmendasDoProjeto, pagina: ep.EntradaEmenda
) -> tuple[list[GrupoVerificado], list[edm.EmendaVerificada]]:
    """Cada grupo com a sua tala padronizada (sugerida para o parafuso da página), e as emendas
    que ficaram sem dados."""
    feitos = []
    for grupo in agrupar(projeto.montadas):
        try:
            sugestao = sugerir_do_grupo(grupo, pagina)
        except ValueError as falha:
            sugestao = ep.Sugestao(entrada_do_grupo(grupo, pagina), None, (str(falha),), False)
        if sugestao.cabe:
            verificadas = verificar_com(grupo, replace(pagina, **talas(sugestao.entrada)))
        else:
            motivo = sugestao.notas[0] if sugestao.notas else "as talas não cabem"
            verificadas = [
                edm.EmendaVerificada(m.emenda, edm.STATUS_PENDENTE, notas=m.notas, motivo=motivo)
                for m in grupo.montadas
            ]
        feitos.append(GrupoVerificado(grupo, sugestao, tuple(verificadas)))
    pendentes = [
        edm.EmendaVerificada(m.emenda, edm.STATUS_PENDENTE, notas=m.notas, motivo=m.motivo)
        for m in projeto.montadas
        if m.entrada is None
    ]
    return feitos, pendentes


# ---------------------------------------------------------------------------------------------
# Tabelas e registro
# ---------------------------------------------------------------------------------------------
COLUNAS_DOS_GRUPOS = (
    "Perfis (de cima / de baixo)",
    "Emendas",
    "Tala da mesa",
    "Talas da alma",
    "Parafusos por emenda",
    "Aproveitamento máx. (%)",
    "Situação",
)


def descricao_das_talas(e: ep.EntradaEmenda) -> tuple[str, str]:
    mesa = f"{ep._n(e.bp)} × {ep._n(e.tp)} mm, {e.nl} × {e.nr} parafusos por lado"
    alma = f"2 × {ep._n(e.bw)} × {ep._n(e.twp)} mm, {e.nc} × {e.m} parafusos por lado"
    return mesa, alma


def linhas_dos_grupos(feitos: Sequence[GrupoVerificado]) -> list[list[object]]:
    linhas: list[list[object]] = []
    for g in feitos:
        aproveitamentos = [v.aproveitamento for v in g.verificadas if v.aproveitamento is not None]
        status = {v.status for v in g.verificadas}
        if edm.STATUS_PENDENTE in status or not aproveitamentos:
            situacao = edm.NOMES_DO_STATUS[edm.STATUS_PENDENTE]
        elif "NÃO OK" in status:
            situacao = edm.NOMES_DO_STATUS["NÃO OK"]
        elif "ALERTA" in status:
            situacao = edm.NOMES_DO_STATUS["ALERTA"]
        else:
            situacao = edm.NOMES_DO_STATUS["OK"]
        mesa, alma = descricao_das_talas(g.sugestao.entrada) if g.sugestao.cabe else ("", "")
        r = next((v.resultado for v in g.verificadas if v.resultado is not None), None)
        linhas.append(
            [
                g.grupo.perfis,
                len(g.grupo.montadas),
                mesa,
                alma,
                r.total_de_parafusos if r is not None else None,
                100 * max(aproveitamentos) if aproveitamentos else None,
                situacao,
            ]  # fmt: skip
        )
    return linhas


def com_as_emendas(
    registro: dict[str, Any], grupo: GrupoDeEmendas, verificadas: Sequence[edm.EmendaVerificada]
) -> dict[str, Any]:
    """O registro da página (a envoltória do grupo) com a lista das emendas que usam esta tala e a
    verificação de cada uma."""
    saida = dict(registro)
    nomes = [v.emenda.nome for v in verificadas]
    saida["titulo"] = (
        f"{registro.get('titulo', 'Emenda de pilar')} — padronizada ({len(nomes)} emendas)"
    )
    saida["entradas"] = {**registro.get("entradas", {}), "emendas_com_esta_tala": "; ".join(nomes)}
    resultados = dict(registro.get("resultados", {}))
    tabelas = list(resultados.get("tabelas_memorial", []))
    tabelas.append(
        {
            "subtitulo": f"Emendas com esta tala ({grupo.perfis})",
            "legenda": "Cada emenda do modelo verificada com a tala padronizada e os próprios "
            "esforços de cálculo no ponto da emenda.",
            "cabecalhos": list(edm.COLUNAS),
            "linhas": [
                [
                    "" if c is None else (ep._n(c, 1) if isinstance(c, float) else str(c))
                    for c in linha
                ]
                for linha in edm.linhas_da_tabela(verificadas)
            ],  # fmt: skip
            "fonte": 6.5,
        }
    )
    resultados["tabelas_memorial"] = tabelas
    saida["resultados"] = resultados
    alertas = [f"{v.emenda.nome}: {v.motivo}" for v in verificadas if v.motivo]
    alertas += [
        f"{v.emenda.nome}: não atende com esta tala" for v in verificadas if v.status == "NÃO OK"
    ]
    if alertas:
        saida["alertas"] = [*registro.get("alertas", []), *alertas]
    return saida
