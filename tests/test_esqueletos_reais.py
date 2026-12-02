"""Os esqueletos de quatro modelos reais (macro v7): o que o programa entende de cada um.

Plataformas com piso, patamar e escada (com e sem chapa nos lances), em W, U e L. Cada caso trava
o que a leitura acertou de vez: o tipo de cada chapa, as longarinas, nenhum aviso falso e a área
que cada viga recebe repartida pelos painéis (a soma fecha com a da chapa).
"""

from __future__ import annotations

import math
from pathlib import Path

import pytest

from core import cargas_pelo_modelo as cpm
from core import leitura_do_modelo as ld
from core import piso_do_modelo as pm
from tests import dados_solidworks as ds

PASTA = Path(__file__).parent / "fixtures" / "esqueletos"


def _ler(nome: str) -> tuple[ld.GeometriaDoModelo, pm.LeituraDoPiso]:
    caminho = PASTA / nome
    g = ld.ler_esqueleto(caminho.read_bytes(), caminho.name)
    return g, pm.ler(g, "Y")


def _tipos(leitura: pm.LeituraDoPiso) -> list[tuple[str, str]]:
    return sorted((c.nome, c.tipo) for c in leitura.chapas)


def _fecha(g: ld.GeometriaDoModelo, leitura: pm.LeituraDoPiso) -> None:
    escolha = pm.escolha_inicial(leitura, None, sc_do_piso=5.0, sc_da_escada=5.0)
    d = pm.distribuir(g, leitura, escolha)
    area = sum(c.area_projetada_m2 for c in leitura.chapas if c.vigas)
    assert sum(c.total_kN for c in d.do_caso("SC")) == pytest.approx(5.0 * area, rel=1e-6)
    for chapa in leitura.chapas:
        if not chapa.vigas:
            continue
        faixas = cpm.mapa_de_influencia(g, chapa.chapa)
        # Partes inteiras (trapézios e triângulos), não a malha de quadradinhos de antes.
        assert len(faixas) <= 6 * len(chapa.vigas)


def test_estrutura_bruta_dois_pisos_sem_aviso_dos_aneis_de_travamento():
    g, leitura = _ler("estrutura_bruta_esqueleto.csv")
    assert [round(n, 1) for n in leitura.niveis] == [5.2, 10.3]
    assert [c.tipo for c in leitura.chapas] == [pm.TIPO_PISO, pm.TIPO_PISO]
    assert all(len(c.vigas) == 4 for c in leitura.chapas)
    assert dict(leitura.barras) == {"Pilar": 16, "Viga": 16, "Contraventamento": 20}
    assert not leitura.avisos  # +2,55 e +7,63 m: só o anel do contorno (travamento)
    _fecha(g, leitura)


def test_esquematico_pelos_nomes_piso_patamar_e_dois_lances():
    g, leitura = _ler("esquematico_esqueleto.csv")
    assert _tipos(leitura) == [
        ("ES-N0-01", pm.TIPO_ESCADA),
        ("ES-N1-01", pm.TIPO_ESCADA),
        ("PS-N2-01", pm.TIPO_PISO),
        ("PT-N1-01", pm.TIPO_PATAMAR),
    ]
    papel = leitura.papel
    for nome in ("LG-N1-A3-A2", "LG-N1-B3-B2", "LG-N0-01", "LG-N0-02"):
        assert papel[nome] == pm.PAPEL_LONGARINA
    for nome in ("MF-N1-01", "MF-N1-02", "C-N1-C1-A1"):  # mãos-francesas a 45°: não são lance
        assert papel[nome] != pm.PAPEL_LONGARINA
    assert not any(c.nome.startswith(cpm.PREFIXO_DO_LANCE) for c in leitura.chapas)
    assert not leitura.avisos
    _fecha(g, leitura)


