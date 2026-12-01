"""A página Placas de base pela interface (AppTest)."""

from __future__ import annotations

import re
from dataclasses import replace
from pathlib import Path

from streamlit.testing.v1 import AppTest

from components.placa_de_base_help import AJUDA
from core import base_de_pilar as bp
from core import navegacao as nv
from core.project_store import obter_projeto_ativo
from core.technical_modules import listar_modulos
from tests.test_esforcos_modelo_pagina import TIPOS_COM_AJUDA, _ajuda, _rotulo

RAIZ = Path(__file__).resolve().parent.parent
APP = str(RAIZ / "app.py")
PAGINA = "app_pages/placa_de_base.py"
PROIBIDAS = ("bloqueio", "Snapshot", "Apêndice", "Não informado", "sem valor normativo")


def abrir(**estado) -> AppTest:
    t = AppTest.from_file(APP, default_timeout=180)
    t.run()
    t.switch_page(PAGINA)
    for chave, valor in estado.items():
        t.session_state[chave] = valor
    t.run()
    assert not t.exception, [str(e.value) for e in t.exception]
    return t


def _metricas(t: AppTest) -> dict[str, str]:
    return {m.label: m.value for m in t.metric}


def test_todo_texto_de_ajuda_e_usado_e_simples():
    usadas = set(
        re.findall(r'AJUDA\["([A-Za-z_0-9]+)"\]', (RAIZ / PAGINA).read_text(encoding="utf-8"))
    )
    assert usadas == set(AJUDA)
    for chave, texto in AJUDA.items():
        assert texto.strip() == texto and 15 < len(texto) <= 900, chave
        assert not any(p.lower() in texto.lower() for p in PROIBIDAS), chave


def test_no_menu_e_registrada_em_ligacoes_e_bases():
    modulo = next(m for m in listar_modulos() if m.id == bp.MODULO_ID)
    assert modulo.pagina == PAGINA and modulo.grupo_navegacao == "Estrutura metálica"
    assert nv.grupo_da_pagina(PAGINA).nome == "Estrutura metálica"
    assert nv.item_da_pagina(PAGINA).secao == nv.LIGACOES


def test_pagina_padrao_tem_ajuda_em_tudo_e_os_numeros_do_nucleo(banco_isolado):
    t = abrir(pb_tab18=False, pb_bloco=True)
    sem_ajuda = {
        (tipo, _rotulo(e)) for tipo in TIPOS_COM_AJUDA for e in t.get(tipo) if not _ajuda(e)
    } - {("text_input", "Nome do novo projeto")}
    assert not sem_ajuda, sorted(sem_ajuda)
    t = abrir()
    r = bp.calcular(bp.EntradaBase())
    metricas = _metricas(t)
    assert metricas["Status"] == "Pré-dimensionado"
    assert metricas["Caso"] == "C1"
    assert metricas["Aproveitamento"] == f"{100 * r.aproveitamento_maximo:.0f} %"
    assert metricas["t_p,min (mm)"] == f"{r.t_p_min:.2f}".replace(".", ",")
    assert len(t.get("image")) == 1
    assert any("Governa" in m.value for m in t.markdown)


def test_ajuda_dos_campos_da_placa_de_cisalhamento_e_das_arruelas(banco_isolado):
    for cortante in (bp.CORTANTE_PLACA, bp.CORTANTE_ARRUELAS):
        t = abrir(pb_cortante=cortante)
        sem_ajuda = [_rotulo(e) for e in t.number_input if not _ajuda(e)]
        assert not sem_ajuda, sem_ajuda


def test_ajuda_dos_campos_de_cada_tipo_de_chumbador(banco_isolado):
    estados = [
        {"pb_ancoragem": bp.ANCORAGEM_PORCA, "pb_aci": True},
        {"pb_ancoragem": bp.ANCORAGEM_GANCHO},
        {"pb_ancoragem": bp.ANCORAGEM_QUIMICO},
        {"pb_ancoragem": bp.ANCORAGEM_EXPANSAO},
    ]
    for estado in estados:
        t = abrir(**estado)
        sem_ajuda = {
            (tipo, _rotulo(e)) for tipo in TIPOS_COM_AJUDA for e in t.get(tipo) if not _ajuda(e)
        } - {("text_input", "Nome do novo projeto")}
        assert not sem_ajuda, (estado, sorted(sem_ajuda))


