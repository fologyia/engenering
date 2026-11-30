"""O memorial Anglo sai mesmo faltando coisas: padrão nos campos vazios e quadro estragado contido."""

from io import BytesIO

from docx import Document

from core import diagnostico as dg
from core import memorial_modelo as mmod
from core import memorial_padrao as mpad
from core.memorial_anglo import PERFIL_ANGLO, gerar_word_anglo, montar_modelo_anglo
from core.project_store import obter_projeto_ativo, salvar_projeto
from tests.test_central_relatorios_pagina import abrir


def test_padrao_completa_so_o_que_esta_vazio():
    padrao = mpad.padrao("anglo")
    assert padrao["numero_anglo"] == "AOP-0380000-06-AAB-CP0000-5140-ST-CA-00001"
    assert padrao["finalidade"] == "IFA"
    completo = mpad.completar("anglo", {"fase": "Básico", "criterio_cliente": "  "})
    assert completo["fase"] == "Básico"  # o que a pessoa escreveu fica
    assert completo["criterio_cliente"] == "AA-BR-DPST-DR-0001"
    contexto = mpad.completar("contexto_estrutural", {})
    assert contexto["sistema"].startswith("Estrutura metálica destinada")
    assert set(contexto) >= {"vinculos", "acoes", "conclusao_geral", "recomendacoes"}


def test_quadro_do_modelo_estragado_nao_derruba_o_memorial(monkeypatch):
    """Um quadro do modelo que falha (como a tabela de casos do SolidWorks, de 3 colunas) sai
    vazio, e o Word Anglo é gerado assim mesmo."""
    monkeypatch.delenv("MECANICA_TOOLKIT_ERROS", raising=False)
    gravadas = []
    monkeypatch.setattr(dg, "gravar", lambda ocorrencia, **_: gravadas.append(ocorrencia) or True)
    monkeypatch.setattr(mmod, "dados_do_modelo", lambda projeto: {"programa": "SolidWorks"})

    def quebra(projeto, dados):
        raise IndexError("list index out of range")

    monkeypatch.setattr(mmod, "quadros_anglo", quebra)
    monkeypatch.setattr(mmod, "tabelas_do_modelo", lambda projeto: [])
    modelo = montar_modelo_anglo(
        {"id": "sw", "nome": "Plataforma"},
        metadata_extra={"contexto_estrutural": mpad.padrao("contexto_estrutural")},
    )
    word = Document(BytesIO(gerar_word_anglo(modelo)))
    texto = "\n".join(p.text for p in word.paragraphs)
    assert "Congonhas do Norte" in texto
    assert gravadas and "quadros do modelo" in gravadas[0].origem


def test_pagina_anglo_preenche_com_o_padrao_e_mostra_o_botao(banco_com_projeto):
    projeto = obter_projeto_ativo()
    projeto["configuracao_relatorio"] = {
        "perfil": PERFIL_ANGLO,
        "contexto_estrutural": {"sistema": "a", "vinculos": "a"},
    }
    salvar_projeto(projeto)
    tela = abrir()
    assert not tela.exception
    pid = projeto["id"]
    # Vazio sai com o padrão; o que estava escrito fica até usar o botão.
    assert tela.text_input(key=f"anglo_criterio_cliente_{pid}").value == "AA-BR-DPST-DR-0001"
    assert tela.text_area(key=f"contexto_acoes_{pid}").value.startswith("Foram considerados")
    assert tela.text_area(key=f"contexto_sistema_{pid}").value == "a"
    tela.button(key=f"padrao_anglo_{pid}").click().run()
    assert not tela.exception
    assert tela.text_area(key=f"contexto_sistema_{pid}").value.startswith("Estrutura metálica")
    assert tela.text_input(key=f"titulo_memorial_{pid}").value == "Memória de cálculo estrutural"
    assert tela.selectbox(key=f"anglo_finalidade_{pid}").value == "IFA"
    assert any(b.label == "Gerar Word Anglo" for b in tela.button)
