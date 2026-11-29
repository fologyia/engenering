"""Núcleo de reconhecimento da remessa do Robot: colagens misturadas, fontes repetidas, aba errada."""

from __future__ import annotations

from core import robot
from core import robot_entrada as re_
from tests.test_robot import ARQUIVOS_ROBOT, EXPORTACAO_ROBOT


def _texto(nome: str) -> str:
    return (EXPORTACAO_ROBOT / f"{nome}.txt").read_text(encoding="utf-8")


def test_uma_colagem_com_todas_as_tabelas_em_qualquer_ordem():
    colagem = "\n".join(_texto(n) for n in reversed(ARQUIVOS_ROBOT))
    remessa = re_.analisar(re_.tabelas_coladas([colagem]))
    assert set(remessa.escolhidas) == {
        "Nós",
        "Barras",
        "Casos",
        "Combinações",
        "Esforços",
        "Reações",
    }
    assert remessa.completa
    assert remessa.escolhidas["Esforços"].tabela.nome == "Colagem 1 · forças nas barras"
    assert remessa.decimal_virgula
    modelo = robot.importar(
        remessa.selecoes(), robot.Unidades(decimal_virgula=True), "Pórtico", "A"
    )
    assert len(modelo["barras"]) == 3 and len(modelo["nos"]) == 4


def test_tipo_pelo_cabecalho_nao_pelo_campo_e_a_fonte_mais_completa():
    nos = _texto("nos")
    nos_cortado = "\n".join(nos.splitlines()[:3])  # cabeçalho e duas linhas
    tabelas = re_.tabelas_coladas([_texto("barras"), nos_cortado, nos])
    remessa = re_.analisar(tabelas)
    assert remessa.escolhidas["Barras"].tabela.nome == "Colagem 1"
    assert remessa.escolhidas["Nós"].linhas_de_dados == 4  # a completa vence a cortada
    assert [r.linhas_de_dados for r in remessa.alternativas["Nós"]] == [2]
    # A mesma tabela duas vezes é uma só, sem alternativa.
    assert not re_.analisar(re_.tabelas_coladas([nos, nos])).alternativas["Nós"]


def test_falta_e_aba_errada_dizem_o_que_fazer_no_robot():
    remessa = re_.analisar(re_.tabelas_coladas([_texto("nos")]))
    faltas = {i.tipo: i for i in remessa.conferencia if i.estado == re_.FALTA}
    assert set(faltas) == {"Barras", "Casos", "Esforços", "Reações"}
    assert "aba Valores" in faltas["Esforços"].mensagem
    assert not remessa.completa
    extremos = "Barra/Nó/Caso;FX (kN);FY (kN);FZ (kN);MX (kNm);MY (kNm);MZ (kNm)\n 1/ 1/ ELU/4;14,89>>;0,06;-1,16;0,0;0,0;0,0\n"
    item = next(
        i for i in re_.analisar(re_.tabelas_coladas([extremos])).conferencia if i.tipo == "Esforços"
    )
    assert item.estado == re_.RECUSADA and "Extremos" in item.mensagem


def test_forcas_so_com_envoltorias_pedem_a_definicao_das_combinacoes():
    forcas = (
        "Barra/Ponto/Caso;FX (kN);FY (kN);FZ (kN);MX (kNm);MY (kNm);MZ (kNm)\n"
        " 1/ 1/ 1;3,86;0,0;0,0;0,0;0,0;0,0\n"
        " 1/ 1/ ELU+;14,89;0,1;1,2;0,0;0,0;0,0\n"
        " 1/ 2/ 1;3,21;0,0;0,0;0,0;0,0;0,0\n"
        " 1/ 2/ ELU+;14,08;0,3;1,0;0,0;2,9;0,0\n"
    )
    remessa = re_.analisar(re_.tabelas_coladas([forcas]))
    definicao = next(i for i in remessa.conferencia if i.tipo == "Combinações")
    assert definicao.estado == re_.FALTA and "ELU+" in definicao.mensagem
    assert any("pontos de divisão" in a for a in remessa.avisos)  # só as duas pontas


def test_decimal_com_ponto_e_proxima_revisao():
    nos = _texto("nos").replace(",", ".")
    assert not re_.analisar(re_.tabelas_coladas([nos])).decimal_virgula
    assert [re_.proxima_revisao(r) for r in ("", "A", "C", "0", "R2", "2027")] == [
        "A",
        "B",
        "D",
        "1",
        "R3",
        "2028",
    ]


def test_deflexoes_barra_caso_coladas_com_uma_linha_solta_antes():
    deflexoes = (
        "deflexão\n"
        "Barra/Caso;UX (mm);UY (mm);UZ (mm)\n"
        " 1/ 1;0,0;-0,0;0,0\n"
        " 1/ ELS+;0,0;0,1;0,2\n"
        " 1/ ELS-;-0,0;-0,1;-0,2\n"
    )
    remessa = re_.analisar(re_.tabelas_coladas([deflexoes]))
    item = next(i for i in remessa.conferencia if i.tipo == "Deflexões")
    assert item.estado == re_.OK and item.linhas == 3
    assert not any("envoltórias" in a for a in remessa.avisos)
    # Sem as envoltórias, a flecha das combinações não sai: o programa avisa.
    so_casos = "Barra/Caso;UX (mm);UY (mm);UZ (mm)\n 1/ 1;0,0;-0,0;0,0\n 1/ 2;0,0;0,1;0,0\n"
    avisos = re_.analisar(re_.tabelas_coladas([so_casos])).avisos
    assert any("ELS+ e ELS−" in a for a in avisos)