def test_guarda_chuva_tracionado_mostra_o_arrancamento(banco_isolado):
    t = abrir(pb_m_sd=150.0, pb_n=6, pb_t=38.0, pb_ancoragem=bp.ANCORAGEM_GANCHO)
    assert _metricas(t)["Status"] == "NÃO OK"
    assert any("Guarda-chuva: arrancamento" in e.value for e in t.error)
    assert t.number_input(key="pb_eh").value == 0.0
    assert any("sempre" in c.value for c in t.caption)


def test_quimico_com_a_resistencia_do_fabricante(banco_isolado):
    t = abrir(pb_m_sd=150.0, pb_n=6, pb_t=40.0, pb_ancoragem=bp.ANCORAGEM_QUIMICO)
    assert _metricas(t)["Status"] == "NÃO OK"  # cone sem armadura e sem o N_Rd do fabricante
    chave_nrd = next(w.key for w in t.number_input if w.key.startswith("pb_nrd_fab_"))
    t.number_input(key=chave_nrd).set_value(150.0).run()
    t.toggle(key="pb_armadura").set_value(True).run()
    assert not t.exception
    # A armadura de ancoragem dispensa o cone. A resina continua inconclusiva até informar
    # categoria, sistema qualificado, tensões de aderência e demanda sustentada da obra.
    assert (
        next(
            v
            for v in bp.calcular(
                replace(
                    bp.EntradaBase(),
                    n_chumbadores=6,
                    m_sd_kNm=150,
                    t_placa_mm=40,
                    ancoragem=bp.ANCORAGEM_QUIMICO,
                    n_rd_fabricante_kN=150,
                    armadura_de_ancoragem=True,
                )
            ).verificacoes
            if v.nome == "Tração sustentada da resina"
        ).status
        == "ALERTA"
    )
    pendencias = " ".join(w.value for w in t.info)
    assert "Qualificação da ancoragem pós-instalada" in pendencias
    assert "Tração sustentada da resina" in pendencias
    assert any(
        "Cone de concreto: armadura" in c.value or c.value.startswith("Não passou:")
        for c in (*t.info, *t.error)
    )


def test_disposicoes_novas_e_momento_no_eixo_fraco(banco_isolado):
    t = abrir()
    t.radio(key="pb_tipo").set_value(bp.TIPO_ROTULADA).run()
    assert t.selectbox(key="pb_n").value == 2
    assert any("método geral" in c.value for c in t.caption)
    t.radio(key="pb_tipo").set_value(bp.TIPO_INTERNOS_E_EXTERNOS).run()
    assert t.selectbox(key="pb_n").value == 8
    t.selectbox(key="pb_perfil").set_value("W 360 x 51,0").run()
    t.number_input(key="pb_m_sd_y").set_value(5.0).run()
    assert not t.exception
    assert _metricas(t)["Status"] != "ALERTA"  # o M_y agora é calculado (flexão oblíqua)
    assert any("flexão oblíqua" in c.value for c in t.caption)


def test_tipo_2_volta_para_quatro_chumbadores(banco_isolado):
    t = abrir(pb_n=8)
    assert t.selectbox(key="pb_n").value == 8
    t.radio(key="pb_tipo").set_value(bp.TIPO_2).run()
    assert not t.exception
    assert t.selectbox(key="pb_n").value == 4
    assert t.selectbox(key="pb_n").options == ["4"]


def test_momento_grande_mostra_c3_e_a_tracao(banco_isolado):
    t = abrir(pb_n_sd=300.0, pb_m_sd=150.0, pb_n=6, pb_t=38.0)
    entrada = replace(bp.EntradaBase(), n_chumbadores=6, m_sd_kNm=150.0, t_placa_mm=38.0)
    r = bp.calcular(entrada)
    assert _metricas(t)["Caso"] == "C3" and r.caso == "C3"
    textos = " ".join(m.value for m in t.markdown)
    assert "Chumbadores" in textos  # o grupo dos chumbadores aparece


def test_tracao_sem_dispositivo_avisa_que_nao_ha_atrito(banco_isolado):
    t = abrir(pb_n_sd=-80.0, pb_m_sd=10.0)
    assert any("não há atrito" in w.value for w in t.warning)


