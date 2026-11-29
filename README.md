# Mecânica Toolkit — projetos e análises industriais

Aplicação Streamlit para manter projetos industriais permanentes, registrar
base de projeto e cálculos, controlar pendências, consultar referências e
emitir memoriais modulares em Word e PDF. Os módulos técnicos transformam
cargas em tensões, analisam estados 2D/3D, fadiga e estruturas de aço.

## Como executar

```bash
pip install -r requirements.txt
streamlit run app.py
```

O aplicativo abre em `http://localhost:8501`. O menu lateral segue a ordem do trabalho
(`core/navegacao.py`, a mesma fonte da Visão geral, do título e do selo de cada página):
**Projeto**, **Cargas e vento**, **Modelo estrutural**, **Estrutura metálica** (submenus Barras e
vigas; Ligações e bases), **Entrega**, **Mecânica** (submenus Peças de máquinas; Tensões e fadiga;
Fluidos), **Seções e materiais** e **Referências e ajuda**. A busca do menu acha as páginas também
pelos nomes antigos (Assistente de cargas, Central de relatórios, Estruturas de aço…).

### Onde ficam os dados

O banco de projetos (`projetos_industriais.sqlite3`) fica na pasta de dados do
usuário — `%USERPROFILE%\MecanicaToolkit` no Windows,
`~/.local/share/mecanica_toolkit` nos demais sistemas — e não dentro do
repositório: um SQLite numa pasta sincronizada (OneDrive, Google Drive) é a
causa clássica de `database is locked` e de banco corrompido. (No Windows a
pasta fica na raiz do perfil, e não em `%LOCALAPPDATA%`, porque aplicativos
empacotados — o Claude Desktop, ao abrir o programa pela pré-visualização —
enxergam uma cópia privada de `AppData\Local`, e o banco gravado ali some
para o mesmo programa aberto num terminal comum.) Para usar outro arquivo
(banco de equipe, outra pasta local), defina a variável de ambiente
`MECANICA_TOOLKIT_DB` antes de abrir o programa:

```bash
set MECANICA_TOOLKIT_DB=D:\engenharia\projetos.sqlite3
```

Um banco antigo em `data/` é copiado para o novo lugar na primeira abertura e
renomeado para `.migrado`. O **Painel dos projetos** gera backups íntegros do
banco (`VACUUM INTO`, na pasta `backups/` ao lado do arquivo), exporta a
carteira inteira em JSON — com revisões e linha do tempo — e restaura esse
pacote num banco vazio ou parcial, sem sobrescrever projetos existentes.
Os catálogos (`data/*.json`, `data/materials.csv`) continuam no repositório.

### Versão web (Streamlit Cloud)

O disco do Streamlit Community Cloud é **temporário**: é apagado a cada reinício do aplicativo
(atualização do código, inatividade, manutenção), e os projetos salvos nele somem junto. Por isso a
versão web avisa "dados temporários" na barra lateral, oferece **Baixar meus projetos** em toda
página e, se você configurar um repositório **privado** do GitHub como espelho, copia cada
gravação para lá e traz tudo de volta quando o aplicativo sobe:

```toml
# Streamlit Cloud → Settings → Secrets
MECANICA_TOOLKIT_GITHUB_REPO = "seu-usuario/mecanica-toolkit-dados"
MECANICA_TOOLKIT_GITHUB_TOKEN = "github_pat_..."
```

Para **fechar o acesso**, defina também `MECANICA_TOOLKIT_SENHA` nos segredos: o aplicativo passa a
pedir a senha antes de mostrar qualquer projeto (`core/acesso.py`).

Passo a passo, variáveis, limites e cuidados (o aplicativo é público por padrão) em
[`docs/armazenamento_na_nuvem.md`](docs/armazenamento_na_nuvem.md). Sem essas variáveis nada sai do
computador.

## Interface

- tema técnico em azul-petróleo com barra lateral de alto contraste;
- logotipo próprio, tipografia consistente e ícones Material Symbols;
- cabeçalhos, cartões, indicadores e atalhos padronizados;
- navegação explícita e uma única página de tutoriais;
- indicação do projeto ativo nos cabeçalhos dos módulos.

### Painel dos projetos

- a carteira inteira numa tela: situação, revisão, prontidão, índice documental,
  bloqueios, pendências, avanço do checklist, prazos vencidos, registros vigentes
  e cálculos desatualizados de cada projeto;
- bloco de **atenção imediata** com os projetos que têm resultado não atendido,
  bloqueio, prazo vencido ou cálculo cuja fonte mudou;
- prazos vencidos e da semana de todos os projetos numa única tabela de cobrança;
- próximos passos sugeridos por projeto, na mesma ordem que a página do projeto
  recomenda, e abertura direta como projeto ativo;
- filtros por situação e cliente, busca por código, TAG ou responsável e
  exportação da carteira em CSV;
- **dados e backup**: caminho do banco em uso, backup íntegro com um clique,
  exportação da carteira inteira em JSON e restauração desse pacote.

### Projetos

- persistência local em SQLite na pasta de dados do usuário (ver *Onde
  ficam os dados*), configurável pela variável `MECANICA_TOOLKIT_DB`;
- gravações concorrentes detectadas: cada documento carrega o contador de
  gravações do banco, e uma segunda aba (ou outra pessoa num banco
  compartilhado) que tente gravar por cima de uma gravação mais nova é
  recusada com aviso, em vez de sobrescrevê-la em silêncio;
- identificação, cliente, unidade, área, TAG, processo e responsabilidades;
- base de projeto com documentos, carregamentos, condições, critérios e limitações;
- **critérios técnicos** do projeto — fator de segurança mínimo, utilização
  máxima, risco probabilístico, condições de operação, norma principal,
  referência dos fatores e unidades — lidos pelos módulos e pela validação;
  sem eles, vale o padrão do programa, e a validação avisa;
- casos de carga vetoriais, combinações com fatores explícitos e envelopes governantes;
- escopo físico para equipamentos, linhas, estruturas, sistemas e pontos críticos;
- **documentos de entrada** controlados: código, título, tipo, revisão,
  emitente e situação (vigente, aguardando recebimento, superado), com a
  validação apontando revisão ausente e documento superado ainda citado no escopo;
- matriz normativa com edição, aplicação, fonte e conferência no original;
- registros técnicos padronizados com entradas, resultados, premissas, alertas e
  conclusão; tabela de gestão com peça, atualidade das fontes, menor fator e
  utilização; um cálculo refeito **supera** o antigo (sai do memorial padrão e
  das cobranças, fica no histórico) ou pode ser excluído, com aviso sobre os
  cálculos que dependiam dele;
- checklist com responsável, **prazo como data**, estado, evidência e
  criticidade — itens vencidos e a vencer na semana são apontados na página, no
  painel e na validação;
- **modelos de checklist por tipo de projeto** (genérico, estrutura metálica,
  vaso de pressão/tanque, transportador de correia, eixo/elemento de máquina):
  o tipo escolhido na criação semeia a lista de verificação com responsável
  preenchido pelo papel (responsável, verificador, aprovador); um modelo pode
  ser aplicado depois a qualquer projeto sem duplicar itens, e
  `data/modelos_checklist_usuario.json` adapta ou acrescenta modelos da empresa;
- **fluxo de situação com portões**: elaboração → verificação exige verificador
  e um cálculo vigente; verificação → emitido exige aprovador, zero bloqueios e
  nenhum cálculo desatualizado, e cria revisão controlada; reabrir um projeto
  emitido também cria revisão;
- **linha do tempo** com cada salvamento, mudança de situação, registro técnico
  incluído, revisão e emissão de memorial;
- **comparação entre revisões** (ou entre uma revisão e o projeto atual), campo a
  campo, ignorando o que muda sozinho, com exportação em CSV;
- marcos de revisão restauráveis, duplicação, arquivamento, exclusão e
  exportação/importação JSON (com histórico e eventos);
- integração com o Assistente de projeto e com os módulos técnicos.

### Validação do projeto

- consolida bloqueios, pendências, atenções e informações do projeto inteiro;
- verifica identificação, responsabilidades, base de projeto, escopo físico e materiais;
- aponta referências sem edição ou ainda não conferidas no documento-fonte;
- detecta registros incompletos e critérios numéricos conhecidos, como utilização acima de 1;
- permite transformar um achado em item rastreável do checklist, já com
  responsável e prazo, ou converter todos os bloqueios de uma vez;
- cobra prazos vencidos do checklist, critérios técnicos definidos pelo projeto e
  documentos de entrada recebidos e revisados;
- mostra o que a validação significa para o fluxo (para onde a situação pode ir
  e o que trava cada passagem), resume achados por categoria e exporta a fila em CSV;
- calcula um índice de completude documental, explicitamente separado de conformidade ou aprovação.

### Memorial de cálculo

- **Projeto e entrega em uma jornada**: use **Carteira de projetos** para escolher, criar ou
  restaurar projetos e **Projeto ativo** para percorrer escopo, base, cálculos e entrega. O
  cadastro guiado salva cada etapa sob demanda e preserva a edição detalhada e os atalhos antigos;
- **cálculos manuais ou externos**: crie capítulos por modelo ou personalizados, associe a uma
  peça e registre grandezas, valores, unidades, fontes, método e conclusão. O programa não faz
  esses cálculos; um resultado declarado pelo responsável é identificado como externo;
- **composição como rascunho**: a seleção e os textos do memorial podem ser guardados antes da
  geração; o histórico guarda metadados e não arquiva cópias de Word e PDF;
- **juntar o projeto num documento**: o quadro das etapas (o que cada página registrou e o que
  falta) e o botão que deixa um de cada cálculo, na ordem do projeto, tirando os repetidos;
- **memorial de cálculo como molde**: os cálculos registrados entram completos
  (entradas, equações, resultados, figuras, premissas e conclusão) e todo campo
  que o programa não conhece sai como `[a preencher]`, localizável com Ctrl+F
  no Word; a conclusão geral e as recomendações ficam para o responsável;
- estrutura enxuta: identificação, resumo executivo, controle de revisões (com
  linhas em branco para as próximas), objetivo e escopo, base de projeto,
  escopo físico, materiais, quadro-resumo dos cálculos, memória de cálculo
  agrupada por peça, vigas e sensibilidade (só quando há registro do tipo),
  conclusão e aprovações — sem validação, checklist, matriz normativa, casos
  e combinações de carga, faixa de situação ou apêndices;
