# Placas de base

A página verifica a ligação entre um pilar e um bloco de concreto. A placa é retangular, com assentamento em argamassa. A NBR 8800:2025, subseção 6.7, fornece os casos uniaxiais para os perfis I e H e as disposições da Figura 21. A página também calcula configurações por método geral. O resultado identifica quais hipóteses precisam de confirmação independente.

O cálculo de uma base, de cada combinação e da envoltória entra por `core.base_de_pilar.calcular`. A tela, o desenho, o registro e o memorial usam esse resultado. A verificação de todos os pilares em **Esforços do modelo** usa o cálculo separado do AISC Design Guide 1 em `core/base_plate.py`.

## Geometria e finalidade

- Em **verificação**, informar os lados e a altura reais do bloco e a posição do centro da placa em relação ao centro do bloco. Uma dimensão ausente torna inconclusivas as resistências que dependem do bloco. As distâncias às faces são medidas a partir das posições físicas das barras.
- Em **pré-dimensionamento**, o programa pode estimar dimensões do bloco. Uma solução que atende recebe o status **Pré-dimensionado**. A massa usada na comparação é a da placa de aço.
- As disposições disponíveis são tipo 1, tipo 2, rotulada em x, rotulada em y e internos e externos. O número permitido de chumbadores e a posição das barras dependem da disposição. Para o canal U, estão disponíveis tipo 1 e rotulada em x.
- Na tipo 1, o comprimento mínimo é ℓx = d + 4a₁. Na tipo 2, a₁ em x pode ser ajustado dentro dos limites da nota f. As barras externas ficam a a₁ da borda em x. A placa pode ter dimensões maiores que as mínimas. O espaçamento efetivo é medido entre centros e a distância efetiva à borda considera as quatro faces.
- A Tabela 18 fornece medidas de referência para a montagem. As verificações indicam quando aço, tipo de ancoragem, perfil ou número de barras saem do seu campo de aplicação. No modo por fórmula as roscas podem ser UNC, métricas ou especificadas pelo usuário. O detalhamento considera furo, arruela, porca, graute, embutimento e comprimento de rosca.
- Para a pressão admissível em concreto, o fator de ampliação de área usa a maior área homotética à placa que cabe no bloco, concêntrica à área carregada. O deslocamento da placa reduz as dimensões disponíveis. A resistência é σc,Rd = 0,85 fck √(A₂/A₁) / γc, limitada a 1,7 fck / γc.

## Esforços, pressão e equilíbrio

O programa recebe kN e kN·m e calcula internamente em N e mm. N positivo comprime. As coordenadas x e y são medidas no plano da placa. M e M_y são os momentos generalizados cujo sentido positivo comprime x positivo e y positivo, respectivamente. Vx e Vy atuam ao longo desses eixos. Mz positivo gera cortantes tangenciais na direção (−y, x). A importação do modelo transforma momentos e cortantes conjuntamente segundo o eixo forte selecionado. Uma componente direcional preenchida prevalece sobre o módulo de V. A outra componente vazia vale zero. O módulo isolado exige a orientação desfavorável.

C1 e T1 representam compressão e tração centradas. C2 tem contato sem chumbador tracionado. C3 e T3 combinam pressão e tração. Em T2 as barras equilibram a carga sem contato. Para o bloco uniforme uniaxial, C2 tem ℓc = ℓx − 2|M/N|. Na flexão oblíqua, a área comprimida é a interseção da placa com o semiplano comprimido. A posição e o ângulo do limite de contato entram no equilíbrio.

O modelo elástico usa uma placa rígida, uma pressão afim truncada em zero e barras tracionadas no lado que levanta. A rigidez relativa usa E_s/E_cs e a área resistente da rosca. O núcleo do retângulo, para a distribuição linear e N de compressão, satisfaz 6|M/N|/ℓx + 6|M_y/N|/ℓy ≤ 1.

Para cada combinação o motor integra a pressão no polígono e confere três resíduos nos eixos da entrada.

| Resíduo | Expressão | Unidade exibida |
| --- | --- | --- |
| R_N | ∫p dA − ΣTᵢ − N | kN |
| R_M | ∫xp dA − ΣxᵢTᵢ − M | kN·m |
| R_M,y | ∫yp dA − ΣyᵢTᵢ − M_y | kN·m |

A tolerância relativa é 10⁻⁷ com piso absoluto na unidade exibida. A escala de momento considera também a compressão vezes a maior dimensão da placa. A ausência de equilíbrio bloqueia a espessura e as verificações dependentes. A planta hachura o contato efetivo. O corte de pressão atravessa o centro da resultante e usa os valores do plano nas extremidades do corte.

## Flexão da placa e perfil U