def test_adotar_a_base_mais_leve_e_registrar(banco_com_projeto):
    t = abrir(pb_n_sd=100.0, pb_m_sd=10.0, pb_v_sd=0.0, pb_t=6.3, pb_cortante=bp.CORTANTE_ARRUELAS)
    assert _metricas(t)["Status"] == "NÃO OK"
    t.button(key="pb_adotar").click().run()
    assert not t.exception
    assert _metricas(t)["Status"] == "Pré-dimensionado"
    assert t.number_input(key="pb_t").value in bp.ESPESSURAS_COMERCIAIS
    t.button(key="registrar_placa_de_base").click().run()
    assert not t.exception
    registros = [
        r for r in obter_projeto_ativo()["registros_tecnicos"] if r["modulo_id"] == bp.MODULO_ID
    ]
    assert len(registros) == 1 and registros[0]["status"] == "Pré-dimensionado"
    assert "figura_base_de_pilar" in registros[0]["resultados"]


def test_entrada_invalida_mostra_o_erro_sem_quebrar(banco_isolado):
    t = abrir(pb_perfil="W 310 x 97,0(H)")
    assert _metricas(t)["Status"] == "NÃO OK"  # placa mais estreita que a mesa: limite reprova
    assert any("Largura da placa" in e.value for e in t.error)


def test_guia_tem_o_capitulo_com_o_exemplo_que_o_nucleo_calcula(banco_isolado):
    r = bp.calcular(bp.EntradaBase())
    t = abrir()
    t.switch_page("app_pages/guia_geral.py")
    t.session_state["guia_modulo"] = "Placas de base"
    t.run()
    assert not t.exception
    assert "Placas de base" in [h.value for h in t.header]
    esperado = next(c.value for c in t.caption if "Resultado esperado" in c.value)
    assert f"t_p,min = {r.t_p_min:.1f}".replace(".", ",") in esperado
    assert "passa a C3" in esperado


def test_tipo_2_tem_o_a1_da_direcao_lx_da_nota_f(banco_isolado):
    t = abrir(pb_perfil="W 360 x 51,0", pb_tipo=bp.TIPO_2, pb_tab18=False)
    assert t.number_input(key="pb_a1_x").value == 50.0  # o da Tabela 18 para Ø 1"
    t.number_input(key="pb_a1_x").set_value(10.0).run()
    assert not t.exception
    detalhamento = next(tab.value for tab in t.table if "Placa" in tab.value.index)
    placa = detalhamento.loc["Placa"].iloc[0]
    assert placa.startswith("395 × ")  # ℓx = d + 4·a₁ = 355 + 40
    t.radio(key="pb_tipo").set_value(bp.TIPO_1).run()
    assert not [w for w in t.number_input if w.key == "pb_a1_x"]  # só o tipo 2 tem


def test_modo_por_formula_mostra_as_medidas_e_adota_o_menor_diametro(banco_isolado):
    t = abrir(
        pb_modo_ch="formula",
        pb_chumbador_f="M12",
        pb_n_sd=-300.0,
        pb_m_sd=20.0,
        pb_armadura=True,
        pb_v_sd=0.0,
    )
    sem_ajuda = {
        (tipo, _rotulo(e)) for tipo in TIPOS_COM_AJUDA for e in t.get(tipo) if not _ajuda(e)
    } - {("text_input", "Nome do novo projeto")}
    assert not sem_ajuda, sorted(sem_ajuda)
    assert "Chumbador por fórmula" in [s.value for s in t.subheader]
    assert not [w for w in t.toggle if w.key == "pb_aci"]  # a ACI vale sempre
    assert any("sempre" in c.value for c in t.caption)
    textos = " ".join(m.value for m in t.markdown)
    assert "Menor diâmetro comercial que atende" in textos and "série métrica (ISO)" in textos
    assert "Conferência com a Tabela 18" in textos
    entrada = bp.EntradaBase(
        por_formula=True,
        chumbador="M12",
        n_sd_kN=-300.0,
        m_sd_kNm=20.0,
        armadura_de_ancoragem=True,
        v_sd_kN=0.0,
    )
    menor = bp.menor_diametro_que_atende(entrada)
    assert menor is not None
    t.button(key="pb_adotar_d").click().run()
    assert not t.exception
    assert t.selectbox(key="pb_chumbador_f").value == menor.entrada.chumbador
    assert t.number_input(key="pb_df").value == 0.0