- **o que passou e o que não passou**: nas análises com tabela de verificações
  (flambagem de colunas e ligações parafusadas) o capítulo abre com o resultado
  (ATENDE, NÃO ATENDE ou ATENÇÃO, com a contagem e o que governa), traz os dados de
  entrada principais, o método e as premissas, lista **o que passou** — cada
  verificação com solicitante, resistente, aproveitamento, cálculo e referência — e
  **termina sempre com o que não passou**, o que pede atenção e o que o módulo manda
  conferir antes de emitir (ou com a declaração de que nada reprovou). O que não é
  critério (N_e, χ, λ…) vai numa tabela de valores de apoio;
- **várias análises no mesmo projeto**: cada análise é um capítulo, agrupado pela
  peça; o quadro-resumo conta o que passou e o que não passou em cada uma, a conclusão
  lista o que não passou em todo o projeto, análises de mesmo título ganham
  "(cálculo i de n)" e método, premissas e critérios iguais aparecem uma vez só
  (as seguintes citam o item da primeira);
- **para incluir em outro documento**: o perfil "Para incluir em outro documento" gera
  só os capítulos numerados — sem capa, resumo executivo, controle de revisões nem
  aprovações —, em títulos e tabelas padrão do Word, que assumem o estilo do
  documento que os receber;
- **memorial estrutural detalhado**: selecione esse perfil para acrescentar a concepção
  estrutural, vínculos, ações, combinações efetivamente processadas, modelo, serviço e
  conferências. A base de carregamentos cadastrada sugere o texto de ações; as referências
  vêm dos cálculos selecionados. Complete e revise os campos livres antes de gerar: eles
  ficam salvos no projeto e são reutilizados na emissão rápida. A conclusão também destaca
  o maior aproveitamento informado entre os cálculos selecionados, quando disponível;
- **as figuras da página entram no memorial**: a seção e a coluna em pé (Flambagem de colunas),
  o pilar mais carregado em pé (Pilares do modelo), a planta e o corte da ligação (Projeto de
  parafusos), a planta e as elevações do contraventamento, a viga de piso, o esquema de Vigas e
  eixos e as figuras dos casos do Cálculo de peças e da Desenhar seção, além do 3D, do vento, da
  escada, das ligações, das placas de base, das reações e dos sensores; o registro guarda o que é
  preciso e o memorial desenha de novo, conferindo que os números batem com os registrados;
- registros de Círculo de Mohr e de casos de carga não entram no memorial;
  registros superados ficam fora da seleção padrão;
- listas de resultados (reações de apoio, envoltória, esbeltez de paredes,
  ranking de sensibilidade) viram tabelas próprias;
- perfis de memorial completo, estrutural detalhado, memorial de cálculos, resumo executivo e capítulos para incluir
  em outro documento, com seleção independente das seções e dos registros anexados;
- controle de código, revisão, situação, elaboração, verificação e aprovação;
- Word editável e PDF gerados a partir do mesmo modelo de dados; o PDF usa uma
  fonte TrueType do sistema (Segoe UI, Arial, Calibri ou DejaVu), então σ, τ,
  √ e ≥ saem como o módulo os escreveu;
- provedores de seção independentes, permitindo que novos módulos acrescentem capítulos sem acoplamento ao renderizador;
- cada emissão entra num histórico próprio (documento, revisão, perfil,
  snapshot) e na linha do tempo do projeto.

## Recursos

### Caminho do projeto (estrutura metálica)

O programa ajuda a **conseguir as informações, registrar e anotar tudo e fazer as verificações**, junto
com o modelo (SolidWorks hoje; Robot Structural quando houver). O projeto segue cinco etapas, mostradas
na página inicial e nas páginas de cada etapa com o que o projeto ativo já tem
(`docs/fluxo_do_projeto.md`):

1. **Base técnica do projeto** — uma vez por projeto: critério do cliente (somente as normas ou o
   critério Anglo American AA-BR-DPST-DR-0001), V₀, S₁, terreno, S₃, tipo de estrutura (limite do
   deslocamento), sobrecarga, agressividade e vida útil. As páginas de vento, contraventamento,
   ligação e estruturas de aço começam com esses valores e mostram de onde vieram; a consulta do
   critério Anglo (sobrecargas, deslocamentos, mínimos, chumbadores, ligações, combinações, vibração,
   escadas, materiais e conflitos) fica na mesma página (`docs/criterio_anglo.md`).
2. **Ações** — cada página gera as suas; o vento de estruturas abertas sai por nível, por pórtico e
   em cada nó, com desenho e CSV.
3. **Plano de cargas** — as ações com código padrão (PP, PE, EQ, EO, SC, W0…W270, T±, PRV, HT, HL, MO,
   IM, EX), de onde vieram, as cargas para lançar no modelo e as combinações ELU e ELS numeradas, com
   CSV e a cobertura das combinações mínimas do critério Anglo (5.9).
4. **Verificações** — contraventamento, ligação, barras, parafusos, degraus; cada cálculo registrado.
5. **Memorial** — Word e PDF com os cálculos registrados.

### Visão geral

- recomenda o módulo a partir dos dados disponíveis;
- dá acesso direto ao projeto guiado e ao conversor;
- resume entradas e saídas de cada área;
- explica o fluxo de cálculo e a leitura dos diagnósticos.

### Assistente de projeto

- organiza o problema em quatro etapas: definição, objetivo, dados e plano, com rotas para os
  módulos de cálculo, entre eles Vento em edificações, Escada em grade e Ligação de
  contraventamento (esses três só abrem o módulo: os dados se preenchem na página);
- valida nome e coerência dos dados antes de avançar;
- recomenda a primeira análise e a sequência completa de módulos;
- mantém um checklist de DCL, geometria, material, cargas, critério e norma;
- mostra uma prévia das entradas já convertidas para a unidade do módulo;
- cria um projeto permanente, prepara o módulo inicial e mantém o roteiro no checklist.

### Conversor global de unidades

- converte 15 grandezas de engenharia;
- contempla unidades SI, usuais de projeto e sistema inglês;
- mostra todas as equivalências da categoria selecionada;
- permite inverter origem e destino para conferência;
- apresenta até seis algarismos significativos sem reduzir a precisão interna;
- destaca as unidades preferidas em cada módulo do aplicativo.

### Análise estática

- tensão equivalente de von Mises em estado plano;
- tensões principais e fatores de segurança;
- círculo de Mohr e gráfico de utilização de Sy e Sut;
- diagnóstico de margem contra escoamento.
- registro rastreável do cálculo no projeto industrial ativo.

### Análise de fadiga

- fatores de Marin para carga, tamanho, superfície, temperatura e confiabilidade;
- modelos de Norton e Shigley;
- concentração e sensibilidade ao entalhe;
- Goodman modificado, Soderberg, curva S–N e estimativa de vida;
- memorial em Word editável, com resumo executivo, referências, premissas, dados de entrada, memória de cálculo completa, resultados, conclusão, controle de revisões e aprovações;
- exportação complementar em PDF para impressão, sem faixa de situação.
- registro padronizado da avaliação no projeto industrial ativo.

### Vigas e eixos

- dois modos na mesma página: **viga ou eixo reto** e **peça ou pórtico desenhado** (o antigo
  Equilíbrio de uma peça): barras em qualquer direção, colunas e vigas, apoios e cargas inclinados,
  cabo, biela, atrito e apoio ao longo de um trecho, com as reações, se a peça para ou descola e os
  diagramas de N, V e M nas barras no jeito do Ftool, mesmo com apoio de sobra;
- viga **desenhada numa prancheta** (apoios, rótulas e cargas com clique e
  arraste, painel do item, medidas editáveis, Ctrl+Z), com a seção e o material nos campos de cima,
  a conta refeita a cada mudança e as reações no próprio desenho; o modo texto continua;
- barra reta com apoios de rolete, pino, engaste, engaste deslizante e trava axial;
- rótulas internas (vigas Gerber) e vãos contínuos isostáticos ou hiperestáticos;
- cargas pontuais, distribuídas uniformes e trapezoidais, momentos concentrados,
  carga axial, carga axial distribuída, torques e peso próprio;
- diagramas de esforço normal, cortante, momento fletor, linha elástica (flecha),
  rotação, torque e ângulo de torção;
- tensões combinadas: N/A ± M·c/I, V·Q/(I·t), T/Wt, von Mises e Tresca avaliados
  na fibra superior, na fibra inferior e na linha neutra (onde τ de V e de T
  somam em módulo — o sentido do torque não pode reduzir a tensão);
- perfis do catálogo com o centroide guardado (U, T, C idealizados e perfis
  cadastrados) ou estimado pela geometria (bitolas T em x e U em y), não com a
  meia altura; módulo de torção por família (Bredt para tubos, Roark para
  barras, J/t_máx só nos perfis abertos) e área de cisalhamento das mesas na
  flexão em torno de y;
- barra comprimida: fator de carga crítica no plano da flexão e estimativa
  fora do plano (eixo de menor inércia), na página, no registro e no memorial;
- posições quase coincidentes (menos de 0,01 % de L) caem no mesmo nó, em vez
  de gerar um elemento minúsculo e um falso "mecanismo"; malha e amostragem
  com teto, seção e material com verificação de plausibilidade (unidades
  trocadas viram erro ou aviso, não tensão absurda);
- verificação de flecha admissível por L/limite e fator de segurança ao escoamento;
- entrada por **texto e números** (uma instrução por linha) ou por formulário —
  os dois modos usam o mesmo interpretador;
- conferência automática do equilíbrio global e exportação dos diagramas em CSV;
- repasse da seção escolhida para o Círculo de Mohr, a Análise estática e a
  Análise de fadiga, com vínculo de origem — sem redigitar tensões;
- casos de carga nomeados e combinações: a barra é resolvida uma vez por
  combinação e o programa desenha a envoltória de V, M e flecha, apontando
  qual combinação governa cada grandeza;
- importação das combinações de carga do projeto ativo;
- material do catálogo do programa ou material qualificado do projeto, com
  o vínculo de rastreabilidade gravado no registro;
