# Redesign da plataforma — implementação da Especificação rev. 01 (01/12/2026)

Implementação real, no repositório, da "Especificação de redesign — Mecânica Toolkit, rev. 01".
Ficou em Streamlit (1.59.2): tudo o que a especificação pede tem componente nativo ou contorno
documentado, e **não foi preciso migrar** para outra tecnologia.

## 1. Inventário antes da mudança (etapa 0)

| Item | Estado encontrado |
|---|---|
| Rotas | `st.navigation` escondido + menu lateral próprio (`components/menu_lateral.py`); 68 páginas em `app_pages/`; `/` = `inicio.py` |
| `/gestao_projetos` | "Projeto ativo": um projeto por vez, jornada guiada e 10 abas dentro de um expander |
| `/painel_industrial` | "Carteira de projetos": métricas, tabela, vencimentos, próximos passos e "Dados e backup" |
| Persistência | SQLite (`%USERPROFILE%\MecanicaToolkit\projetos_industriais.sqlite3`); projeto inteiro em `payload_json`; controle de concorrência por `write_seq` |
| Autenticação | senha única opcional (`MECANICA_TOOLKIT_SENHA`); não há contas de usuário |
| Já existia | validação do projeto, dependências que marcam cálculo desatualizado, fluxo de situação com portões, checklist com prazos, revisões e linha do tempo, exportação JSON/CSV, backup, memorial Word/PDF |
| Lacunas | tarefas, planejamento (prazo, prioridade, disciplina, horas), progresso físico, Kanban/cronograma, notificações, consolidação de integridade, catálogo por disciplina, página de configurações |

## 2. O que mudou (requisito → alteração → teste)

| Requisito (página da especificação) | Alteração | Teste |
|---|---|---|
| Design system (02) | `.streamlit/config.toml`: paleta #0F172A/#334155/#2563EB/#F1F5F9, borda #E2E8F0, raio 8 px, títulos 28/20 px, cores de estado com variante de texto de contraste; logo em azul | revisão visual (capturas) |
| Navegação (03): Visão geral, Gestão, Painel, Cálculos técnicos, Documentos, Biblioteca técnica, Configurações | `core/navegacao.py` com áreas (`AREAS`) e grupos por disciplina; `components/menu_lateral.py` reescrito; página nova `app_pages/configuracoes.py` | `test_navegacao.py`, `test_workspace_fluxos.py::test_t01_*` |
| Cabeçalho com caminho, título, descrição, perfil e uma ação principal (03) | `components/ui.cabecalho_pagina` (todas as páginas: caminho + selo do projeto ativo) e `components/workspace_ui.cabecalho_workspace` (3 páginas: notificações, perfil, guia, botão principal) | `test_t01_rotas_abrem_com_caminho_titulo_e_mesmo_menu` |
| Projeto ativo com código, revisão e troca (03) | cartão na lateral com "Alterar projeto" | `test_t03_trocar_de_projeto_nao_mistura_tarefas_nem_resultados` |
| Busca global com categoria e destino (03) | busca da lateral acha páginas, casos e **projetos**; a opção termina com a categoria | `test_t01_a_busca_global_acha_projeto_e_abre_o_detalhe` |
| Favoritos e recentes por usuário (03) | `core/preferencias_menu.py` (favoritos, recentes, nome na agenda); editáveis na Visão geral e em Configurações | `test_favoritos_editados_na_visao_geral_vao_para_o_menu` |
| Notificações só de eventos reais (03) | `core/notificacoes.py`: não atendido, erro, desatualizado, prazo do projeto, tarefas e checklist vencidos, revisão pendente | `test_planejamento.py::test_notificacoes_*` |
| Visão geral (04) | `app_pages/inicio.py`: 4 indicadores com atalho à lista filtrada, projetos em andamento por prioridade/prazo, agenda, favoritos, retomada, horas por atividade (só com apontamento) | `test_visao_geral_pagina.py` |
| Carteira (05): resumo, lista, filtros combináveis, modos | `components/carteira_ui.py`: Lista, Kanban, Cronograma, Minha equipe sobre os mesmos registros; filtros na URL; exportar CSV; abrir, arquivar (com confirmação) e reabrir | `test_t02_*`, `test_paginas_gestao.py::test_carteira_*` |
| Detalhe do projeto (06): Resumo, Tarefas, Cálculos, Documentos, Revisões | `app_pages/gestao_projetos.py`: abas novas; o conteúdo das 10 abas antigas foi realocado sem reescrita | `test_paginas_gestao.py`, `test_jornada_projeto_pagina.py`, `test_robot.py` |
| Kanban de tarefas que grava o status (06) | `components/tarefas_ui.py`: caixa "Situação" em cada cartão grava na hora | `test_t02_tarefa_no_kanban_grava_a_situacao` |
| Indicadores com método declarado (06) | `core/planejamento.py`: progresso por pesos → manual → "não definido"; consumo e desvio de horas separados | `test_planejamento.py` |
| Painel industrial (07) | `app_pages/painel_industrial.py`: cartões das disciplinas (só páginas reais), continuar análise, integridade técnica, caminho do projeto | `test_t05_*`, `test_paginas_carregam.py` |
| Integridade técnica com 7 estados (08) | `core/integridade_tecnica.py` + `components/integridade_ui.py`: estado por registro e por verificação, consolidação que nunca aprova falha, aprovação formal separada, aviso ≥ 85 % | `test_integridade_tecnica.py`, `test_t05_resultado_de_112_porcento_*` |
| Premissa alterada sinaliza revalidação (09) | já feito pelo grafo de dependências; a carteira e a Visão geral passaram a contar pelo mesmo critério do Painel | `test_premissa_alterada_marca_o_calculo_como_desatualizado` |