def test_simulador_sem_nomes_acha_os_lances_pelas_longarinas_e_o_patamar():
    g, leitura = _ler("simulador_esqueleto.csv")
    lances = [c for c in leitura.chapas if cpm.lance_sem_chapa(c.chapa)]
    assert len(lances) == 2 and all(c.tipo == pm.TIPO_ESCADA for c in lances)
    assert all(30 <= c.chapa.inclinacao_graus <= 60 for c in lances)
    assert {c.nome for c in lances} == {
        "Lance entre Corpo-Mover/Copiar1[25] e Corpo-Mover/Copiar1[32]",
        "Lance entre Corpo-Mover/Copiar1[33] e Corpo-Mover/Copiar1[36]",
    }
    patamar = leitura.chapa("Corpo-Mover/Copiar1[10]")
    assert patamar is not None and patamar.tipo == pm.TIPO_PATAMAR
    papel = leitura.papel
    for n in (25, 32, 33, 36):
        assert papel[f"Corpo-Mover/Copiar1[{n}]"] == pm.PAPEL_LONGARINA
    for n in (1, 29, 2, 18, 27):  # diagonais em L e mãos-francesas U 6"
        assert papel[f"Corpo-Mover/Copiar1[{n}]"] != pm.PAPEL_LONGARINA
    assert all(cpm.PREFIXO_DO_LANCE in a or "C3" in a or "C4" in a for a in leitura.avisos)
    # As mãos-francesas em U (inclinadas como lance) saem do meio de um pilar: não são candidatas.
    ligacoes = ld.ligacoes(g)
    candidatas = [c.nome for c in g.corpos if cpm._pode_ser_longarina(c, "Y", g, ligacoes)]
    assert sorted(candidatas) == sorted(f"Corpo-Mover/Copiar1[{n}]" for n in (25, 32, 33, 36))
    _fecha(g, leitura)


def test_es_v2_sem_aviso_do_quadro_da_base_e_carga_no_trecho():
    g, leitura = _ler("es_v2_esqueleto.csv")
    assert _tipos(leitura) == [("PS-N3-01", pm.TIPO_PISO)]
    assert not leitura.avisos  # o quadro a +0,19 m é a amarração dos pés
    escolha = pm.escolha_inicial(leitura, None, sc_do_piso=5.0, sc_da_escada=5.0)
    assert escolha.so_no_trecho
    d = pm.distribuir(g, leitura, escolha)
    parciais = {c.viga for c in d.do_caso("SC") if c.parcial}
    assert parciais == {"V-N3-B1-B2", "V-N3-A1-A2"}
    _fecha(g, leitura)


def _barra(nome: str, a: tuple[float, float, float], b: tuple[float, float, float]):
    return ld.CorpoDoModelo(
        nome=nome,
        item='U 6" x 12,20<1>',
        descricao='U 6" x 12,20',
        inicio=a,
        fim=b,
        comprimento_m=math.dist(a, b),
        forma=ld.FORMA_BARRA,
        secao_mm=(152.4, 48.8),
    )


def _dois_porticos(com_escada: bool) -> ld.GeometriaDoModelo:
    """Dois pórticos paralelos (z = 0 e z = 1,2 m), cada um com uma mão-francesa a 45° do meio
    do pilar até a viga: as duas paralelas, lado a lado, como as longarinas de um lance."""
    corpos = []
    for k, z in enumerate((0.0, 1.2), start=1):
        corpos += [
            _barra(f"Corpo{k}1", (0.0, 0.0, z), (0.0, 3.0, z)),
            _barra(f"Corpo{k}2", (3.0, 0.0, z), (3.0, 3.0, z)),
            _barra(f"Corpo{k}3", (0.0, 3.0, z), (3.0, 3.0, z)),
            _barra(f"Corpo{k}4", (0.0, 1.8, z), (1.2, 3.0, z)),  # mão-francesa
        ]
        if com_escada:  # do chão até o nó do pilar com a viga
            corpos.append(_barra(f"Corpo{k}5", (-3.0, 0.0, z), (0.0, 3.0, z)))
    return ld.GeometriaDoModelo(corpos=tuple(corpos))


def test_maos_francesas_paralelas_nao_viram_lance():
    g = _dois_porticos(com_escada=False)
    assert not cpm.lances_sem_chapa(g, "Y", [])
    leitura = pm.ler(g, "Y")
    assert not any(cpm.lance_sem_chapa(c.chapa) for c in leitura.chapas)
    assert leitura.papel["Corpo14"] != pm.PAPEL_LONGARINA


def test_longarinas_do_chao_ao_no_viram_lance_e_maos_francesas_nao():
    lances = cpm.lances_sem_chapa(_dois_porticos(com_escada=True), "Y", [])
    assert [c.nome for c in lances] == [f"{cpm.PREFIXO_DO_LANCE}Corpo15 e Corpo25"]


def test_longarinas_em_niveis_diferentes_nao_sao_um_lance():
    g = ld.GeometriaDoModelo(
        corpos=(
            _barra("Corpo1", (-3.0, 0.0, 0.0), (0.0, 3.0, 0.0)),
            _barra("Corpo2", (-2.5, 0.5, 1.2), (0.5, 3.5, 1.2)),
        )
    )
    assert not cpm.lances_sem_chapa(g, "Y", [])