- meta de fator de segurança lida dos critérios do projeto ativo;
- efeito de segunda ordem (P–Δ) opcional e fator de carga crítica elástica,
  com aviso quando a compressão se aproxima da instabilidade; os diagramas
  de segunda ordem são recuperados em equilíbrio na configuração deformada
  (M e V contínuos, momento máximo a menos de 0,02 % da solução fechada de
  coluna-viga) e a conferência de ΣM inclui o momento P·Δ;
- capítulo próprio no memorial, com barras, esforços governantes, reações e
  combinações;
- registro rastreável do modelo e dos resultados no projeto industrial ativo.

### Desenhar seção

Prancheta para desenhar qualquer seção: chapas, círculos, polígonos e furos, com ímã nas bordas, 17 modelos prontos e perfis do catálogo. Mostra área, inércias, módulos, J, C_w e centro de cisalhamento a cada gesto, reconhece a forma pelo desenho e leva a seção ao catálogo, de onde ela aparece em todos os cálculos. Detalhes e conferências em `docs/desenhar_secao.md`.

### Montador de fórmulas

Prancheta de blocos: seção, esforços, critério e "Em função de". Devolve a equação isolada na medida, na carga ou no material, ponto a ponto da seção, e diz qual condição manda. Letra sem valor fica na fórmula. Com até três incógnitas, a busca testa as faixas e refina até convergir, pela menor área, pelo maior ou menor valor de uma letra, ou com todas as condições no limite. O momento entra em XX e em YY, pelo valor ou por força vezes distância, para achar a força ou a distância máxima. Blocos de viga e de potência trocam M, V e T pelas fórmulas deles, e von Mises, Tresca, DE-Goodman, flecha, Euler e giro podem ser ligados juntos. Detalhes e como acrescentar um bloco em `docs/montador_formulas.md`.

A prancheta tem biblioteca, inspetor e cartões com os valores de cada bloco. O bloco Fórmula própria recebe uma conta digitada, sem eval, e confere as unidades. "Escolher do catálogo" testa perfis, barras e tubos comerciais e devolve o mais leve que passa. A fadiga de eixo tem limite de fadiga por Marin, entalhe, quatro critérios e vida finita, com as contas do Cálculo de peças. A montagem sai em Word, com equação editável, e em Excel, com fórmulas vivas. Selecionar uma ligação mostra o que passa nela e os blocos que cabem no meio, com prévia. A página começa pela pergunta ("O que você quer descobrir?"), o fio solto no vazio da prancheta mostra só os blocos que cabem nele, e o que vem depois da resposta fica em abas. A biblioteca esconde o que não cabe na seção, no tipo de peça ou no fluido da montagem: com perfil I e Euler somem a pressão interna e as peças do eixo, e "Mostrar todos" traz tudo de volta. Para peças de eixo há engrenagem, polia, chaveta, cubo prensado, rolamento, fuso (parafuso de potência: torque, corpo, filetes, porca, flambagem e autotravamento, igual ao do Assistente), inclinação, rotação crítica e o eixo com trechos (ombros, rasgos, mancais e engrenagens numa conta só), e a página diz o que mais pesa na resposta. Blocos viram conjuntos reutilizáveis, a montagem é salva em arquivo ou registrada no projeto, e o bloco Cálculo registrado lê o resultado de outro cálculo por identidade e versão: se o registro mudar, o Montador avisa e a Validação do projeto marca como desatualizado.

Com **Casos de carga**, a mesma montagem roda com cargas diferentes (partida e regime, por exemplo): cada caso entra com as condições dele e a resposta sai do pior.

### Ajustes e tolerâncias

Furo e eixo pela NBR 6158 (ISO 286-1), de 0 a 500 mm: qualquer classe de A a U e de a a u, de IT1 a IT18, montada pelas Tabelas 1, 2 e 3 da norma. Dá os limites, a folga ou a interferência, a indicação para o desenho e o gráfico das zonas. Com interferência, calcula o aperto (pressão, torque que o atrito segura, tensões, prensagem e aquecimento para montar). A aba Escolher o ajuste testa os ajustes recomendados e aponta o mais leve que segura o torque sem escoar.

A aba **Cadeia de cotas** soma peças em fila (caixa, rolamentos, espaçador, anel), com afastamentos informados ou com a classe ISO de cada uma, e dá a folga final no pior caso e no estatístico (±3σ), o peso de cada peça na variação e a fração das montagens fora da folga exigida.

### Mecânica dos fluidos

O mesmo montador, com blocos de fluidos e unidades próprias: fluido, trechos com Darcy-Weisbach (Colebrook no turbulento e 64/Re no laminar), perdas localizadas, altura e potência de bomba, NPSH, velocidade máxima, pressão na profundidade, força em superfície plana, empuxo, arrasto, orifício ou venturi, canal (Manning) e golpe de aríete. Também tem curva da bomba com ponto de operação, tabela de peças que soma o K, peças pelo Crane (K = n·f_T, que muda com o diâmetro), tubos comerciais (aço pela ASME B36.10M do Sch 10 ao XXS, inox pela B36.19M e PVC soldável), gás em tubo longo isotérmico, válvula de controle pela IEC 60534-2-1 (com o aviso de cavitação) e placa de orifício e venturi pela ISO 5167, todos conferidos com a biblioteca `fluids`. A linha é em série, com a mesma vazão em todos os trechos. O fluido pode vir pela temperatura: a CoolProp dá ρ, μ e a pressão de vapor de água, etanol, glicóis, óleos térmicos e ar, e a temperatura (em °C, K ou °F) pode ser a letra pedida. Exemplos de livro são refeitos na Validação do projeto. Detalhes em `docs/montador_fluidos.md`.

### Montador térmico

A terceira parte do Montador, com as propriedades da CoolProp: estado do fluido (água e vapor, ar, refrigerantes, CO₂, amônia, glicóis, óleos térmicos), bomba, compressor, turbina, válvula, troca de calor, misturador e divisor, e as verificações de temperatura, título, superaquecimento, potência, calor, rendimento do ciclo e COP. Ciclos fecham em laço pelo bloco Circuito, a tabela de estados mostra cada ponto, e o diagrama T-s ou p-h, com a curva de saturação, mostra de relance o estado fora do lugar. O Rankine e a refrigeração com R134a de Çengel e Boles (Exemplos 10-1 e 11-1) são refeitos nos testes. Detalhes em `docs/montador_termico.md`.

### Montador de processos

Liga o térmico e os fluidos na mesma prancheta. O bloco Linha da corrente leva o estado do fluido para os blocos de tubulação (ρ, μ e pressão de vapor do estado, vazão ṁ/ρ), e o bloco Corrente depois da linha devolve à corrente a perda de carga e o desnível do tubo. Assim, o calor pedido acha a vazão, a velocidade dá o tubo, e a bomba térmica vence a caldeira, o tubo e a altura. As páginas de fluidos e do térmico têm um botão que leva a montagem inteira para lá. Detalhes em `docs/montador_processos.md`.

O núcleo das partes resolve antes as letras do meio, que nenhum campo dá mas uma igualdade da montagem fecha, e fecha laços de fios de valor. Aceita letras com sinal (calor que sai, trabalho, diferença de temperatura), e um resultado registrado de uma parte entra na outra já convertido pelo SI. Detalhes em `docs/montador_formulas.md`.

### Rede de tubos

Rede com ramais e malhas, um ou mais reservatórios e bombas, **desenhada numa prancheta** (reservatório, nó, tubo, dividir o tubo, mover, apagar, desfazer); o comprimento sai do desenho e as tabelas só completam cotas, vazões, diâmetros e materiais. A rede inteira é resolvida de uma vez (energia em cada trecho por Darcy-Weisbach e Colebrook, continuidade em cada nó, Newton nas vazões e nas cargas, o método do EPANET); a soma das perdas em cada malha fecha em zero, como em Hardy Cross. Sai a vazão, a velocidade e a perda de cada trecho, a pressão de cada nó, as verificações de pressão mínima e máxima e de velocidade, com o resultado no próprio desenho (o que não passa em vermelho), e o registro no projeto. A seção **Ao longo do dia** faz a simulação estendida, como o EPANET: tanques de nível variável e consumo hora a hora, com a rede animada (velocidade e sentido da água nos tubos, pressão nos nós, nível dos tanques) e a verificação do dia inteiro. Detalhes em `docs/rede_de_tubos.md`.

### Tanques e linhas no tempo

Quatro casos em animação, com as curvas no tempo ao lado:

- tanque enchendo ou esvaziando (orifício pela fórmula de Torricelli, tubo com atrito ou bomba,
  inclusive tanque horizontal), e dois tanques ligados até os níveis se igualarem (tempo de
  equalização);
- tanque esquentando ou esfriando (resistência ou serpentina, perda, vazão e termostato);
- partida da linha (coluna rígida, abrindo a válvula ou ligando a bomba, com o aviso de quando a
  onda de pressão conta);
- água quente chegando num tubo frio (a parede rouba calor no caminho; sai em quanto tempo e quanta
  água sai fria antes).

Setas andam nos tubos no sentido da água, e os gráficos marcam quando cada coisa estabiliza.
Tudo conferido com as soluções exatas nos testes. Detalhes em `docs/tanques_e_linhas.md`.

### Circuito fechado

Circuito de resfriamento (ou de aquecimento) desenhado numa prancheta: tubos, e em cima deles a
bomba, a fonte de calor (o equipamento a resfriar), dry cooler, chiller, válvula, filtro e tanque
pulmão, mais o vaso de expansão num ponto, com ramais em paralelo.

- **Hidráulica:** a vazão de cada ramal pela curva da bomba e as perdas de catálogo, e a pressão em
  cada ponto a partir do vaso, com o NPSH e o aviso de entrada de ar.
- **Regime permanente:** as temperaturas, com o dry cooler pelo ponto do catálogo (ε-NTU) e o
  chiller até a capacidade, e os dois com controle.
- **No tempo (animado):** da partida a frio até estabilizar, com o ar e a carga variando ao longo do
  dia e a pressão do vaso subindo com a dilatação.

Detalhes em `docs/circuito_fechado.md`.

### Calor no tempo