Para as faixas em balanço, q = ∫p(u)·u du por unidade de largura, em fatias ao longo de cada linha de engaste (x = ±0,95·d/2 para m; y = ±0,80·b_f/2 para n). A placa reparte a carga de borda: q é tirado na média de uma janela da largura do próprio balanço, e a espessura por flexão é √(4q/fyd). Com a zona comprimida numa faixa da largura toda, é exatamente a fórmula da 6.7 (m, n ou √(ℓ_c·(2m − ℓ_c))); com só um canto comprimido (flexão oblíqua), o canto não pede a placa toda. A faixa de 1 mm mais carregada, usada entre 25 e 26/11/2026, superestimava muito a chapa (por exemplo 33 mm em vez de 17 mm num T3 com M_y = 2 kN·m) e foi retirada. A região entre as mesas e as barras tracionadas têm verificações próprias. Para barras externas, a verificação local a 45° limita a largura efetiva pelas bordas e pelo espaçamento. A maior espessura exigida governa.

No U, o centro da placa coincide com o centroide calculado da seção. As mesas abrem para +y e o dorso permanece na mesma posição ao inverter o momento. A aproximação de meia seção I adota engastes no dorso e a 0,80 b_f dele. As faixas dos dois lados são calculadas separadamente. A integração de cada faixa tem solução analítica de referência nos testes. A representatividade desses engastes para a placa bidimensional, da deformabilidade da ligação e do acréscimo de tração por efeito de alavanca exige um modelo independente da ligação real. O programa explica o método estendido numa linha INFO (U e flexão oblíqua), sem deixar o resultado inconclusivo.

## Transferência de cortante

| Opção | Modelo |
| --- | --- |
| Atrito | Compara V com μC/γa2 e o limite de cisalhamento do apoio. Com tração (T1, T2, T3), sem contato ou com atrito insuficiente na combinação, não há atrito que leve V: a cortante dessa combinação vai aos chumbadores (contato direto no furo, com aviso), como no automático. |
| Automático | Registra o mecanismo escolhido na combinação. Usa contato direto dos chumbadores quando o atrito não basta ou há torção. |
| Contato direto no furo | Adota engate desigual de uma ou duas barras conforme a disposição (AISC Design Guide 1). Com torção, ou com um chumbador só fora do centro, a placa gira até encostar ao menos dois: entre os conjuntos simétricos (V passa pelo centro deles) vale o mais desfavorável, com a distribuição elástica de V e Mz (ACI 318-19 17.2.1). Confere o aço, o contato e o rasgamento no furo. A folga radial entra na comparação com o limite de serviço informado. |
| Arruelas soldadas | Adota as barras engatadas pelo furo justo da arruela. Verifica a interação de tração e corte, a solda e, com Mz, a resultante de translação e torção em cada barra. |
| Placa de cisalhamento | Pela ACI 318-19 17.11: esmagamento do concreto com φ = 0,65 na área de contato da 17.11.2.1.1 (na face larga, a faixa de 2·t_pv junto da superfície; na ponta, para V_y, a profundidade enterrada inteira) e ψ_brg,sl da força axial; a NBR 8800 6.7.2.4 fica ao lado como comparação e dimensiona a solda e a espessura da placa de cisalhamento. O concreto à frente dela (17.11.3, φ = 0,65, h_ef,sl até o fundo da área de contato) é verificado sempre, também na base da Tabela 18. O binário entre a cortante e a reação, a e_n + h_ef,sl/2 do fundo da placa (17.11.1.1.9), soma no M e no M_y do equilíbrio da placa e dos chumbadores; a entrada guarda os momentos informados. Com Mz, a face larga resiste pelo contato em sentidos opostos nas duas metades: M_z,Rd = b_h·(V_Rd² − V²)/(4·V_Rd). As condições do método (4 chumbadores; h_ef/h_sl e h_ef/c_sl ≥ 2,5 com tração) e os furos de inspeção do graute (Ø 25 mm, 17.11.1.2) também entram. |

A camada de argamassa entra pelo fator 0,80 no corte do aço do chumbador (ACI 318-19 17.7.1.2.1), que não fixa espessura. Quando o graute é mais grosso que o padrão da Tabela 18 (ou da fórmula), entra a verificação complementar da flexão do chumbador entre o concreto e a placa: braço 0,5·d_b + e_n + t_p/2 (força no meio da placa, topo livre, α_M = 1) ou 0,5·d_b + e_n + t_p + t_a/2 com a arruela soldada (topo preso, α_M = 2), como na EN 1992-4:2018 6.2.2.3, com a seção pela NBR 8800 5.4.2.2. Ela é dispensável com justificativa, porque é de outro método. Não entram verificações sem conta própria (avisos genéricos) nem a flexão da arruela sobre o furo, que não governa com as arruelas da Tabela 18.

## Efeito alavanca e placa flexível