## 3. Dados: o que foi gravado de novo

Sem migração do SQLite. O documento do projeto (`payload_json`) ganhou duas chaves, completadas
na leitura (`core/projeto_documento._validar_documento`):

- `planejamento`: disciplina, prioridade, início, prazo, horas previstas, progresso manual, projetistas;
- `tarefas`: título, descrição, responsável, prioridade, situação, início, prazo, horas previstas e
  realizadas, peso, marco, entregável ligado (documento do projeto ou memorial).

Projetos antigos abrem com as duas vazias. Duplicar e importar renovam os IDs das tarefas e
mantêm a ligação com o documento. Rótulos de estado, fórmulas, fatores e critérios dos módulos de
cálculo não foram tocados.

**Reversão:** voltar os arquivos (`git checkout -- <arquivos>`) e apagar os novos. A versão anterior
lê os projetos gravados pela nova (as chaves extras são preservadas e ignoradas). Antes de usar no
banco de trabalho, gere um backup em Configurações → Dados e backup.

## 4. Testes (matriz T01–T07)

| ID | Esperado | Obtido |
|---|---|---|
| T01 | As 3 rotas + Configurações abrem, com caminho e título do menu; `?vista=Projeto&aba=tarefas` abre o projeto na aba | passou (AppTest e navegador) |
| T02 | Criar, planejar, criar tarefa, filtrar, arquivar e reabrir gravam e aparecem em todos os modos | passou |
| T03 | Trocar o projeto ativo não mostra tarefas nem resultados do anterior | passou |
| T04 | Nenhum motor de cálculo alterado; resultados iguais | nenhum arquivo de cálculo no diff; suíte completa: 9 351 passaram, 0 falharam (inclui os casos de aceite); mypy e ruff limpos |
| T05 | Sem dados, resultado a 112 %, cálculo desatualizado e falha de gravação | passou (a falha mostra "Nada foi gravado" e não confirma) |
| T06 | Desktop e celular; cartões em 2/1 colunas, tabela densa com rolagem | conferido nas capturas (`tmp/capturas_redesign/`) |
| T07 | Exportação/importação/duplicação levam planejamento e tarefas | passou |

**Testes antigos ajustados (mudança de layout autorizada pela especificação, não de cálculo):**
`test_paginas_gestao.py` e `test_visao_geral_pagina.py` reescritos para as telas novas (com as
mesmas garantias: backup no banco em uso, conflito entre duas abas, semeadura do checklist);
`test_navegacao.py`, `test_load_cases_and_contracts.py` e `test_secao_desenhada.py` com os grupos
novos do menu; `test_robot.py` e `test_jornada_projeto_pagina.py` abrem a vista "Projeto";
`test_armazenamento_app.py` procura o "Dados e backup" em Configurações; `test_base_tecnica_pagina.py`
procura o caminho do projeto no Painel industrial; em `test_acesso.py`, os testes de "sair" e
"trocar a senha" partem de uma sessão já liberada (o login pelo formulário continua testado à
parte): o AppTest junta numa árvore só as telas de antes e depois do `st.rerun()` do login.

**Defeito achado e corrigido na verificação:** duplicar ou importar um projeto renova o id dos
documentos; a tarefa ligada a um documento passou a acompanhar o id novo (`core/project_crud.py`).

## 5. Limitações e o que não foi implementado

- **Continuar análise** abre o módulo do cálculo. Os campos voltam preenchidos na mesma sessão, mas
  um registro gravado em outro dia não repõe as entradas no formulário: elas aparecem no registro.
  Repor exigiria um mapeamento campo a campo por módulo (68 páginas).
- **Sobrecarga da equipe**: a capacidade de cada pessoa não é cadastrada, então não é avaliada.
- **Dependências entre tarefas** e **notificação de falha de geração do memorial** não existem como
  dado gravado; ficaram de fora em vez de serem simuladas.
- **Permissões por usuário**: o programa não tem contas (só a senha única); favoritos e nome valem
  para quem usa o mesmo banco.
- **Kanban**: troca de coluna pela caixa de situação (arrastar e soltar não é confiável no
  Streamlit, como a especificação prevê). O Kanban de *projetos* é só leitura: a situação do
  projeto continua mudando pelo fluxo com portões (aba Revisões), que confere verificador e
  aprovador.
- **Tema escuro**: não habilitado (prioridade baixa; o tema claro é o padrão pedido).
- O endereço usa o rótulo do controle: `?vista=Carteira` ou `?vista=Projeto`, `?modo=Kanban`.

## 6. Como executar

Sem dependência nova: `streamlit run app.py`. Para ver com dados de teste, o `.claude/launch.json`
tem `mecanica-toolkit-redesign-demo` (porta 8505, banco `tmp/demo_redesign`).