Condução de calor no tempo em parede, tubo, cilindro ou esfera, e na seção desenhada (2D). A peça
muda de cor numa animação, e ao lado ficam as curvas dos pontos, o perfil na espessura e o calor
guardado, com setas do calor em cada face. Responde em quanto tempo um ponto chega a uma
temperatura e em quanto tempo a peça estabiliza e equaliza (fica por igual por dentro), com a maior
diferença interna, que dá o choque térmico. A conta de uma dimensão é
comparada com a solução exata em série dos livros (Incropera e Çengel), e a de duas dimensões
corrige os degraus do contorno curvo para o comprimento de verdade. Detalhes em
`docs/calor_no_tempo.md`.

### Cálculo de peças e elementos de máquinas

66 casos, cada um com formulário próprio, verificações, avisos, hipóteses, referências, Word e
registro no memorial. A página abre num painel por pergunta, área e grupo, e cada caso mostra a
resposta ao lado dos dados (`docs/estatica_e_resistencia.md` e `docs/elementos_de_maquinas.md`):

- parafusos e roscas: parafuso sob força axial, com e sem pré-carga, arrancamento da rosca, torque de
  aperto e grupo de parafusos;
- vigas e flexão: reações, momentos e flecha com oito esquemas de apoio e cargas por tabela, flexão
  de uma seção e perfil de aço pela norma;
- barras e estruturas: força axial, torção, coluna, treliça plana, pórtico e console;
- peças, seções e chapas: equilíbrio de uma peça, seção montada e chapa tracionada com furo;
- transmissão: motor e redutor, engrenagens cilíndrica e cônica, sem-fim, correia, corrente e flange;
- eixos e cubos: eixo sobre dois mancais em dois planos (reações, diagramas, flecha, torção e rotação
  crítica), seção de eixo à fadiga com K_t e K_f, chaveta DIN 6885 e ajuste prensado pela NBR 6158;
- mancais e contato: rolamento (ISO 281 e regimes da NBR 8400), bucha, pino de articulação e Hertz;
- molas, freios e fusos: mola de compressão, freio ou embreagem de disco, freio de cinta e fuso;
- içamento pela NBR 8400: ações, cabo, tambor e polias, roda, peça de mecanismo, gancho e olhal;
- máquinas e vibração: desbalanceamento (ISO 21940), base de máquina e disco girante;
- hidráulica e tampas: cilindro hidráulico, tampa circular e chapa retangular;
- seção e tensão no ponto: barras, eixos, vigas, perfis, pinos e vasos, com varredura do ponto
  crítico e comparação com o material;
- encadeamento: o resultado de um caso abre o próximo já preenchido, do motor ao mancal.

### Casos e combinações de carga

- cenários permanentes para operação, partida, parada, emergência, teste, transporte, içamento e manutenção;
- forças, momentos, pressão relativa e variação de temperatura em um sistema de eixos comum;
- fatores explícitos vinculados a cada caso, sem atribuição automática de caráter normativo;
- envelope algébrico com combinação governante por componente;
- preservação do vetor completo para evitar misturar máximos não simultâneos;
- registro técnico versionado, rastreado pela validação (o memorial não reproduz casos e combinações).

### Círculo de Mohr e transformação de tensões

- estados 2D e 3D, tensões e direções principais;
- transformação para planos inclinados e tração em plano arbitrário;
- cisalhamento máximo, von Mises, Tresca e Rankine;
- três círculos de Mohr, invariantes e tabelas de transformação.
- registro 2D ou 3D no projeto permanente.

### Vento em edificações

Calcula a ação do vento numa edificação de planta retangular pela **ABNT NBR 6123:2023**
(`core/vento_*.py`; detalhes em `docs/vento_nbr6123.md`):

- **velocidade e pressão dinâmica**: `V_k = V₀·S₁·S₂·S₃` e `q = 0,613·V_k²`, com `S₁` por relevo,
  `S₂` das Tabelas 1 a 3 (classe pela superfície frontal de cada direção; Anexo A acima de 80 m) e
  `S₃` da Tabela 4 ou do Anexo B (nunca abaixo do mínimo do grupo);
- **`C_e` de cada zona** das paredes (Tabela 6) e do telhado plano, de duas águas (Tabela 7) e de uma
  água (Tabela 8), com `c_pe` médio nas zonas de altas sucções, nas duas direções do vento;
- **pressão interna** `c_pi` pelo item 6.3.2 (quatro faces, duas faces opostas, estanque, abertura
  dominante), com um caso de carga por valor;
- **vedações e fixações** (telhas, painéis, terças): pressão de projeto da classe A em cada zona;
- **forças globais**: soma das zonas, arrasto `F_a = q·C_a·A_e·f_v` (Figuras 4 e 5, lidas do gráfico),
  torção pela excentricidade, atrito, fator de vizinhança e vento de alta turbulência;
- **pórtico transversal**: carga por metro (normal ao elemento) de cada pilar e água, por direção do
  vento e faixa de posição, com a solução pelo solver 2D (reações, esforços e deslocamento);
- verificações de aplicabilidade (a/b, h/b, inclinação, T₁ ≤ 1 s, esbeltez), desenho da planta com as
  zonas, CSV das tabelas e **registro no projeto** — o memorial traz o resultado, o que passou, as
  tabelas e o que não passou;
- V₀, relevo, terreno, grupo e o S₃ do cliente começam com os valores da **base técnica** do projeto.

### Nomes das barras

Cada corpo do modelo do SolidWorks com um nome que diz o que ele é e onde está (detalhes em
`docs/nomes_das_barras.md`). O padrão é `PREFIXO-LOCAL` (`core/papel_pelo_nome.py`): o prefixo diz o
papel — P pilar, V viga, LG longarina, DG degrau, C contraventamento, MF mão-francesa, GC
guarda-corpo, PS piso, PT patamar, ES lance de escada, CH chapa sem carga, PC outra peça — e o resto,
o lugar: `P-A1` (pilar do cruzamento A1), `V-N1-A1-A2` (viga do nível 1 entre A1 e A2), `C-N0-B1-B2`,
`PS-N1-01`. A página (`core/nomes_das_barras.py`) lê o esqueleto, monta a grade pelos pés dos pilares
e os níveis pelas vigas e chapas de piso, sugere o papel de cada corpo (com a mão-francesa e o degrau
achados pela geometria) e o nome, e o PERFIL de cada item da lista de corte; a macro
`renomear_corpos.bas` aplica tudo no SolidWorks conferindo cada corpo pela geometria (centro de
massa na linha de centro, volume), em duas fases, com confirmação, relatório e arquivo para
desfazer. A leitura do modelo usa o papel do nome quando a geometria não o contradiz (pilar deitado,
viga em pé e chapa chamada de barra viram aviso e valem a posição), o PERFIL declarado vale como o
nome e a descrição juntos (exportar_lista_de_corte v7), e as trocas guardadas no projeto deixam um
estudo rodado antes da troca achar cada corpo no esqueleto novo.

### Esforços do modelo

O grupo **Modelo estrutural** tem três submenus:

- **Envio dos dados**: **Origem do modelo** (o projeto usa o SolidWorks ou o Autodesk Robot),
  **Enviar do Robot** e **Esforços do modelo** (envio do SolidWorks e verificação das barras da
  origem ativa).
- **Resultados do modelo**: **Reações nas bases**, para os dois modelos.
- **Ferramentas do SolidWorks**: nomes das barras, pilares do modelo, sensores, modelo em 3D e
  lista de material. Com o Robot ativo, essas páginas mandam trocar a origem.

#### Autodesk Robot

Em **Enviar do Robot**, envie o TXT exportado pelo Robot, uma planilha XLSX, CSV, cole as tabelas
ou envie a nota de cálculo **HTML ou RTF**. Use as tabelas **Nós** e **Barras**, a aba **Info** da
tabela de cargas para os casos e a tabela **Combinações**. Na aba **Valores** das tabelas de forças
e de reações, exporte as seis componentes. Inclua as extremidades e os pontos críticos nas barras e
exporte as reações nos eixos globais, com Z para cima. Confira as colunas, as unidades e a prévia
(ela mostra qual arquivo forneceu cada tabela) e salve a remessa com a revisão do modelo. O
projeto reaproveita o mapeamento compatível na próxima revisão.

O relatório completo (Arquivo → Composição de impressão → Salvar em RTF ou HTML) pode ir inteiro:
o programa escolhe as tabelas que usa e ignora as demais. As **combinações automáticas por norma**
(ELU, ELS) são reconhecidas pelo nome (`ELU/4` é a componente 4 da combinação ELU) e as
envoltórias `ELU+`, `ELU-`, `ELS+` e `ELS-` ficam fora: a verificação usa cada combinação. Inclua
as **Forças da aba Valores**; a aba Envoltória/Extremos (valores com `>>` e `<<`) é recusada. Os
perfis da base Gerdau do Robot (`W 200x22.5`, `L 64x64x6.1`, com altura ou aba e massa em kg/m)
e os aços (`ASTM A572 Gr.50`) são reconhecidos; o que não bater com um único perfil fica para
confirmar. O memorial recebe o quadro dos casos e combinações da revisão.

Se as Forças da aba Valores vierem só com os casos simples (o Robot mostra as combinações por norma como envoltórias `ELU+`/`ELU-`), cole também a tabela **Cargas → Combinações de tabela** (`ELU/1 = 1*1.25 + 2*1.25 + …`): em análise linear o programa monta cada combinação somando os casos simples com os fatores, nos mesmos pontos de cada barra, e o memorial traz a definição de cada uma. Nas Forças, use **pontos de divisão n = 5** (Seleção de valor da barra → Pontos) para pegar o momento no meio do vão. A tabela **Membros - definição** do relatório traz Ly e Lz de cada membro: o programa preenche L_x (eixo forte, Ly do Robot) e L_y (Lz do Robot) onde estiverem vazios.

As **reações de cada combinação** (para Placas de base e o botão Trazer do modelo) também saem pela soma das reações dos casos simples com os fatores. Para os **deslocamentos em serviço**, envie a tabela **Deslocamentos** dos nós (aba Valores): Esforços do modelo verifica o deslocamento horizontal dos nós contra H/limite do critério Anglo. A **flecha das vigas** precisa da tabela **Deflexões** das barras (com pontos de divisão), porque os nós não mostram o meio do vão.