def test_outro_diametro_digitado_e_volta_para_a_tabela_18(banco_isolado):
    t = abrir(pb_modo_ch="formula", pb_chumbador_f=bp.CHUMBADOR_LIVRE)
    assert t.number_input(key="pb_db_livre").value == 24.0
    t.number_input(key="pb_db_livre").set_value(30.0).run()
    t.number_input(key="pb_passo").set_value(3.0).run()
    assert not t.exception
    detalhamento = next(tab.value for tab in t.table if "Chumbadores" in tab.value.index)
    chumbadores = detalhamento.loc["Chumbadores"].iloc[0]
    assert "Ø 30 mm" in chumbadores and "passo 3,00 mm" in chumbadores
    assert any("Chumbador fora da Tabela 18" in c.value for c in t.caption)
    t.radio(key="pb_modo_ch").set_value("tabela").run()
    assert not t.exception
    assert t.selectbox(key="pb_chumbador").value == bp.EntradaBase().chumbador
    assert not [w for w in t.number_input if w.key == "pb_db_livre"]


def test_varias_combinacoes_mostra_a_envoltoria_e_desenha_cada_uma(banco_isolado):
    t = abrir(pb_varias="varias", pb_cortante=bp.CORTANTE_ARRUELAS)
    sem_ajuda = {
        (tipo, _rotulo(e)) for tipo in TIPOS_COM_AJUDA for e in t.get(tipo) if not _ajuda(e)
    } - {("text_input", "Nome do novo projeto")}
    assert not sem_ajuda, sorted(sem_ajuda)
    assert not [w for w in t.number_input if w.key == "pb_n_sd"]  # os campos de uma combinação
    casos = tuple(bp.caso_de_dicionario(c) for c in t.session_state["pb_casos"])
    r = bp.calcular(replace(bp.EntradaBase(), casos=casos, cortante=bp.CORTANTE_ARRUELAS))
    assert _metricas(t)["Status"] == r.status
    assert any(r.combinacao_governante in c.value for c in t.caption)
    tabela = next(d.value for d in t.dataframe if "Combinação" in d.value.columns)
    assert list(tabela["Combinação"]) == [c.nome for c in casos]
    desenho = t.selectbox(key="pb_caso_desenho")
    assert desenho.value == r.combinacao_governante
    outro = next(c.nome for c in casos if c.nome != r.combinacao_governante)
    desenho.set_value(outro).run()
    assert not t.exception and len(t.get("image")) == 1
    # a tabela vazia não cai nos esforços de uma combinação sem avisar
    t.session_state["pb_casos"] = []
    t.run()
    assert any("tabela está vazia" in w.value for w in t.warning)


def test_secao_de_soldas_e_a_compressao_por_contato(banco_isolado):
    t = abrir(pb_cortante=bp.CORTANTE_PLACA)
    assert t.number_input(key="pb_perna_lug").value == 0.0
    t.toggle(key="pb_lug_cjp").set_value(True).run()
    assert not t.exception and not [w for w in t.number_input if w.key == "pb_perna_lug"]
    t = abrir(pb_m_sd=150.0, pb_n=6, pb_t=40.0)
    assert any("Solda do pilar na placa" in e.value for e in t.error)
    t.number_input(key="pb_perna_pilar").set_value(6.0).run()
    t.toggle(key="pb_contato").set_value(True).run()
    assert not t.exception


def test_distribuicao_elastica_e_chumbadores_direto_no_furo(banco_isolado):
    t = abrir(
        pb_n_sd=10.5,
        pb_m_sd=2.0,
        pb_m_sd_y=0.7,
        pb_v_sd=5.0,
        pb_distribuicao=bp.DISTRIBUICAO_ELASTICA,
        pb_cortante=bp.CORTANTE_DIRETOS,
    )
    entrada = replace(
        bp.EntradaBase(),
        n_sd_kN=10.5,
        m_sd_kNm=2.0,
        m_sd_y_kNm=0.7,
        v_sd_kN=5.0,
        distribuicao=bp.DISTRIBUICAO_ELASTICA,
        cortante=bp.CORTANTE_DIRETOS,
    )
    r = bp.calcular(entrada)
    assert _metricas(t)["Caso"] == r.caso == "C3"  # o lado que levanta traciona os chumbadores
    assert any("desliza" in w.value for w in t.warning)
    assert not [w for w in t.number_input if w.key == "pb_ta"]  # sem arruela soldada
    faltando = [
        (tipo, _rotulo(e))
        for tipo in TIPOS_COM_AJUDA
        for e in t.get(tipo)
        if str(getattr(e, "key", "") or "").startswith("pb_") and not _ajuda(e)
    ]
    assert not faltando, faltando


