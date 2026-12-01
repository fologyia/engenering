"""Contratos e registro central dos módulos técnicos do aplicativo.

O catálogo é deliberadamente independente do Streamlit. A interface usa os
metadados de navegação, enquanto registros, validações e relatórios usam a
identidade e a versão do mesmo contrato.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ModuloTecnico:
    """Descrição estável de uma capacidade técnica do programa."""

    id: str
    titulo: str
    versao: str
    pagina: str
    grupo_navegacao: str
    ordem: int
    icone: str
    descricao: str
    aliases: tuple[str, ...] = ()
    schema_registro: str = "mecanica-toolkit/registro-tecnico/v2"
    provedor_relatorio: str = "registros"


_MODULOS: dict[str, ModuloTecnico] = {}


def registrar_modulo(modulo: ModuloTecnico, *, substituir: bool = False) -> None:
    """Registra um módulo e impede colisões silenciosas de identidade."""
    chave = modulo.id.strip().casefold()
    if not chave:
        raise ValueError("O módulo técnico precisa de um identificador.")
    if chave in _MODULOS and not substituir:
        raise ValueError(f"Módulo técnico já registrado: {modulo.id}.")
    _MODULOS[chave] = modulo


def obter_modulo(modulo_id: str) -> ModuloTecnico:
    try:
        return _MODULOS[str(modulo_id).strip().casefold()]
    except KeyError as erro:
        raise KeyError(f"Módulo técnico não registrado: {modulo_id}.") from erro


def resolver_modulo(valor: str | None) -> ModuloTecnico | None:
    """Resolve ID, título ou alias sem depender de grafia ou capitalização."""
    procurado = str(valor or "").strip().casefold()
    if not procurado:
        return None
    if procurado in _MODULOS:
        return _MODULOS[procurado]
    for modulo in _MODULOS.values():
        candidatos = (modulo.titulo, *modulo.aliases)
        if any(procurado == candidato.strip().casefold() for candidato in candidatos):
            return modulo
    return None


def listar_modulos(*, grupo: str | None = None) -> list[ModuloTecnico]:
    modulos: Iterable[ModuloTecnico] = _MODULOS.values()
    if grupo is not None:
        alvo = grupo.strip().casefold()
        modulos = (
            modulo for modulo in modulos if modulo.grupo_navegacao.strip().casefold() == alvo
        )
    return sorted(modulos, key=lambda item: (item.ordem, item.titulo.casefold()))


def _registrar_padrao() -> None:
    modulos = (
        ModuloTecnico(
            id="casos_carga",
            titulo="Casos e combinações de carga",
            versao="1.0",
            pagina="app_pages/casos_carga.py",
            grupo_navegacao="Cargas e vento",
            ordem=50,
            icone=":material/layers:",
            descricao="Cenários operacionais, combinações vetoriais e envelopes rastreáveis.",
            aliases=("Casos de carga", "Combinações de carga"),
            provedor_relatorio="carregamentos",
        ),
        ModuloTecnico(
            id="cargas_esqueleto",
            titulo="Cargas do esqueleto",
            versao="1.0",
            pagina="app_pages/cargas_esqueleto.py",
            grupo_navegacao="Cargas e vento",
            ordem=10,
            icone=":material/grid_view:",
            descricao=(
                "O que não está no modelo do esqueleto (piso, guarda-corpo, escadas, equipamentos, "
                "tubulações, ligações, sobrecarga) como cargas características nas barras."
            ),
            aliases=("Cargas para o modelo", "Cargas do piso e acessórios"),
        ),
        ModuloTecnico(
            id="esforcos_modelo",
            titulo="Esforços do modelo",
            versao="1.0",
            pagina="app_pages/esforcos_modelo.py",
            grupo_navegacao="Modelo estrutural",
            ordem=10,
            icone=":material/upload_file:",
            descricao=(
                "Resultados do SolidWorks Simulation (forças das vigas e reações) conferidos contra o "
                "plano de cargas, combinados ponto a ponto e verificados barra a barra pela NBR 8800."
            ),
            aliases=("Esforços do SolidWorks", "Verificação das barras do modelo"),
        ),
        ModuloTecnico(
            id="colunas_do_modelo",
            titulo="Pilares do modelo",
            versao="1.0",
            pagina="app_pages/colunas_do_modelo.py",
            grupo_navegacao="Modelo estrutural",
            ordem=12,
            icone=":material/view_column:",
            descricao=(
                "Todos os pilares do modelo do SolidWorks com os travamentos lidos do esqueleto, "
                "em x e em y: o K de cada trecho pela Tabela E.1 e a verificação pela NBR 8800."
            ),
            aliases=("Colunas do modelo", "Pilares do modelo", "Travamentos dos pilares"),
        ),
        ModuloTecnico(
            id="reacoes_nas_bases",
            titulo="Reações nas bases",
            versao="1.0",
            pagina="app_pages/reacoes_nas_bases.py",
            grupo_navegacao="Modelo estrutural",
            ordem=14,
            icone=":material/foundation:",
            descricao=(
                "A força e o momento de cada pé, caso a caso e sem combinar, para quem projeta a "
                "fundação: a ação na fundação e a reação no apoio, o sistema de coordenadas e o "
                "Excel."
            ),
            aliases=("Reações das bases", "Cargas para a fundação"),
        ),
        ModuloTecnico(
            id="sensores_do_modelo",
            titulo="Sensores do modelo",
            versao="1.0",
            pagina="app_pages/sensores_do_modelo.py",
            grupo_navegacao="Modelo estrutural",
            ordem=15,
            icone=":material/sensors:",
            descricao=(
                "O quadro dos sensores do gerenciador de casos de carga do SolidWorks (tensão, "
                "deslocamento, fator de segurança) conferido contra o plano de cargas: escoamento "
                "nas ELU, deslocamento nas ELS e o quadro completo no memorial."
            ),
            aliases=("Sensores do SolidWorks", "Resultados do gerenciador de casos de carga"),
        ),
        ModuloTecnico(
            id="modelo_3d",
            titulo="Modelo em 3D",
            versao="1.0",
            pagina="app_pages/modelo_3d.py",
            grupo_navegacao="Modelo estrutural",
            ordem=30,
            icone=":material/deployed_code:",
            descricao=(
                "O esqueleto do SolidWorks em 3D com o perfil real das barras, chapas, escadas e "
                "guarda-corpos (detalhados ou como casca translúcida), cargas, apoios e reações; a "
                "vista registrada vai ao memorial."
            ),
            aliases=("Modelo 3D", "Vista 3D", "Visualização 3D"),
        ),
        ModuloTecnico(
            id="analise_estatica",
            titulo="Análise estática",
            versao="1.1",
            pagina="app_pages/analise_estatica.py",
            grupo_navegacao="Análises avançadas",
            ordem=10,
            icone=":material/analytics:",
            descricao="Estado plano de tensões, equivalentes e margens estáticas.",
        ),
        ModuloTecnico(
            id="vento_nbr6123",
            titulo="Vento em edificações",
            versao="1.0",
            pagina="app_pages/vento_nbr6123.py",
            grupo_navegacao="Cargas e vento",
            ordem=30,
            icone=":material/air:",
            descricao=(
                "Forças do vento em edificações pela NBR 6123:2023: pressão dinâmica, coeficientes "
                "por zona de paredes e telhado, pressão interna, vedações, arrasto, torção e "
                "cargas do pórtico transversal."
            ),
            aliases=(
                "Vento nas estruturas",
                "Vento",
                "NBR 6123",
                "Ação do vento",
                "Forças do vento",
                "Pressão do vento",
                "Cargas de vento",
                "Galpão",
            ),
        ),
        ModuloTecnico(
            id="vento_estrutura_aberta",
            titulo="Vento em estruturas abertas",
            versao="1.0",
            pagina="app_pages/vento_estrutura_aberta.py",
            grupo_navegacao="Cargas e vento",
            ordem=20,
            icone=":material/air:",
            descricao=(
                "Vento em plataformas, mezaninos e pipe racks pela NBR 6123:2023 (capítulo 8): "
                "pórticos como reticulados com proteção η, guarda-corpos e equipamentos; forças por "
                "nível, nos nós e nas barras para o modelo."
            ),
            aliases=(
                "Vento em plataforma",
                "Vento estrutura aberta",
                "Reticulados",
                "Pipe rack vento",
                "Forças do vento nos pórticos",
            ),
        ),
        ModuloTecnico(
            id="flambagem_colunas",
            titulo="Flambagem de colunas",
            versao="3.0",
            pagina="app_pages/flambagem_colunas.py",
            grupo_navegacao="Estrutura metálica",
            ordem=20,
            icone=":material/architecture:",
            descricao=(
                "Barra inteira comprimida ou flexocomprimida pela NBR 8800:2008, pelo Projeto "
                "NBR 8800:2025 e pelo AISC 360-16: todos os modos, B_1, interação N + Mx + My "
                "e critério Anglo."
            ),
            aliases=(
                "Flambagem",
                "Euler",
                "Índice de esbeltez",
                "NBR 8800",
                "AISC 360",
                "Coluna",
            ),
        ),
        ModuloTecnico(
            id="vigas_eixos",
            titulo="Vigas e eixos",
            versao="1.0",
            pagina="app_pages/vigas_eixos.py",
            grupo_navegacao="Elementos de máquinas",
            ordem=20,
            icone=":material/linear_scale:",
            descricao=(
                "Diagramas de cortante e momento, linha elástica, torção e "
                "cargas combinadas em barras retas."
            ),
            aliases=(
                "Viga",
                "Vigas",
                "Eixos",
                "Diagramas de esforços",
                "Linha elástica",
                "Cortante e momento",
            ),
            provedor_relatorio="vigas_eixos",
        ),
        ModuloTecnico(
            id="analise_fadiga",
            titulo="Análise de fadiga",
            versao="1.2",
            pagina="app_pages/analise_fadiga.py",
            grupo_navegacao="Análises avançadas",
            ordem=30,
            icone=":material/cycle:",
            descricao="Resistência à fadiga, critérios de tensão média e vida estimada.",
        ),
        ModuloTecnico(
            id="assistente_cargas",
            titulo="Cálculo de peças",
            versao="2.1",
            pagina="app_pages/assistente_cargas.py",
            grupo_navegacao="Elementos de máquinas",
            ordem=60,
            icone=":material/manufacturing:",
            descricao="Parafusos, vigas, barras, perfis e elementos de máquinas.",
            aliases=("Assistente de cargas",),
        ),
        ModuloTecnico(
            id="desenhar_secao",
            titulo="Desenhar seção",
            versao="1.0",
            pagina="app_pages/desenhar_secao.py",
            grupo_navegacao="Seções e materiais",
            ordem=61,
            icone=":material/draw:",
            descricao="Prancheta de seções: propriedades, torção e uso em qualquer cálculo.",
        ),
        ModuloTecnico(
            id="circulo_mohr",
            titulo="Círculo de Mohr",
            versao="1.1",
            pagina="app_pages/circulo_mohr.py",
            grupo_navegacao="Análises avançadas",
            ordem=40,
            icone=":material/donut_large:",
            descricao="Transformações, tensões principais e estados 2D/3D.",
        ),
        ModuloTecnico(
            id="ajustes_e_tolerancias",
            titulo="Ajustes e tolerâncias",
            versao="1.0",
            pagina="app_pages/ajustes_e_tolerancias.py",
            grupo_navegacao="Elementos de máquinas",
            ordem=42,
            icone=":material/settings_input_component:",
            descricao=(
                "Tolerâncias ISO de furo e eixo pela NBR 6158, folga ou interferência, aperto do "
                "ajuste prensado e o ajuste que segura o torque."
            ),
            aliases=("Tolerâncias ISO", "Ajuste prensado", "H7/s6", "NBR 6158"),
        ),
        ModuloTecnico(
            id="montador_formulas",
            titulo="Montador de fórmulas",
            versao="1.0",
            pagina="app_pages/montador_formulas.py",
            grupo_navegacao="Elementos de máquinas",
            ordem=45,
            icone=":material/function:",
            descricao="Blocos de seção, esforços e critério, com a fórmula isolada na grandeza.",
        ),
        ModuloTecnico(
            id="montador_fluidos",
            titulo="Montador de fluidos",
            versao="1.0",
            pagina="app_pages/montador_fluidos.py",
            grupo_navegacao="Fluidos e térmica",
            ordem=70,
            icone=":material/water_drop:",
            descricao="Blocos de fluido, tubulação e verificação, com a fórmula isolada.",
        ),
        ModuloTecnico(
            id="montador_termico",
            titulo="Montador térmico",
            versao="1.0",
            pagina="app_pages/montador_termico.py",
            grupo_navegacao="Fluidos e térmica",
            ordem=72,
            icone=":material/thermostat:",
            descricao=(
                "Blocos de estado do fluido, equipamentos e ciclos, com as propriedades da "
                "CoolProp e a fórmula isolada."
            ),
            aliases=("Termodinâmica", "Ciclo Rankine", "Refrigeração", "Compressor", "Turbina"),
        ),
        ModuloTecnico(
            id="montador_processos",
            titulo="Montador de processos",
            versao="1.0",
            pagina="app_pages/montador_processos.py",
            grupo_navegacao="Fluidos e térmica",
            ordem=73,
            icone=":material/hub:",
            descricao=(
                "Blocos de fluidos e térmicos na mesma prancheta: a corrente vira a linha de "
                "tubulação, e a perda do tubo volta para a corrente."
            ),
            aliases=("Fluidos e térmica", "Termofluidos"),
        ),
        ModuloTecnico(
            id="circuito_fechado",
            titulo="Circuito fechado",
            versao="1.0",
            pagina="app_pages/circuito_fechado.py",
            grupo_navegacao="Fluidos e térmica",
            ordem=75,
            icone=":material/autorenew:",
            descricao=(
                "Circuito de resfriamento desenhado, com ramais: hidráulica, temperaturas em "
                "regime e no tempo, dry cooler, chiller e vaso de expansão."
            ),
            aliases=("Circuito de resfriamento", "Dry cooler", "Chiller", "Vaso de expansão"),
        ),
        ModuloTecnico(
            id="calor_no_tempo",
            titulo="Calor no tempo",
            versao="1.0",
            pagina="app_pages/calor_no_tempo.py",
            grupo_navegacao="Fluidos e térmica",
            ordem=74,
            icone=":material/local_fire_department:",
            descricao=(
                "Condução transiente em parede, cilindro, esfera e na seção desenhada, em "
                "animação, conferida com a solução exata em série."
            ),
            aliases=("Condução transiente", "Aquecimento de peça", "Resfriamento de peça"),
        ),
        ModuloTecnico(
            id="tanques_e_linhas",
            titulo="Tanques e linhas no tempo",
            versao="1.0",
            pagina="app_pages/tanques_e_linhas.py",
            grupo_navegacao="Fluidos e térmica",
            ordem=71,
            icone=":material/water_full:",
            descricao=(
                "Tanque enchendo, esvaziando ou esquentando e linha partindo (vazão e "
                "temperatura), em animação."
            ),
            aliases=("Esvaziamento de tanque", "Partida de bomba", "Regime transiente"),
        ),
        ModuloTecnico(
            id="rede_de_tubos",
            titulo="Rede de tubos",
            versao="1.0",
            pagina="app_pages/rede_de_tubos.py",
            grupo_navegacao="Fluidos e térmica",
            ordem=71,
            icone=":material/lan:",
            descricao=(
                "Rede de tubos com ramais e malhas, com reservatórios e bombas: vazão, velocidade e "
                "perda de cada trecho e pressão de cada nó."
            ),
            aliases=("Rede de distribuição", "Hardy Cross"),
        ),
        ModuloTecnico(
            id="analise_sensibilidade",
            titulo="Análise de sensibilidade",
            versao="1.0",
            pagina="app_pages/analise_sensibilidade.py",
            grupo_navegacao="Análises avançadas",
            ordem=50,
            icone=":material/tune:",
            descricao="Influência local, Monte Carlo e risco de não atendimento.",
        ),
        ModuloTecnico(
            id="projeto_parafusos",
            titulo="Projeto de parafusos",
            versao="1.0",
            pagina="app_pages/projeto_parafusos.py",
            grupo_navegacao="Estrutura metálica",
            ordem=20,
            icone=":material/build:",
            descricao="Verificação orientativa de juntas e grupos parafusados.",
        ),
        ModuloTecnico(
            id="degrau_escada",
            titulo="Escada em grade",
            versao="1.0",
            pagina="app_pages/degrau_escada.py",
            grupo_navegacao="Estrutura metálica",
            ordem=10,
            icone=":material/stairs:",
            descricao=(
                "Degrau de escada industrial em grade de piso eletrofundida (Selmec DS): "
                "espelho, piso, lances, 64 modelos, flexão, flechas e parafusos, com NR-12, "
                "NR-22, Critério Anglo, NBR 8800 e ISO 14122-3."
            ),
            aliases=(
                "Degrau de escada em grade",
                "Degrau de escada",
                "Escada industrial",
                "Grade de piso",
                "Degraus Selmec",
                "Escada NR-12",
            ),
        ),
        ModuloTecnico(
            id="escada_marinheiro",
            titulo="Escada marinheiro",
            versao="1.0",
            pagina="app_pages/escada_marinheiro.py",
            grupo_navegacao="Estrutura metálica",
            ordem=10,
            icone=":material/stairs:",
            descricao=(
                "Escada fixa vertical, com ou sem gaiola: medidas da NR-12 (Anexo III, item 13), "
                "degrau e montantes pela NBR 8800 e forças nos suportes."
            ),
            aliases=(
                "Escada vertical",
                "Escada tipo marinheiro",
                "Escada fixa vertical",
                "Gaiola de proteção",
            ),
        ),
        ModuloTecnico(
            id="viga_de_piso",
            titulo="Vigas de piso",
            versao="1.0",
            pagina="app_pages/viga_de_piso.py",
            grupo_navegacao="Estrutura metálica",
            ordem=10,
            icone=":material/view_week:",
            descricao=(
                "Viga que apoia a grade da plataforma: combinações da NBR 8800, flexão com FLT, "
                "cortante, flecha pelo critério Anglo e pela NBR, reação para a ligação e o perfil "
                "mais leve que atende."
            ),
            aliases=("Viga de piso", "Viga da plataforma", "Viga de grade"),
        ),
        ModuloTecnico(
            id="forcas_localizadas",
            titulo="Forças localizadas na alma",
            versao="1.0",
            pagina="app_pages/forcas_localizadas.py",
            grupo_navegacao="Estrutura metálica",
            ordem=10,
            icone=":material/vertical_align_bottom:",
            descricao=(
                "Mesa e alma de perfil I/H sob reação de apoio, pé de equipamento ou viga que "
                "apoia (NBR 8800:2025, 5.7): flexão local da mesa, escoamento, enrugamento, "
                "flambagem lateral e instabilidade da alma, e os enrijecedores (5.7.9)."
            ),
            aliases=(
                "Enrijecedores",
                "Enrugamento da alma",
                "Escoamento local da alma",
                "Web crippling",
            ),  # fmt: skip
        ),
        ModuloTecnico(
            id="monovia",
            titulo="Viga de monovia",
            versao="1.0",
            pagina="app_pages/monovia.py",
            grupo_navegacao="Estrutura metálica",
            ordem=10,
            icone=":material/conveyor_belt:",
            descricao=(
                "Viga de talha com rodas na mesa inferior: impacto, força lateral, flexão vertical "
                "e lateral, cortante, flexão local da mesa sob as rodas (EN 1993-6), flechas e a "
                "mesa no apoio."
            ),
            aliases=("Monovia", "Viga de talha", "Monorail"),
        ),
        ModuloTecnico(
            id="viga_mista",
            titulo="Viga mista",
            versao="1.0",
            pagina="app_pages/viga_mista.py",
            grupo_navegacao="Estrutura metálica",
            ordem=10,
            icone=":material/layers:",
            descricao=(
                "Viga mista biapoiada com conectores tipo pino com cabeça (NBR 8800:2025, Anexo "
                "L): largura efetiva, interação completa ou parcial, grau mínimo de interação, "
                "construção não escorada, flecha com I efetivo e espaçamento dos conectores."
            ),
            aliases=("Viga mista de aço e concreto", "Conectores de cisalhamento", "Stud bolt"),
        ),
        ModuloTecnico(
            id="contencao_lateral",
            titulo="Contenção lateral (travamentos)",
            versao="1.0",
            pagina="app_pages/contencao_lateral.py",
            grupo_navegacao="Estrutura metálica",
            ordem=10,
            icone=":material/fence:",
            descricao=(
                "Força e rigidez mínimas dos travamentos (NBR 8800:2025, 4.12): pilares, vigas "
                "com contenção de translação e de torção (nodal ou contínua), comparadas com a "
                "barra de travamento ou a viga transversal."
            ),
            aliases=("Travamentos", "Contenção de torção", "Bracing"),
        ),
        ModuloTecnico(
            id="aberturas_alma",
            titulo="Aberturas na alma",
            versao="1.0",
            pagina="app_pages/aberturas_alma.py",
            grupo_navegacao="Estrutura metálica",
            ordem=10,
            icone=":material/radio_button_unchecked:",
            descricao=(
                "Furos circulares ou retangulares na alma de vigas (NBR 8800:2025, Anexo F): "
                "dispensa de F.3 e, fora dela, momento e cortante na abertura com interação e "
                "limites de proporção do AISC Design Guide 2."
            ),
            aliases=("Furo na alma", "Web openings"),
        ),
        ModuloTecnico(
            id="tercas_formadas_a_frio",
            titulo="Terças e travessas",
            versao="1.0",
            pagina="app_pages/tercas.py",
            grupo_navegacao="Estrutura metálica",
            ordem=10,
            icone=":material/roofing:",
            descricao=(
                "Terças e travessas em perfil U enrijecido formado a frio (NBR 14762:2010): seção "
                "efetiva, FLT entre linhas de corrente, distorcional, sucção do vento pelo Anexo "
                "F, cortante, flexão oblíqua e flechas."
            ),
            aliases=("Terça", "Travessa de fechamento", "Perfil formado a frio", "NBR 14762"),
        ),
        ModuloTecnico(
            id="fadiga_estrutural",
            titulo="Fadiga da estrutura",
            versao="1.0",
            pagina="app_pages/fadiga_estrutural.py",
            grupo_navegacao="Estrutura metálica",
            ordem=40,
            icone=":material/cyclone:",
            descricao=(
                "Fadiga de estruturas de aço pela categoria do detalhe (NBR 8800:2025, Anexo H): "
                "número de ciclos, faixa de variação de tensões e faixa admissível da Tabela H.1, "
                "inclusive soldas de penetração parcial (C', C''), cisalhamento na solda e parafusos."
            ),
            aliases=("Fadiga de estruturas metálicas", "Categoria de detalhe", "Anexo H"),
        ),
        ModuloTecnico(
            id="incendio",
            titulo="Estrutura em incêndio",
            versao="1.0",
            pagina="app_pages/incendio.py",
            grupo_navegacao="Estrutura metálica",
            ordem=40,
            icone=":material/local_fire_department:",
            descricao=(
                "Método simplificado da NBR 14323: temperatura do aço pela curva-padrão com ou sem "
                "proteção, fatores de redução e resistência a quente de pilar, tirante e viga na "
                "combinação de incêndio, para o TRRF da NBR 14432."
            ),
            aliases=("Situação de incêndio", "TRRF", "Proteção contra fogo", "NBR 14323"),
        ),
        ModuloTecnico(
            id="ligacoes_estruturais",
            titulo="Ligações estruturais",
            versao="1.0",
            pagina="app_pages/ligacoes_estruturais.py",
            grupo_navegacao="Estrutura metálica",
            ordem=10,
            icone=":material/link:",
            descricao=(
                "Chapa simples e dupla cantoneira viga–viga e viga–pilar (NBR 8800), perfil "
                "formado a frio parafusado (NBR 14762) e ligações soldadas — grupo de filetes, "
                "barra na chapa de nó e chapa no apoio (filete, penetração total ou parcial) —, "
                "com a figura da ligação, as verificações e o memorial."
            ),
            aliases=(
                "Ligação viga-viga",
                "Ligação viga-pilar",
                "Chapa simples",
                "Ligação parafusada perfil frio",
                "Solda de filete",
                "Solda de penetração",
                "Cantoneira soldada",
            ),
        ),
        ModuloTecnico(
            id="contraventamento_estrutura",
            titulo="Contraventamento",
            versao="1.0",
            pagina="app_pages/contraventamento_estrutura.py",
            grupo_navegacao="Estrutura metálica",
            ordem=30,
            icone=":material/grid_on:",
            descricao=(
                "Contraventamento vertical de plataformas, mezaninos e pipe racks: vento por "
                "reticulados (NBR 6123:2023, cap. 8), combinações ELU/ELS com forças nocionais, "
                "B₂, diagonais (cantoneira, tubo ou tirante), ligações e deslocamentos."
            ),
            aliases=(
                "Contraventamento de estruturas abertas",
                "Contraventamento de plataforma",
                "Estrutura aberta",
                "Plataforma aberta",
                "Pipe rack",
                "Mezanino",
                "Diagonais de contraventamento",
                "Vento em reticulados",
            ),
        ),
        ModuloTecnico(
            id="emenda_pilar",
            titulo="Emenda de pilar",
            versao="1.0",
            pagina="app_pages/emenda_pilar.py",
            grupo_navegacao="Estrutura metálica",
            ordem=30,
            icone=":material/vertical_split:",
            descricao=(
                "Emenda de pilar W/HP com uma tala externa em cada mesa e duas talas na alma: "
                "distribuição de N, M e V pelo SCI P207, esforço mínimo da NBR 8800 6.1.6.2, "
                "parafusos, talas, contato usinado, deslizamento e disposições construtivas."
            ),
            aliases=("Emenda de coluna", "Column splice", "Talas de emenda", "Emenda parafusada"),
        ),
        ModuloTecnico(
            id="ligacao_rigida",
            titulo="Ligação rígida viga–pilar",
            versao="1.0",
            pagina="app_pages/ligacao_rigida.py",
            grupo_navegacao="Estrutura metálica",
            ordem=30,
            icone=":material/join_inner:",
            descricao=(
                "Chapa de extremidade estendida com 4 parafusos na mesa tracionada (4E): "
                "parafusos, linhas de plastificação da chapa e da mesa do pilar (AISC 358), "
                "soldas, alma e painel de alma do pilar e enrijecedores (NBR 8800:2025, 5.7)."
            ),
            aliases=(
                "Ligação de momento",
                "Chapa de extremidade",
                "End plate",
                "Ligação engastada",
            ),  # fmt: skip
        ),
        ModuloTecnico(
            id="nos_tubulares",
            titulo="Nós de treliça tubular",
            versao="1.0",
            pagina="app_pages/nos_tubulares.py",
            grupo_navegacao="Estrutura metálica",
            ordem=30,
            icone=":material/hive:",
            descricao=(
                "Ligações soldadas entre tubos de treliça (EN 1993-1-8, capítulo 7; NBR 16239): "
                "nós T, Y, X e K/N com afastamento em tubos circulares ou retangulares, com a "
                "faixa de validade e os modos de falha do banzo e da diagonal."
            ),
            aliases=("Ligação de tubos", "Treliça tubular", "NBR 16239"),
        ),
        ModuloTecnico(
            id="ligacao_contraventamento",
            titulo="Ligação de contraventamento",
            versao="1.0",
            pagina="app_pages/ligacao_contraventamento.py",
            grupo_navegacao="Estrutura metálica",
            ordem=30,
            icone=":material/hub:",
            descricao=(
                "Chapa de nó de contraventamento em canto viga–coluna pelo Método das Forças "
                "Uniformes (AISC Design Guide 29): forças nas interfaces, parafusos, Whitmore, "
                "bloco de cisalhamento, flambagem da chapa, soldas e alma, em LRFD ou ASD."
            ),
            aliases=(
                "Contraventamento",
                "Chapa de nó",
                "Gusset",
                "Método das Forças Uniformes",
                "Ligação de contraventamento vertical",
                "Design Guide 29",
            ),
        ),
        ModuloTecnico(
            id="placa_de_base",
            titulo="Placas de base",
            versao="1.0",
            pagina="app_pages/placa_de_base.py",
            grupo_navegacao="Estrutura metálica",
            ordem=40,
            icone=":material/anchor:",
            descricao=(
                "Base de pilar de perfil I ou H pela NBR 8800:2025 (6.7): casos C1 a T3, espessura "
                "da placa, chumbadores, cortante por atrito, placa de cisalhamento ou arruelas "
                "soldadas, Tabela 18, desenho em planta e corte e a base mais leve que atende."
            ),
            aliases=(
                "Placa de base",
                "Base de pilar",
                "Chumbadores",
                "Chumbador",
                "Placa de base NBR 8800",
            ),
        ),
        ModuloTecnico(
            id="estruturas_aco",
            titulo="Barras, treliças e pórticos",
            versao="1.1",
            pagina="app_pages/estruturas_aco.py",
            grupo_navegacao="Estrutura metálica",
            ordem=40,
            icone=":material/domain:",
            descricao="Barras, ligações, combinações e modelos estruturais 2D.",
            aliases=("Estruturas de aço",),
        ),
    )
    for modulo in modulos:
        registrar_modulo(modulo)


_registrar_padrao()