As barras são verificadas com as **combinações já calculadas no Robot**: em **Casos e
combinações**, basta conferir o estado-limite e o tipo de análise. Combinar os casos simples no
Toolkit, pelo **Plano de cargas**, fica numa opção avançada. Confirme os perfis, os eixos fortes,
os materiais e os comprimentos de flambagem e verifique as barras em **Esforços do modelo**.
Cadastre o relatório do Robot em **Documentos de entrada** e vincule a referência da revisão.

Use **Trazer do modelo** para preencher as solicitações em **Placas de base**, **Emendas de
pilares**, **Ligações estruturais** e **Aberturas na alma**. A Central de relatórios identifica
os dados importados que foram usados e indica os registros afetados quando a remessa muda.

#### SolidWorks

Importa os resultados do **SolidWorks Simulation** (`core/esforcos_modelo.py`; detalhes em
`docs/esforcos_do_modelo.md`): "Listar forças da viga" e "Listar forças resultantes" de cada estudo
(um por caso de carga, com o código no nome). O programa lê o formato em português (cp1252, ponto de
milhar), converte para esforço interno com tração positiva, **confere as reações** contra o Plano de
cargas (caso vertical sem reação horizontal, forças concentradas equilibradas, área carregada) e
combina os casos **ponto a ponto** para achar o pior de cada barra (compressão, tração, momento
forte com o N junto, momento fraco, cortante, torque). A **torção** de cada barra é verificada pela
NBR 8800:2008 5.5.2: T_Rd e interação nos tubos, tensões elásticas (Saint-Venant) nos perfis abertos.
Perfil lido do nome da viga quando o
SolidWorks diz qual é; tabela das barras com perfil, tipo e eixo forte gravada no projeto.

A **leitura do modelo** (`core/leitura_do_modelo.py`) diz o que o programa entendeu: com o
`<peça>_esqueleto.csv` da macro, o tipo de cada barra pela posição (pilar, viga, contraventamento), o
comprimento e o perfil da seção real do modelo; barra a barra, pontas soltas, articuladas ou
rígidas e malha grossa; no conjunto, estudo majorado ou com outras cargas no PP (contra o aço do
esqueleto), gravidade esquecida num estudo duplicado, casos repetidos ou sem carga, modelo ou malha
que mudou entre os estudos, eixo vertical trocado, unidade errada e a 2ª ordem global (B₂). O botão
"Aplicar as sugestões" preenche a tabela das barras só onde está vazia — inclusive Lx, Ly e Lb pelos
travamentos do esqueleto (`core/travamentos.py`: onde outras barras se ligam a cada uma, em cada
direção; K = 1 com o B₂, balanço K = 2,1). O **eixo forte** de cada barra sai da seção (a direção 1
do Simulation na aresta reta mais longa, medida pela macro v6 ou pelo catálogo) e é conferido pelo
módulo resistente que o próprio Simulation usou (S = M/σ, com o "Listar tensões da viga"); o quadro
das fundações ganha F e M **nos eixos do modelo**, e a página Ligações estruturais traz as forças
das pontas de cada viga do modelo (combinação ELU com o maior cortante da alma).

O **tratamento automático** (`core/tratamento_do_modelo.py`) fica entre o que está gravado e o
que as páginas do SolidWorks usam: o que tem prova nos próprios arquivos o programa conserta
sozinho e só lista o que fez — o eixo vertical (pelo peso do PP), a base de cada pilar, o eixo
forte e o perfil pela seção do modelo, o tipo da barra que ficou vazio, os ventos com o nome
trocado, a reação total que faltou (soma dos apoios da macro) ou que saiu mil vezes fora (separador
decimal). O estudo duplicado do PP sem excluir a gravidade é descontado ponto a ponto e vira item
para conferir. O que não tem prova continua no painel "Antes de verificar", com o passo a passo.
Nada do que está gravado muda, e um tratamento que falha não derruba os outros. A leitura dos
números decide o formato (vírgula ou ponto decimal) pelo próprio arquivo e pela remessa, não pelo
separador das colunas.
**Verificação de todas as barras** (`core/verificacao_barras.py`) pela NBR 8800 com os esforços de
todas as combinações ELU em todos os pontos, multiplicados pelo B₂ do tipo: varredura rápida da
interação e verificação completa dos pontos críticos pelo motor da Flambagem de colunas (todos os
modos, FLT/FLM/FLA, B₁, N + Mx + My, esbeltez), cantoneiras pela 5.3.5.4, cortante; registro com o
capítulo de cada barra no memorial. **Quadro de cargas para as fundações** (`core/quadro_fundacoes.py`):
os esforços na base de cada pilar, caso a caso, sem combinar nem majorar (critério Anglo 5.9), com a
base achada pelo peso próprio do pilar (nunca por um caso de vento), conferência da soma contra a reação total, Excel, CSV e
registro no memorial. **Placas de base dos pilares** (`core/placa_base_pilares.py`): uma placa padrão
verificada em cada pilar pelo AISC Design Guide 1 com os esforços da base combinados (ELU) — contato,
espessura da placa, tração e cisalhamento nos chumbadores — e, com o critério Anglo, placa ≥ 16 mm,
chumbador ≥ 5/8" e o furo, a arruela e o graute do item 8.7; desenho da placa em planta, CSV e registro.

### Pilares do modelo

Todos os pilares do modelo do SolidWorks verificados de uma vez (`core/colunas_do_modelo.py`): os travamentos de cada pilar saem do esqueleto da macro, em x (barras que chegam na direção da alma) e em y (na direção da mesa); cada trecho entre travamentos recebe o K da Tabela E.1 pelas pontas, o trecho de maior K·L governa, o B₁ usa o maior trecho e o L_b o maior trecho entre os travamentos de L_y. A base no apoio é rotulada ou engastada (escolha do usuário); topo sem nada é balanço, com o K da coluna inteira. Tabela dos pilares, o cálculo de cada um, o desenho em pé, CSV e registro no memorial. Para um pilar digitado à mão, a tabela de travamentos da Flambagem de colunas.

### Lista de material

Perfis, chapas, grades e outros itens com a **massa**, o **peso**, a **área de pintura** e as **barras
comerciais** de cada perfil, para o orçamento (`core/lista_de_material.py`; detalhes em
`docs/lista_de_material.md`). Importa a **lista de corte do SolidWorks** (CSV ou Excel, colunas achadas
pelo nome, perfis reconhecidos pela descrição ou pelas medidas) — com a **macro**
`macros_solidworks/exportar_lista_de_corte.bas`, que exporta a lista direto da árvore da peça, sem
desenho —, traz as placas de base dos pilares e
**confere o peso com a reação do caso PP** do modelo. Excel (resumo, itens, por perfil, chapas) e CSV.
Não vai para o memorial.

### Vigas de piso

A viga biapoiada que apoia a grade da plataforma (`core/viga_de_piso.py`; detalhes em
`docs/vigas_de_piso.md`): combinações da NBR 8800 com o peso próprio, flexão com FLT (C_b do diagrama
ou mesa travada pela grade), FLM e FLA, cortante, flecha (L/350 da NBR; L/350 ou L/300 do critério
Anglo), espessura mínima Anglo, reação para a ligação com o mínimo de 75 % do item 9.1, frequência
natural, o **perfil mais leve** da família com o botão para adotá-lo, desenho da viga e registro no
memorial. A **vibração do piso** segue o Anexo L da NBR 8800:2008: frequência nunca abaixo de 3 Hz
e a flecha total na combinação frequente (viga mais o apoio) até 20 mm onde se caminha, 9 mm onde
se pula ou dança e 5 mm em aeróbica.

### Ligações estruturais

Os casos comuns de ligação do mezanino e da escada (`core/ligacoes.py`; detalhes em
`docs/ligacoes_estruturais.md`), cada um com a figura, a tabela de verificações e o registro no
memorial: **chapa simples** e **dupla cantoneira** viga–viga e viga–pilar pela NBR 8800 (parafusos com o momento V·a, chapa,
alma da viga com ou sem recorte, solda no apoio, disposições, critério Anglo), **perfil formado a frio
parafusado** pela NBR 14762:2010 (corte, rasgamento, esmagamento, seção líquida com C_t, colapso por
rasgamento, espaçamentos e a regra dos 50 %) e **grupo de soldas de filete** (NBR 8800 6.2, ou NBR 14762
10.2.3 em chapa fina). Ligação rígida, chapa de extremidade, enrijecedores e efeito de alavanca ficam
com o projetista.

### Vento em estruturas abertas

Só o vento de **plataformas, mezaninos e pipe racks sem fechamento**, para anotar no relatório e lançar
no modelo (`core/vento_estrutura_aberta.py`, `core/vento_aberto_registro.py`): pórticos como
reticulados (NBR 6123:2023, capítulo 8), guarda-corpos e equipamentos; **forças por nível**, **por
pórtico**, **em cada nó** pilar–viga e **carga por metro** em pilares, vigas e guarda-corpos; desenho
dos pórticos com as forças; CSV (ponto e vírgula, vírgula decimal); envio de W0, W90, W180 e W270 ao
**plano de cargas**; registro com capítulo próprio no memorial (resultado, entradas, método e as
tabelas). Usa os mesmos campos do Contraventamento.

**Viga a viga, pilar a pilar** (`core/vento_por_barras.py`, `docs/vento_barra_a_barra.md`): para
estruturas que não são uma grade de pórticos iguais (duas colunas com balanço, escada ao lado,
assimetria), o vento é calculado em cada barra do esqueleto do modelo, pela área de sombra (8.3), com
φ, C_a e a proteção η por plano nas direções perpendiculares (8.4) e, opcionalmente, os diagonais
(C_a = 2,0, sem proteção); guarda-corpos, escadas, painéis e equipamentos vão para as barras que os
apoiam. Desenhos em 3D, planta e "o que o vento vê"; W0 a W315 no plano de cargas; memorial.

### Modelo em 3D