A placa é rígida nas contas da 6.7. Nos chumbadores externos tracionados, a espessura contra o efeito alavanca da NBR 8800:2025 6.3.5 confere essa hipótese: t_rígida = √[4·(b − 0,5·d_b)·F_t·γ_a1/(p·f_u)], com b até a face da mesa e p a largura a 45°. Como a espessura pela flexão usa f_y e o braço inteiro, uma placa que passa na flexão passa também aqui; a linha registra a hipótese com números.

A seção **Placa flexível (comparação)** resolve a mesma base com a placa deformável (`core/placa_flexivel.py`): retângulos ACM de Kirchhoff, molas do concreto que só comprimem (E_cs/(1,275·√(ℓx·ℓy)), o componente 13 da EN 1993-1-8 espalhado) e chumbadores que só tracionam (E·A_se/L_b, L_b = 8·d_b + e_n + t_p + t_arruela + meia porca), com o pilar rígido. No limite de placa grossa, com a razão de rigidez do método elástico do programa, ela reproduz a distribuição elástica (0,2 % nas forças dos testes). É uma comparação, calculada sob demanda: a verificação continua a da norma e o memorial não traz esta conta.

## Ancoragem no concreto

A ACI 318-19, capítulo 17, fundamenta as verificações em concreto de peso normal, fissurado por padrão. O código distingue armadura de ancoragem e armadura suplementar. A primeira pressupõe barras dimensionadas e desenvolvidas para transmitir o esforço. A segunda seleciona a condição do fator de redução para os modos previstos na tabela 17.5.3(b). O pryout usa a tabela 17.5.3(c).

- **Ductilidade.** É do aço (ACI 318-19, 2.3: alongamento ≥ 14 % e redução de área ≥ 30 %), não do tipo de instalação: A36, F1554 Gr 36/55/105 e A193 B7 são dúcteis pelos mínimos da especificação, a ISO 8.8 (12 %) é frágil, a SAE 1020 e a ISO 4.6 ficam como não comprovadas (φ do frágil, salvo certificado).
- **Concreto sem fissuras e barra de borda.** Marcados pelo engenheiro, valem ψ_c,N = 1,25 e ψ_c,P = 1,4 nos concretados e ψ_c,V = 1,4 (17.6.2.5.1, 17.6.3.3 e 17.7.2.5.1); com a barra de borda de Ø 12,5 mm ou mais, ψ_c,V = 1,2 no fissurado. Nos pós-instalados o cone continua como fissurado.
- **Limites de aplicação (17.3).** O f′c das contas vai até 69 MPa (concretados) e 55 MPa (pós-instalados); o pós-instalado acima de 55 MPa e o d_a acima de 4 in (101,6 mm) saem como condição do método não atendida.
- **Unidades.** Os coeficientes são os da ACI 318M (SI): 10 e 7 (24 e 17 em in-lb), 3,9 (16), 0,6 e 3,7 (7 e 9), 13 (160). A validação confere cada um contra a conversão exata: os da 318M são os in-lb arredondados para baixo, até 2,1 %.

- **Tração.** Entram o aço, o cone do grupo tracionado e, conforme o tipo, o apoio da cabeça, o gancho, o arrancamento lateral ou o limite do fabricante. A área projetada do cone é a união das projeções efetivas recortadas pelo bloco.
- **Resina.** São necessários a identificação e os dados do sistema avaliado para a barra, o embutimento e as condições de instalação. O cálculo considera τ_cr e τ_uncr, as verificações individual e de grupo, o efeito de borda e da excentricidade, os mínimos de espaçamento, borda e altura e a categoria de instalação. A maior tração sustentada de cálculo por barra é comparada com 0,55 φ N_ba. Uma resistência individual genérica entra apenas como limite adicional.
- **Pryout.** O concreto usa k_cp N_cb(g). Para o químico, a resistência nominal é k_cp mín(N_cb(g), N_a(g)). O fator de corte é aplicado uma vez. O subconjunto mobilizado acompanha o mecanismo de transferência. No contato direto verifica-se o subconjunto mais desfavorável.
- **Ruptura de borda.** O cálculo considera cada face, a fila solicitada, o menor c_a2, a excentricidade e′_V do grupo ativo (com a torção como |Mz|/V⊥ somada, 17.7.2.3) e as componentes normal e paralela. Em bloco baixo e estreito, a redução de c_a1 considera a maior distância às duas bordas laterais, como determina 17.7.2.1.2. A componente paralela considera o limite de duas vezes a resistência normal e combina as duas componentes por uma interação elíptica conservadora. A interação de ancoragem da seção 17.8 usa as razões governantes de tração e corte, todas da ACI (o aço à tração pela 17.6.1); ela também entra no automático que mandou a cortante aos chumbadores.
- **Limites da ligação.** A resistência global e a armadura da fundação pertencem ao modelo do bloco. A compatibilidade da rigidez rotacional com a análise global fica com o engenheiro; a placa flexível (abaixo) mostra a deformação da placa.