# ------------------------------------------- rodada de 01/12/2026: conferência, dispensas, ACI 17.11
def test_conferir_as_contas_mostra_o_equilibrio_e_cada_chumbador(banco_isolado):
    t = abrir(pb_n_sd=-60.0, pb_m_sd=15.0, pb_v_sd=20.0, pb_cortante=bp.CORTANTE_ARRUELAS)
    equilibrio = next(tab.value for tab in t.table if "Equilíbrio: C − ΣT − N" in tab.value.index)
    assert "0,000000 kN" in equilibrio.loc["Equilíbrio: C − ΣT − N"].iloc[0]
    chumbadores = next(d.value for d in t.dataframe if "Tração / φN_sa" in d.value.columns)
    assert list(chumbadores["Chumbador"]) == [1, 2, 3, 4]
    assert chumbadores["Tração (kN)"].sum() > 0 and chumbadores["Cortante (kN)"].sum() > 0
    imagens = len(t.get("image"))
    t.toggle(key="pb_figuras_conferencia").set_value(True).run()
    assert not t.exception
    assert len(t.get("image")) > imagens  # as figuras das contas, as mesmas do memorial


def test_dispensa_com_justificativa_vira_ressalva_e_vai_no_memorial(banco_isolado):
    # f_ck = 20 MPa < 25 MPa da Tabela 18 para o Ø 1" (nota b): uma regra de detalhamento
    t = abrir(pb_fck=20.0)
    nome = "Concreto: f_ck ≥ f_ck,mín"
    chave = next(
        w.key for w in t.toggle if str(w.key).startswith("pb_disp_on_") and nome in w.label
    )
    assert _metricas(t)["Status"] == "NÃO OK"
    t.toggle(key=chave).set_value(True).run()
    sufixo = chave.removeprefix("pb_disp_on_")
    # sem justificativa a dispensa não vale
    assert _metricas(t)["Status"] == "NÃO OK"
    t.text_area(key=f"pb_disp_txt_{sufixo}").set_value(
        "Bloco existente ensaiado: f_ck 24 MPa"
    ).run()
    assert not t.exception
    assert _metricas(t)["Status"] == bp.APROVADO_COM_DISPENSA
    assert any("Dispensadas pelo responsável técnico" in i.value for i in t.info)


def test_opcoes_de_fissuracao_e_ductilidade_pelo_aco(banco_isolado):
    t = abrir(pb_aco_ch="ISO 898-1 classe 8.8")
    ductil = next(w for w in t.selectbox if w.label == "Ductilidade da barra")
    assert ductil.value is False  # 8.8: alongamento 12 % < 14 %
    t = abrir(pb_ancoragem=bp.ANCORAGEM_QUIMICO)
    ductil = next(w for w in t.selectbox if w.label == "Ductilidade da barra")
    assert ductil.value is True  # A36 é dúctil, qualquer que seja o tipo de chumbador
    t.checkbox(key="pb_nao_fissurado").check().run()
    t.checkbox(key="pb_armadura_borda").check().run()
    assert not t.exception


def test_placa_flexivel_sob_demanda(banco_isolado):
    t = abrir(pb_n_sd=-30.0, pb_m_sd=30.0)
    assert "Maior tração num chumbador (kN)" not in _metricas(t)  # desligada: não calcula
    t.toggle(key="pb_placa_flexivel").set_value(True).run()
    assert not t.exception
    metricas = _metricas(t)
    assert "Maior tração num chumbador (kN)" in metricas and "Pressão máxima (MPa)" in metricas
    assert any(
        "Placa rígida (norma)" in d.value.columns for d in t.dataframe
    )  # a comparação lado a lado