Núcleo de cena 3D (`core/cena_3d.py`, detalhes em `docs/modelo_3d.md`): o esqueleto do SolidWorks
com o perfil real de cada barra (seção do catálogo varrida na linha de centro, alma como a macro leu),
chapas e guarda-corpos; cargas de um caso do plano (pentes e setas), apoios (engastado/articulado
pelas bases) e reações do quadro das fundações — a horizontal como seta quando a direção da seção
do pilar no Simulation é sabida (`core/direcoes_da_secao.py`: a linha pela macro v6, o sentido pela
carga do vento no pilar); cor por tipo, perfil, vento, esforço
normal ou aproveitamento; vistas isométrica, superior, frontal e lateral com giro; SVG nas páginas
e PNG para o memorial. Página Modelo SolidWorks › Modelo em 3D; o 3D do vento barra a barra usa o
mesmo núcleo.

### Cargas do esqueleto

Com o esqueleto da macro (v5: contorno das chapas), a página trabalha a partir do modelo
(`core/piso_do_modelo.py`): lê o que é piso, patamar e lance de escada, os níveis e as vigas de cada
chapa, mostra a leitura em 3D (`core/cena_do_piso.py`), dá a carga de cada chapa (sobrecarga, peso
pelo volume ou informado, apoio em um ou dois sentidos, carga só no trecho coberto) e envia tudo ao
Plano de cargas de uma vez, com a tabela do que muda. A carga do piso vai para as vigas do
modelo pela área de influência de cada chapa (`core/cargas_pelo_modelo.py`), caso a caso, em kN/m por
viga. O **guarda-corpo nas bordas** (`core/guarda_corpo_do_modelo.py`) sai
do mesmo esqueleto: as bordas livres do piso (sem outro piso do lado de fora), a viga de borda de
cada trecho, o acesso da escada (onde o lance encosta, ou pelas longarinas) e as bordas sem viga; o
peso vai ao PE e os trechos viram guarda-corpos no vento barra a barra. Sem o modelo ainda, pela
grade de eixos e níveis:
No SolidWorks modela-se só o esqueleto (pilares, vigas e contraventamento); a página transforma o
que não está no modelo em cargas características nas barras, caso a caso
(`core/cargas_esqueleto.py`; detalhes em `docs/cargas_do_esqueleto.md`): piso e sobrecarga por
largura de influência nas vigas em que o piso apoia (com as vigas secundárias que o vão do piso
pede), guarda-corpo nas bordas, tubulações por eixo, escadas e equipamentos em forças nos apoios
(impacto do critério Anglo 5.3), temperatura ±10 °C e as ligações não modeladas multiplicando a
gravidade do PP. Planta de cada nível com a carga de cada viga, conferência (o aplicado bate com o
que entrou), envio ao Plano de cargas com os comprimentos (a conferência das reações do modelo fecha
contra estas cargas), CSV e registro no memorial.

### Base técnica do projeto e Plano de cargas

`core/base_tecnica.py` e `core/plano_de_cargas.py` (ver o caminho do projeto acima e
`docs/fluxo_do_projeto.md`). O plano guarda uma ação por código; enviar o vento de novo substitui as
quatro direções. A **conferência do plano** aponta o que falta ou não fecha antes de exportar, cada
ação pode ser editada e a matriz de fatores das combinações sai colorida (majorada × acompanhante).
**Exportar para o modelo** (`core/exportacao_cargas.py`): escolha as unidades (N e mm, N e m, kN e m)
e o eixo vertical (Y no SolidWorks, Z no Robot) e baixe a planilha Excel (Leia-me, Ações, Cargas com
F_x, F_y e F_z já com sinal e o comando equivalente em cada programa, Combinações em matriz e em
lista) ou os CSV; o PP vira a gravidade do modelo. Na página **Barras, treliças e pórticos → Combinações**, o
botão **Trazer as ações do plano de cargas** monta a tabela com as ações do plano para receber os
esforços da barra tirados do modelo.

### Escada marinheiro

Escada fixa vertical (75° a 90°), com ou sem gaiola (`core/escada_marinheiro.py`; detalhes em
`docs/escada_marinheiro.md`): as medidas da **NR-12, Anexo III, item 13** (largura, espaçamento,
diâmetro e primeira barra, distância à estrutura, lance único até 10 m ou lances de até 6 m
afastados 0,70 m, montantes e gaiola passando 1,10–1,20 m do piso de chegada, gaiola acima de
3,50 m a partir de 2,0 m, Ø 650–800 mm, barras verticais e arcos), o **degrau** com os 2,5 kN do
degrau isolado da NBR 6120, os **montantes** à compressão pela NBR 8800 (largura entre suportes,
espessura entre barras) e as forças nos **suportes**; desenhos de frente e em planta, na página e
no memorial. Lembra a NR-12 1.3 (só na impossibilidade de escada de degraus) e a NR-35 acima de 2 m.

### Escada em grade

Dimensiona o degrau de uma escada industrial em **grade de piso eletrofundida** e escolhe o modelo do
catálogo **Selmec "Degraus" (DS)**, verificando a NR-12 (Anexo III), a NR-22, o Critério Anglo
AA-BR-DPST-DR-0001, a NBR 8800:2008, a NBR 6120 e a ISO 14122-3 (`core/degrau_escada.py`; detalhes em
`docs/degrau_escada.md`):

- **geometria**: nº de espelhos, espelho `h` e piso `b` pelo requisito legal, pelo critério Anglo e pelo
  limite do catálogo (nessa ordem de prioridade), profundidade `C`, furação `F`, sobreposição `r`,
  lances, degraus em grade, projeção horizontal e larguras mínimas;
- **64 modelos do catálogo** avaliados, com o mais leve que atende ao cálculo e à largura recomendada
  (ou a escolha manual) e a tabela que explica por que um modelo entrou e os outros não;
- **dimensionamento do degrau**: flexão com flambagem lateral por torção (NBR 8800 Tabela G.1),
  cisalhamento, flechas (Anglo L/300 e ISO 14122-3), reação na longarina e parafusos A307;
- **38 verificações** com a norma e o item em cada uma, contagem `OK · NÃO OK · ALERTA · N/A`, bloco
  fixo de **conflitos entre normas** e texto pronto para a requisição de compra;
- **patamares** com altura, comprimento e largura próprios (e escada em U) e o **esquemático** da
  escada em vista lateral, com o ângulo de cada lance;
- **longarinas** (uma por lance) pelo núcleo de pórtico plano: inclinadas ou dobradas, com pino, rolete
  ou engaste, verificadas pela NBR 8800 e pelo Anglo, com os diagramas como no Ftool (modelo, reações,
  N, V, M, tensão e deformada) na página e no memorial;
- CSV das verificações e dos 64 modelos, relatório em PDF e **registro no projeto** (o memorial traz o
  resultado, o que passou, as tabelas, as figuras e o que não passou).

Entrada impossível (desnível ou comprimento nulo, altura por lance menor que um espelho, `C ≤ b`…) vira
erro claro: nada é corrigido em silêncio. Não dimensiona as ligações da longarina, a estrutura do
patamar nem o guarda-corpo.

### Contraventamento

Contraventamento vertical de **plataformas, mezaninos e pipe racks sem fechamento**, da planta à
diagonal verificada (`core/contraventamento_plataforma.py`; detalhes em
`docs/contraventamento_estrutura.md`):

- **vento por reticulados** pela NBR 6123:2023, capítulo 8 — C_a da Figura 12 por φ, proteção η da
  Figura 14 entre pórticos, guarda-corpos e equipamentos (cilindros pelas Tabelas 27 e 28), levados
  aos pisos (`core/vento_estrutura_aberta.py`) — ou **viga a viga, pilar a pilar**, pelo esqueleto
  do modelo, uma ação por direção (W0 … W315) com a excentricidade real da resultante
  (`core/contraventamento_vento_barras.py`); a planta, os vãos, as cotas, a área de piso e o
  contraventamento de cada direção preenchidos pelo esqueleto
  (`core/contraventamento_do_esqueleto.py`), com aviso da direção sem diagonal;
- **ações e combinações** da NBR 8800 com forças nocionais de 0,3 % em todas as combinações
  últimas, vento nas quatro direções num grupo exclusivo e cortante de cada andar pela envoltória
  rigorosa, com a combinação governante escrita por extenso;
- **B₂** de cada andar (Anexo C) e classificação da deslocabilidade, com amplificação na média;
- **diagonais** em X (só tração ou tração e compressão), diagonal simples ou V invertido, em
  cantoneira (5.3.5.4), tubo ou tirante, com parafusos, rasgamento e solda; **deslocamentos** do
  Anexo B ou da Tabela 4 do critério Anglo (pelo tipo de estrutura); botão que leva as forças para a
  Ligação de contraventamento;
- **desenhos** (planta, elevação de cada linha com as forças, vento nos pórticos, cortante por andar),
  forças nos nós e envio do vento ao plano de cargas; com o **critério Anglo**, as exigências de
  espessura, diâmetros, parafusos e capacidade mínima da ligação.

### Ligação de contraventamento

Dimensiona a **chapa de nó** de um contraventamento vertical que chega ao canto viga–coluna pelo
**Método das Forças Uniformes** do AISC Design Guide 29 (caso geral e casos especiais 1, 2 e 3) e
verifica pelo AISC 360-16, em LRFD ou ASD: parafusos da barra, seção de Whitmore, bloco de
cisalhamento, flambagem da chapa, interfaces, soldas e alma/mesa da viga e da coluna (cerca de 24
linhas com o item da norma em cada uma). No **modo simplificado** o programa dimensiona a chapa
sozinho (parafusos, espessura, comprimentos sem momento nas interfaces e soldas) a partir da força,
do ângulo, dos perfis do catálogo (com o `k` tabelado) e do parafuso. Reproduz os Exemplos 5.1 a 5.4 do guia
(`core/contraventamento_*.py`; detalhes em `docs/ligacao_contraventamento.md`). A aba **Desenho**
mostra a chapa de nó em escala com a seção de Whitmore e as forças em cada interface; com o **critério
Anglo**, a tabela ganha chapa ≥ 8 mm, parafusos A325 de 5/8" a 1", ao menos 2 parafusos e o filete
mínimo da Tabela 6. O registro leva as forças nas interfaces e a geometria para o memorial. Não
verifica a barra nem a chapa de topo parafusada.

### Placas de base