## Dispensas do responsável técnico

Uma regra de detalhamento (a₁, a₂, f_ck mínimo, bloco mínimo, arruela, rosca, número de chumbadores, largura da placa), uma condição de método (as da 17.11 e da 17.3) ou a flexão complementar do chumbador no graute pode ser dispensada pelo engenheiro, com justificativa escrita. A linha passa a ALERTA com a justificativa no começo da fórmula, sai do aproveitamento, e a base sai **Aprovado com dispensa do responsável técnico**; o memorial lista as dispensas nas hipóteses. Resistência e equilíbrio nunca são dispensáveis. Quando uma regra da Tabela 18 não serve, o modo **por fórmula** verifica o concreto pela ACI com as distâncias reais.

## Conferência na página e no memorial

A seção **Conferir as contas** mostra o equilíbrio da base (N, momentos com o binário da placa de cisalhamento, compressão C na área A_c, tração ΣT, as sobras, o centro da pressão, a pressão máxima e a linha neutra) e os esforços em cada chumbador, com o número do desenho e as razões pela resistência do aço da ACI. As figuras de conferência (pressões, tração a 45°, cone, ruptura da borda, concreto à frente da placa de cisalhamento e a interação 17.8) aparecem sob demanda e são as mesmas do memorial; as duas tabelas também vão no memorial, na seção "Equilíbrio e esforços nos chumbadores". O seletor da combinação desenhada diz por que cada uma importa.

## Soldas, busca e memorial

As soldas do pilar são grupos de segmentos de linha no contorno real de I/H ou U. Os segmentos menores que o mínimo geométrico saem das propriedades resistentes. A seleção da perna recalcula o grupo, seu centro, os momentos de inércia e o momento polar. As solicitações combinam a força normal, os dois momentos, as duas cortantes, a torção aplicada e a excentricidade do grupo. O metal-base é conferido por elemento, no pilar e na placa. O contorno das arruelas e os filetes da placa de cisalhamento têm verificações próprias.

A busca de menor massa recalcula cada combinação para cada par de diâmetro e espessura comercial. Somente um candidato que passa nas verificações e está livre de pendências pode ser sugerido. Os dados de um produto certificado permanecem vinculados à barra especificada. Uma busca sem solução significa que nenhum candidato avaliado atendeu sob aquelas hipóteses.

O memorial Word ou PDF é gerado pelo núcleo a partir do registro técnico. Os quadros separam esforços, resíduos de equilíbrio e resultados por combinação. As equações e figuras de cada verificação usam a combinação correspondente.

## Conferências reproduzíveis

Os testes de `tests/test_base_de_pilar_validacao.py` cobrem T01–T20 da auditoria. Incluem quadratura independente de p, xp e yp, inversão de momentos, rotação dos eixos, sensibilidade ao diâmetro e ao graute, mecanismos de cortante, grupo de soldas, ausência de dados e bloqueio da busca. O caso T20 usa quatro barras de ¾″ e espaçamento de 6″. A referência para a resistência de cálculo ao pryout é 28.497 lbf, com tolerância relativa de 0,2% para as conversões e os dados arredondados. Esse exemplo verifica o modo de ruptura de ancoragem descrito. [Relatório Hilti PROFIS, Waterfowl 2B03, pp. 7 e 10](https://files-ask.hilti.com/original/cd/cd1kczablk.pdf).

A validação independente de 01/12/2026 está em `tests/validacao_placa_base/`: 23 casos (compressão centrada, excêntrica elástica, tração, torção, as transições C2/C3 e T2/T3, flexão biaxial por integração própria, inversão de sinais, rotação, borda, grupo, graute, folga do furo, placa de cisalhamento, químico, U, esforços pequenos, sem equilíbrio, unidades da ACI, alavanca, interação, ductilidade e memorial) com o esperado calculado à mão. O relatório de homologação sai deles: `.venv/Scripts/python.exe scripts/relatorio_validacao_placa_base.py` escreve `docs/validacao_placa_base.md`.

As verificações de base também estão em `tests/test_base_de_pilar*.py`. A importação é exercitada em `tests/test_placa_base_pilares.py`, a página em `tests/test_placa_de_base_pagina.py` e a exportação em `tests/test_memorial_trecho.py`. O cálculo de ancoragens e as hipóteses do braço têm como referências a [ACI 318-19, capítulo 17](https://www.ocf.berkeley.edu/~chiep/wp-content/uploads/2024/01/CE-123-ACI-318-19.pdf) e a [nota técnica Hilti que aplica a EN 1992-4, 6.2.2.3](https://www.hilti.ch/medias/sys_master/documents/hf4/h84/10211081748510/HCW-FinalWhitePaper-SOFA-EN-04-2024-Technical-information-ASSET-DOC-23194478.pdf).