@pytest.mark.parametrize("graus", [15.0, 27.0, 63.0])
def test_fora_da_faixa_de_escada(graus):
    assert not cpm.e_escada(graus)


@pytest.mark.parametrize("graus", [30.0, 45.0, 60.0])
def test_dentro_da_faixa_de_escada(graus):
    assert cpm.e_escada(graus)


def _csv_v8(eixo: str = "Y") -> bytes:
    """O pórtico do teste (2 pilares e a viga) como a macro v8 grava: o eixo vertical no
    cabeçalho e, em cada barra, a linha do esboço (os nós), o membro e as colunas da chapa."""
    linhas = ds.csv_esqueleto(versao="v8").decode("cp1252").split("\r\n")
    cabecalho = next(i for i, linha in enumerate(linhas) if linha.startswith("CORPO;"))
    linhas[cabecalho] += (
        ";PERFIL;ESBOCO X1 (mm);ESBOCO Y1 (mm);ESBOCO Z1 (mm);ESBOCO X2 (mm);ESBOCO Y2 (mm);"
        "ESBOCO Z2 (mm);MEMBRO;NORMAL X;NORMAL Y;NORMAL Z;ESPESSURA (mm)"
    )
    for i in range(cabecalho + 1, len(linhas)):
        if not linhas[i].strip():
            continue
        nome = linhas[i].split(";")[0].strip('"')
        _, _, a, b, _ = ds.CORPOS[nome]
        no = ";".join(f"{v:.1f}".replace(".", ",") for v in (*a, *b))
        linhas[i] += f';"";{no};"Membro estrutural1";;;;'
    linhas.insert(cabecalho, f'EIXO_VERTICAL;"{eixo}"')
    return "\r\n".join(linhas).encode("cp1252")


def test_macro_v8_le_o_eixo_vertical_e_os_nos_do_esboco():
    g = ld.ler_esqueleto(_csv_v8(), "portico_esqueleto.csv")
    assert g.versao_da_macro == "v8" and g.eixo_vertical == "Y"
    assert not [a for a in g.avisos if "macro" in a.lower()]
    for corpo in g.corpos:
        assert corpo.esboco is not None and corpo.membro == "Membro estrutural1"
    # Os nós do esboço ligam os pilares à viga (1 cm de folga: os nós são comuns).
    ligacoes = ld.ligacoes(g)
    assert "Canal c C8X13.75(1)[2]" in ligacoes["Aparar/Estender12[1]"]["fim"]
    assert not ld.pontas_soltas_pela_geometria(g, "Y")
    # Gravado no projeto e lido de volta: o mesmo esqueleto.
    volta = ld.de_dicionario(ld.para_dicionario(g))
    assert volta.eixo_vertical == "Y"
    assert [v for c in volta.corpos for p in c.esboco for v in p] == pytest.approx(
        [v for c in g.corpos for p in c.esboco for v in p]
    )


def test_macro_v8_chapa_com_normal_e_espessura():
    linhas = _csv_v8().decode("cp1252").split("\r\n")
    colunas = next(linha for linha in linhas if linha.startswith("CORPO;")).split(";")
    valores = {
        "CORPO": '"Chapa1"',
        "ITEM DA LISTA": '"Chapa<1>"',
        "DESCRICAO": '"Chapa"',
        "FORMA": "CHAPA",
        "X1 (mm)": "0,0",
        "Y1 (mm)": "3000,0",
        "Z1 (mm)": "0,0",
        "X2 (mm)": "2000,0",
        "Y2 (mm)": "3000,0",
        "Z2 (mm)": "0,0",
        "COMPRIMENTO (mm)": "2000,0",
        "SECAO A (mm)": "1000,0",
        "SECAO B (mm)": "6,3",
        "VOLUME (cm3)": "12600,0",
        "CONTORNO (mm)": '"0,0 3003,2 -500,0 | 2000,0 3003,2 -500,0 | 2000,0 3003,2 500,0 | '
        '0,0 3003,2 500,0"',
        "NORMAL X": "0,0000",
        "NORMAL Y": "1,0000",
        "NORMAL Z": "0,0000",
        "ESPESSURA (mm)": "6,3",
    }
    linhas.append(";".join(valores.get(c, "") for c in colunas))
    g = ld.ler_esqueleto("\r\n".join(linhas).encode("cp1252"), "x.csv")
    chapa = g.corpo("Chapa1")
    assert chapa is not None and chapa.normal_da_chapa == pytest.approx((0.0, 1.0, 0.0))
    assert chapa.espessura_mm == pytest.approx(6.3) and chapa.esboco is None