A base de um pilar de perfil I ou H pela **ABNT NBR 8800:2025, Subseção 6.7** (`core/base_de_pilar.py`;
detalhes em `docs/placas_de_base.md`): base tipo 1 (4 a 8 chumbadores fora das mesas), tipo 2 (4
entre as mesas), rotulada (2 internos) ou com internos e externos (4 + 4, pelo método geral); o
chumbador reto com porca, guarda-chuva, químico ou parabolt, de A36, F1554, A193 B7 ou SAE 1020, com a
ancoragem no concreto pela ACI 318-19 (arrancamento, cone e borda); o caso pela força normal e pela
excentricidade (C1 a C3, T1 a T3), com momento também no eixo fraco pela flexão oblíqua, espessura mínima
da placa, diâmetro mínimo do chumbador, pressão no concreto (6.6.5, com A₂/A₁ pelo bloco), cortante
por atrito, placa de cisalhamento ou arruelas soldadas e as disposições da Tabela 18 — ou, para um
diâmetro que a tabela não tem, o **chumbador por fórmula** (polegada UNC, métrico ISO ou digitado: porca
pela ASME B18.2.6, furo e arruela pela AISC, distâncias pela ACI 318-19 17.9.2, embutimento pelo cone,
o diâmetro que cada critério pede e o menor comercial que atende). Desenho em planta
e corte (`core/desenho_placa_base.py`), a **base mais leve** que atende (chumbador e espessura
comercial) com o botão para adotá-la, CSV, memorial desta base em Word ou PDF e registro no projeto.

### Flambagem de colunas

Verifica a **barra inteira numa só rodada** (`core/column_buckling.py`, com as fórmulas em
`core/column_design.py`, validado contra o AISC Design Guide 29 e contra o módulo de barras de
Barras, treliças e pórticos em todo o catálogo de perfis):

- os **dois eixos** e **todos os modos de flambagem elástica** — flexão em x, flexão em y, torção,
  flexo-torção das seções monossimétricas e a raiz da cúbica nas assimétricas; adota-se o menor
  `N_e` (NBR 5.3.5; AISC E3/E4);
- **três normas**, escolhidas na página: **NBR 8800:2008** (`N_c,Rd = χ·Q·A_g·f_y/γ_a1`, fator `Q`
  do Anexo F), **NBR 8800:2025** e **AISC 360-16** (área efetiva `A_ef` com `c₁` e `c₂` das
  Tabelas 4 e 5; `φ = 0,90` no AISC). *Comparar normas* mostra a mesma coluna nas três, e uma norma
  que bloqueia o cálculo aparece com o motivo;
- seções: perfil do catálogo (com as propriedades da tabela), barra circular ou retangular maciça,
  tubo circular ou retangular, I e U por dimensões, área e raio de giração, ou seção genérica com as
  paredes (b/t) informadas;
- **flexão em x e em y** (FLT, FLM e FLA, com o limite `1,5·W·f_y`) e momentos amplificados por
  `B₁` com o **comprimento real** da barra (K = 1); `C_m` pela razão `M₁/M₂` ou por força transversal
  (sem a razão, `C_m = 1,0`); `C_b` informado ou pelo diagrama de quatro pontos;
- **interação N + M_x + M_y numa só equação** (5.5.1.2; AISC H1-1) — verificar cada eixo separado
  aprovaria colunas que a norma reprova;
- **critério Anglo** AA-BR-DPST-DR-0001, como linhas da tabela: esbeltez `KL/r ≤ 200` (8.3) e
  espessuras mínimas (8.8);
- **o que a norma não cobre vira linha NÃO OK**, sem correção silenciosa: tubo circular com
  `D/t > 0,45·E/f_y`, alma esbelta ou tubo não compacto na flexão, `N_Sd ≥ N_e` no `B₁` e seção sem
  `Z`. Seção genérica sem as paredes ou sem a confirmação “compacta e torção não governa” fica em
  **ALERTA**, nunca em OK; perfil formado a frio também (NBR 14762);
- **mão-francesa**: a força inclinada é decomposta em `H = F·sen θ` e `V = F·cos θ`; o momento
  (`H·a` no engaste, `H·a·(L−a)/L` na biapoiada ou o do engaste com topo apoiado, mais `V·e`) é
  somado ao do eixo que ela flete e a força horizontal conta como transversal no `C_m`. O
  cisalhamento (5.4.3) não é verificado, mas o programa avisa;
- **tabela de verificações** de oito colunas (Verificação · Solicitante · Resistente · Unidade ·
  Aproveitamento · Status · Fórmula · Referência), em CSV, no registro do projeto e no memorial
  (Word e PDF), com a curva de flambagem da norma escolhida;
- K teórico ou **recomendado para projeto** (Tabela E.1) por eixo, ou informado; `K_z` e `L_z` da
  torção; ações majoradas na própria página (`N_Sd = γ_g·N_g + γ_q·N_q`, Tabela 1) ou `N_Sd` já de
  cálculo;
- cada campo tem um “?” em linguagem simples, com as simplificações adotadas.

Valores da NBR 8800:2008 marcados “CONFERIR” no código (`Q_s` e `Q_a` do Anexo F, Tabela E.1 de K,
`λ_p` dos tubos na flexão e a forma da FLT de 2008) vieram de memória do módulo de referência e
precisam ser confirmados na norma antes de emitir documentos.

### Projeto de juntas parafusadas

A página tem dois modos, escolhidos no topo:

**Junta mecânica (NASA/ISO)** — pré-dimensionamento, que não substitui a norma estrutural:

- roscas métricas de M3 a M36 e classes 4.6 a 12.9;
- pré-carga, dispersão e torque de aperto;
- distribuição de P, V, M e T em círculo, **grade retangular** ou coordenadas livres
  (o 2 × 2 de 70 × 70 mm fica num círculo de diâmetro √(s² + g²), não de 70 mm);
- cargas em serviço com fator mínimo n; valores já majorados são divididos por γ_f;
  torque por excentricidade da cortante (T = V·a);
- esmagamento e rasgamento com t da parte ligada mais fina (a pega vai em campo
  separado), prova, escoamento, ruptura, separação, deslizamento e fadiga axial opcional;
- diagnóstico de cada modo de falha com solicitante, resistente, aproveitamento, status,
  fórmula e fonte, igual no CSV e no memorial.

**Ligação estrutural de aço** — verificação pela norma (`core/bolted_connection.py`,
conferido contra os exemplos do AISC Design Guide 29 e um caso real de planilha):

- NBR 8800:2008, NBR 8800:2025, AISC 360 LRFD e
  RCSC 2004, com **Comparar normas** lado a lado;
- parafusos ASTM A325, A490 e A307 (rosca no plano ou fora, n planos de corte), com
  **Testar todos** para achar o menor que atende;
- esforços característicos × de cálculo (γ_f), grupo excêntrico pelo método elástico ou pelo
  **centro instantâneo de rotação** (AISC Manual, Parte 7: C = 3,55 no exemplo da Tabela 7-8;
  emenda por sobreposição a = e + (n_col − 1)·s/2), grade ou coordenadas livres;
- corte, contato e rasgamento por furo (ℓ_f medido a partir do furo), soma por furo no grupo,
  deslizamento em serviço (F_Tb das tabelas da NBR/RCSC), tração da peça com C_t e colapso
  por rasgamento;
- disposições construtivas (bordas, espaçamentos, pega longa) e critério Anglo
  AA-BR-DPST-DR-0001, item 9.1 (inclui a regra dos 75%);
- tabela Verificação · Solicitante · Resistente · Unidade · Aproveitamento · Status ·
  Fórmula · Referência, em CSV e no memorial; entradas inválidas (ℓ_f ≤ 0, C_t
  indefinido, A307 por atrito, superfície sem μ) aparecem na tabela, não são corrigidas
  em silêncio;
- fora do escopo desta etapa: tração com alavanca e interação tração + corte, furos
  alargados ou alongados, fadiga e perfis formados a frio.

Valores da NBR 8800:2008 marcados “CONFERIR” no código (μ = 0,35 nas classes A e C, f_ub do
A325 e C_t ≤ 0,90) precisam ser confirmados na norma antes de emitir documentos.

### Barras, treliças e pórticos

- catálogo geométrico de perfis e propriedades de seção;
- barras pela **NBR 8800:2008**: tração (5.2), compressão
  `N_c,Rd = χ·Q·A_g·f_y/γ_a1` com λ₀ e curva única de χ (5.3), flambagem
  elástica por flexão, torção e flexo-torção (Anexo E), fator Q de flambagem
  local (Anexo F, elementos AL/AA e tubos), momento resistente por FLT, FLM
  e FLA com L_p, L_r, M_cr e C_b (Anexo G), cortante (5.4.3), interação N–M
  (5.5.1.2) e limites de esbeltez λ ≤ 200 / 300 — com memória de cálculo
  por estado-limite;
- combinações pela **NBR 8681 / NBR 8800** por categoria de ação (γ_f, γ
  favorável, ψ₀/ψ₁/ψ₂ das Tabelas 1 e 2), ELU normais com permanentes
  favoráveis, especiais ou de construção e excepcionais, ELS rara (ψ₁ nas
  acompanhantes), frequente e quase permanente, grupos de ações exclusivas
  (W+ e W− nunca juntos) e envoltória rigorosa por esforço;
- ações de plataforma: vento pela **NBR 6123:2023** (S₁ por relevo, S₂ por
  categoria/classe/altura, S₃ por grupo, `q = 0,613·V_k²`, força e carga por
  metro com C_f), guarda-corpo e impacto (NBR 6120 / NBR 14718 / ASCE 7) e
  conformidade de acessos da **NR-12** (guarda-corpo, rodapé, travessas,
  largura, degraus por Blondel, patamares) com critério do cliente;
- ligações parafusadas, chapa, cisalhamento de bloco e soldas;
- placa de base e chumbadores pelo **AISC Design Guide 1** (pressão de contato
  `φ_c·0,85·f_ck·√(A₂/A₁)`, placa em flexão plástica com m, n e λn', momento
  pequeno e grande com tração nos chumbadores, arrancamento, chumbadores por
  AISC J3 com interação tração–cisalhamento), conferido contra os exemplos
  4.1, 4.4 e 4.5 do guia;
- treliças e pórticos 2D pela rigidez direta; no pórtico, **segunda ordem**
  (P–Δ pela rigidez geométrica iterada), carga nocional de 0,3 % (4.9.7.1.1),
  fator de carga crítica global, classificação da deslocabilidade por Δ₂/Δ₁
  (4.9.4.1), coeficiente B₂ (4.9.4.6), rigidez reduzida a 80 % e
  deslocamento horizontal contra H/400;
- registro das combinações, do vento, do guarda-corpo, dos acessos, das
  verificações de barras e das análises 2D no projeto ativo;
- modelo de checklist "Plataforma de acesso / passarela" com o escopo mínimo
  que um verificador cobra (ações completas, modelo global, NBR 8800,
  torção de U, H/400, secundários, ligações e base, NR-12/NR-20, memorial
  sem sobras).

### Catálogo de materiais

- base orientativa do programa, catálogos de critério de projeto distribuídos
  junto do programa e materiais cadastrados pelo usuário, fundidos numa lista só;
- tabela de materiais do critério **Anglo American AA-BR-DPST-DR-0001**
  (Estruturas metálicas, item 4.5): 16 designações com a aplicação que cada
  uma é autorizada a cumprir e a proteção exigida;
- procedência separada: o critério especifica a **designação e a norma**, não
  as propriedades. Sy e Sut vêm da norma citada e ficam marcados como tal —
  nunca atribuídos ao critério. Valores sem mínimo normativo (SAE 1020,
  ASTM A108) são declarados como típicos;
- propriedades mecânicas do catálogo **Gerdau**: 10 aços das duas tabelas de
  propriedades (perfis W e HP; perfis I, U, T e cantoneiras), com alongamento
  e equivalência NBR 7007. A diferença por forma de produto é preservada — o
  mesmo ASTM A572 Gr. 50 vale 345 MPa em perfil W e 350 MPa (AR 350) em
  perfil laminado, e achatar isso apagaria um dado do fabricante;
- filtro por aplicação: responde "que aço posso usar num perfil laminado
  neste projeto" em vez de só listar aços;
- aviso quando dois critérios definem a mesma designação, para o valor de um
  não sobrepor o do outro em silêncio;
- cadastro, edição, exclusão e importação em lote, com aviso de coerência
  (Sy/Sut fora da faixa, unidade em psi, propriedade sem procedência);
- Sy igual a zero é aceito como dado físico: ferro fundido cinzento rompe sem
  patamar de escoamento definido;
- alimenta a seleção de material em análise estática, fadiga e flambagem.

### Catálogo de perfis

- catálogo geométrico embutido, catálogos de referência distribuídos com o
  programa e perfis cadastrados pelo usuário, fundidos em uma lista só;
- 60 perfis W e HP da tabela de bitolas Gerdau — as bitolas correntes, de
  W 150 a W 310 — extraídos por posição na
  página e conferidos por coerência interna (raio de giração contra
  `sqrt(I/A)` e módulo elástico contra `I/(d/2)`, de colunas diferentes da
  mesma linha) — um erro de leitura vira perfil rejeitado, nunca propriedade
  errada entrando em silêncio. Bitolas maiores podem ser importadas pela
  própria página, ou reimportadas com `--altura-maxima`;
- cadastro, edição e exclusão de perfis próprios, com aviso de coerência
  (eixos trocados, massa incompatível com a área, Z/W fora da faixa usual);
- importação em lote colando uma tabela do Excel ou de um CSV, aceita
  parcialmente: uma linha malformada não derruba as outras;
- perfis de referência e embutidos não podem ser excluídos, mas podem ser
  sobrepostos por um perfil próprio de mesmo nome;
- tudo fica disponível em vigas e eixos, flambagem e estruturas de aço.

### Normas técnicas

- catálogo orientativo separado por segurança, estruturas, parafusos, materiais, soldagem, vasos, tolerâncias e elementos de máquinas;
- leitura recursiva da pasta `normas_pdf` ou de outro caminho local configurado;
- identificação provável da norma pelo nome e pelas primeiras páginas;
- extração e busca de texto com referência ao arquivo e à página física do PDF;
- diagnóstico de PDFs digitalizados que precisam de OCR;
- hash SHA-256, metadados, possíveis duplicidades e links para fontes oficiais;
- visualizador interno e guia para edição, emendas, escopo e rastreabilidade.
- inclusão direta de uma referência do catálogo na matriz normativa do projeto ativo.

## Guia geral

A página **Guia geral** reúne:

- orientação pelo tipo de dado disponível;
- coleta de cargas, geometrias e propriedades de material;
- unidades, sinais e glossário;
- passo a passo de todos os módulos e ferramentas;
- um exemplo preenchido e interpretação para cada parte;
- exemplos individuais dos cinco módulos de estruturas de aço;
- a tabela de comandos de vigas e eixos, com os apoios da Tabela 12.1 e a
  leitura de cada diagrama.
- uso completo dos projetos permanentes, da validação e dos relatórios modulares.
- o caminho do projeto em cinco etapas (base técnica, ações, plano de cargas, verificações e
  memorial), com capítulos para a base técnica, o plano de cargas e o vento em estruturas abertas.

## Qualidade

- suíte de testes com pytest, conferida contra soluções fechadas clássicas
  em vez de valores colhidos do próprio programa;
- `ruff` no projeto inteiro e `mypy` no núcleo de cálculo, com adoção
  gradual: só entram na verificação de tipos os módulos que já passam
  limpos, para o resultado poder bloquear o CI e continuar significando
  alguma coisa;
- GitHub Actions roda lint, tipos e testes a cada push e pull request.

```bash
pip install -r requirements-dev.txt
ruff check .
mypy
pytest -q
```

## Robustez e diagnóstico

Nada técnico aparece na tela (`docs/robustez.md`): uma falha inesperada fica contida na seção ou na
página e vira uma linha discreta no fim da página com uma referência curta e estável ("ref. 3F2A9C");
o detalhe (traceback) vai para `diagnostico/ocorrencias.jsonl`, ao lado do banco de projetos. Arquivos
enviados e dados gravados fora do formato viram mensagem ou valor padrão, nunca uma tela de erro; NaN
e infinito são conferidos em silêncio e não são gravados. Os testes rodam com
`MECANICA_TOOLKIT_ERROS=levantar`, para nenhuma falha passar escondida, e incluem entradas aleatórias
e estragadas e a abertura de todas as páginas com dados do projeto corrompidos.

## Estrutura

```text
mecanica_toolkit/
├── app.py
├── requirements.txt
├── requirements-dev.txt
├── pyproject.toml
├── .github/workflows/
├── .streamlit/config.toml
├── assets/
├── app_pages/
│   ├── inicio.py
│   ├── painel_industrial.py
│   ├── gestao_projetos.py
│   ├── base_tecnica.py
│   ├── cargas_esqueleto.py
│   ├── plano_cargas.py
│   ├── esforcos_modelo.py
│   ├── lista_de_material.py
│   ├── central_validacao.py
│   ├── central_relatorios.py
│   ├── assistente_projeto.py
│   ├── conversor_unidades.py
│   ├── analise_estatica.py
│   ├── analise_fadiga.py
│   ├── vigas_eixos.py
│   ├── assistente_cargas.py
│   ├── circulo_mohr.py
│   ├── projeto_parafusos.py
│   ├── degrau_escada.py
│   ├── vento_nbr6123.py
│   ├── vento_estrutura_aberta.py
│   ├── contraventamento_estrutura.py
│   ├── ligacao_contraventamento.py
│   ├── placa_de_base.py
│   ├── viga_de_piso.py
│   ├── estruturas_aco.py
│   ├── catalogo_materiais.py
│   ├── catalogo_perfis.py
│   ├── normas_tecnicas.py
│   └── guia_geral.py
├── core/
│   ├── technical_modules.py
│   ├── base_tecnica.py
│   ├── criterio_anglo.py
│   ├── plano_de_cargas.py
│   ├── exportacao_cargas.py
│   ├── esforcos_modelo.py
│   ├── cargas_esqueleto.py
│   ├── diagnostico.py
│   ├── verificacao_barras.py
│   ├── quadro_fundacoes.py
│   ├── placa_base_pilares.py
│   ├── base_de_pilar.py
│   ├── desenho_placa_base.py
│   ├── lista_de_material.py
│   ├── viga_de_piso.py
│   ├── beam_analysis.py
│   ├── beam_script.py
│   ├── section_stress.py
│   ├── section_catalog.py
│   ├── material_catalog.py
│   ├── technical_records.py
│   ├── load_cases.py
│   ├── report_plugins.py
│   ├── validation_plugins.py
│   ├── project_assistant.py
│   ├── project_store.py
│   ├── project_validation.py
│   ├── project_workflow.py
│   ├── project_checklist.py
│   ├── checklist_templates.py
│   ├── project_records.py
│   ├── project_diff.py
│   ├── project_portfolio.py
│   ├── project_report.py
│   ├── unit_converter.py
│   ├── standards_library.py
│   └── ...
├── components/
├── data/
│   ├── modelos_checklist.json
│   ├── normas_catalogo.json
│   ├── materiais_ref_anglo.json
│   ├── materiais_ref_gerdau.json
│   ├── perfis_ref_gerdau.json
│   └── (o banco de projetos fica fora do repositório — ver "Onde ficam os dados")
├── docs/
├── normas_pdf/
└── tests/
```

A interface fica separada do núcleo de cálculo para permitir testes e evolução
independente. A rastreabilidade das equações está na pasta `docs/`.

Cálculos usados por mais de um módulo ficam em um único lugar: as tensões
combinadas em um ponto de seção, por exemplo, vivem em `core/section_stress.py`
e são consumidas tanto pelo assistente de cargas quanto pela análise de vigas —
as duas páginas não podem divergir na mesma seção.

Os módulos técnicos possuem um contrato central com identidade, versão, página,
esquema de registro e pontos de extensão. Novos registros recebem hash SHA-256
do conteúdo técnico. Relatórios e validações aceitam provedores independentes,
reduzindo a necessidade de alterar os orquestradores centrais ao criar um módulo.

## Validade e segurança

Os modelos possuem hipóteses e faixas de validade. Os materiais cadastrados são
referências típicas. Antes de usar resultados em projeto real, valide
propriedades, carregamentos, combinações, concentrações de tensão, ambiente,
processo de fabricação, norma aplicável e certificado do material.
