# Validação independente da placa de base

Gerado em 01/12/2026 por `scripts/relatorio_validacao_placa_base.py`, a partir dos casos de `tests/validacao_placa_base/casos_validacao_placa_base.py`. Cada esperado é calculado à mão, com as fórmulas da norma escritas de novo, sem usar as funções do motor; o obtido é o que `core/base_de_pilar.py` devolve.

**Resultado: 104 de 104 grandezas atendem em 23 casos.**

Tolerâncias (critério interno, não da norma): conta fechada com as mesmas entradas 0,001 %; equilíbrio 0,01 % com folga absoluta perto de zero; integração numérica própria 0,1 %; coeficiente da ACI 318M (SI) contra o original em in-lb 2,5 % (os da ACI 318M são os in-lb arredondados para baixo, até 2,1 %, a favor da segurança).

## Caso 01 — Compressão centrada

- **Método:** NBR 8800:2025 6.7.2.2 a): σ = N/(ℓx·ℓy)
- **Entradas:** N = 300 kN, placa 600 × 400 mm

| Grandeza | Esperado | Obtido | Unidade | Desvio | Desvio % | Tolerância | Situação |
|---|---|---|---|---|---|---|---|
| caso C1 | 1 | 1 |  | 0 | +0,0000 % | 0 | atende |
| σ_c,Sd | 1,25 | 1,25 | MPa | 0 | +0,0000 % | 1,250000e-05 | atende |
| pressão do plano | 1,25 | 1,25 | MPa | 0 | +0,0000 % | 1,250000e-05 | atende |
| Σ tração nos chumbadores | 0 | 0 | N | 0 | — | 1,000000e-06 | atende |
| sobra de N | 0 | 0 | kN | 0 | — | 1,000000e-06 | atende |

## Caso 02 — Compressão excêntrica com contato integral (elástica)

- **Método:** Placa rígida, pressão linear: σ = N/A ± M·c/I (núcleo central e = 66,7 mm < ℓx/6 = 100 mm)
- **Entradas:** N = 240 kN, M = 16 kN·m, placa 600 × 400 mm

| Grandeza | Esperado | Obtido | Unidade | Desvio | Desvio % | Tolerância | Situação |
|---|---|---|---|---|---|---|---|
| σ máximo | 1,66667 | 1,66667 | MPa | 0 | +0,0000 % | 1,666667e-05 | atende |
| σ mínimo | 0,333333 | 0,333333 | MPa | 0 | +0,0000 % | 3,333333e-06 | atende |
| inclinação em y | 0 | 0 | MPa/mm | 0 | — | 1,000000e-12 | atende |
| Σ tração nos chumbadores | 0 | 0 | N | 0 | — | 1,000000e-06 | atende |

## Caso 03 — Tração pura

- **Método:** NBR 8800:2025 6.7.2.2 d): F_t = N/n
- **Entradas:** N = −80 kN, 4 chumbadores

| Grandeza | Esperado | Obtido | Unidade | Desvio | Desvio % | Tolerância | Situação |
|---|---|---|---|---|---|---|---|
| caso T1 | 1 | 1 |  | 0 | +0,0000 % | 0 | atende |
| F_t do chumbador 1 | 20000 | 20000 | N | 0 | +0,0000 % | 0,2 | atende |
| F_t do chumbador 2 | 20000 | 20000 | N | 0 | +0,0000 % | 0,2 | atende |
| F_t do chumbador 3 | 20000 | 20000 | N | 0 | +0,0000 % | 0,2 | atende |
| F_t do chumbador 4 | 20000 | 20000 | N | 0 | +0,0000 % | 0,2 | atende |
| compressão no concreto | 0 | 0 | MPa | 0 | — | 1,000000e-09 | atende |

## Caso 04 — Cortante com torção (grupo elástico)

- **Método:** V_i = M_z·r_i/Σr² (rigidez igual, contato simultâneo); ACI 318-19 17.2.1
- **Entradas:** M_z = 10 kN·m; x = ±150, y = ±100 mm (auditoria) e x = ±240, y = ±100 mm (base)

| Grandeza | Esperado | Obtido | Unidade | Desvio | Desvio % | Tolerância | Situação |
|---|---|---|---|---|---|---|---|
| V_i do chumbador 1 (auditoria) | 13867,5 | 13867,5 | N | 0 | +0,0000 % | 0,138675 | atende |
| V_i do chumbador 2 (auditoria) | 13867,5 | 13867,5 | N | 0 | +0,0000 % | 0,138675 | atende |
| V_i do chumbador 3 (auditoria) | 13867,5 | 13867,5 | N | 0 | +0,0000 % | 0,138675 | atende |
| V_i do chumbador 4 (auditoria) | 13867,5 | 13867,5 | N | 0 | +0,0000 % | 0,138675 | atende |
| Σ V_x (auditoria) | 0 | 0 | N | 0 | — | 1,000000e-06 | atende |
| Σ V_y (auditoria) | 0 | 0 | N | 0 | — | 1,000000e-06 | atende |
| Σ (x·V_y − y·V_x) (auditoria) | 1,000000e+07 | 1,000000e+07 | N·mm | 0 | +0,0000 % | 1000 | atende |
| V_i do chumbador 1 (base) | 9615,38 | 9615,38 | N | 0 | +0,0000 % | 0,0961538 | atende |
| V_i do chumbador 2 (base) | 9615,38 | 9615,38 | N | 0 | +0,0000 % | 0,0961538 | atende |
| V_i do chumbador 3 (base) | 9615,38 | 9615,38 | N | 0 | +0,0000 % | 0,0961538 | atende |
| V_i do chumbador 4 (base) | 9615,38 | 9615,38 | N | 0 | +0,0000 % | 0,0961538 | atende |

## Caso 05 — Transição de contato: C2 para C3

- **Método:** NBR 8800:2025 6.7.1.4 e 6.7.2.2 b): ℓ_c = ℓx − 2e, σ = N/(ℓ_c·ℓy); C3 a partir de 2M = N·(ℓx − N/(σ_c,Rd·ℓy))
- **Entradas:** N = 300 kN; M = 0,98 e 1,0001 × 82,59 kN·m

| Grandeza | Esperado | Obtido | Unidade | Desvio | Desvio % | Tolerância | Situação |
|---|---|---|---|---|---|---|---|
| abaixo da fronteira: C2 | 1 | 1 |  | 0 | +0,0000 % | 0 | atende |
| acima da fronteira: C3 | 1 | 1 |  | 0 | +0,0000 % | 0 | atende |
| σ_c,Sd em C2 | 12,4124 | 12,4124 | MPa | 0 | +0,0000 % | 1,241238e-04 | atende |
| σ_c,Rd | 15,1786 | 15,1786 | MPa | 0 | +0,0000 % | 1,517857e-04 | atende |
| F_t logo acima da fronteira (contínuo) | 0 | 8,41729 | N | 8,41729 | — | 200 | atende |

## Caso 06 — Transição para o levantamento: T2 para T3

- **Método:** NBR 8800:2025 6.7.2.2 e): F_t = |N|/n + M/(n·a); o lado oposto F = |N|/n − M/(n·a)
- **Entradas:** N = −100 kN; e = 0,9·a e 1,0001·a, a = 240 mm

| Grandeza | Esperado | Obtido | Unidade | Desvio | Desvio % | Tolerância | Situação |
|---|---|---|---|---|---|---|---|
| e < a: T2 | 1 | 1 |  | 0 | +0,0000 % | 0 | atende |
| F_t do lado tracionado | 47500 | 47500 | N | 0 | +0,0000 % | 0,475 | atende |
| F do lado oposto | 2500 | 2500 | N | 0 | +0,0000 % | 0,025 | atende |
| F_t em e = a (contínuo) | 50000 | 50002,2 | N | 2,22222 | +0,0044 % | 50 | atende |

## Caso 07 — Flexão biaxial (M e M_y simultâneos)

- **Método:** Equilíbrio de forças e momentos: o bloco σ_c,Rd na zona (laço) e a pressão elástica numa malha 600 × 600, menos os chumbadores
- **Entradas:** N = 300 kN, M = 60 kN·m, M_y = 10 kN·m

| Grandeza | Esperado | Obtido | Unidade | Desvio | Desvio % | Tolerância | Situação |
|---|---|---|---|---|---|---|---|
| bloco: C − ΣT = N | 3,000000e+05 | 3,000000e+05 | N | 0 | +0,0000 % | 30 | atende |
| bloco: C·x̄ − ΣT·x = M | 6,000000e+07 | 6,000000e+07 | N·mm | -1,490116e-08 | -0,0000 % | 6000 | atende |
| bloco: C·ȳ − ΣT·y = M_y | 1,000000e+07 | 1,000000e+07 | N·mm | 2,607703e-08 | +0,0000 % | 1000 | atende |
| elástica: C − ΣT = N | 3,000000e+05 | 2,999998e+05 | N | -0,224919 | -0,0001 % | 300 | atende |
| elástica: momento em x = M | 6,000000e+07 | 5,999986e+07 | N·mm | -135,27 | -0,0002 % | 60000 | atende |
| elástica: momento em y = M_y | 1,000000e+07 | 9,999973e+06 | N·mm | -26,8623 | -0,0003 % | 10000 | atende |

## Caso 08 — Inversão dos sinais dos momentos

- **Método:** Simetria: F(x, y) com (M, M_y) = F(−x, −y) com (−M, −M_y)
- **Entradas:** N = 50 kN, M = ±40 kN·m, M_y = ±8 kN·m

| Grandeza | Esperado | Obtido | Unidade | Desvio | Desvio % | Tolerância | Situação |
|---|---|---|---|---|---|---|---|
| F em (-240; -100) | 24523,8 | 24523,8 | N | 0 | +0,0000 % | 0,245238 | atende |
| F em (-240; 100) | 23620,9 | 23620,9 | N | 0 | +0,0000 % | 0,236209 | atende |
| F em (240; -100) | 2442,75 | 2442,75 | N | 0 | +0,0000 % | 0,0244275 | atende |
| F em (240; 100) | 1539,86 | 1539,86 | N | 0 | +0,0000 % | 0,0153986 | atende |

## Caso 09 — Rotação de 90° da geometria e das cargas

- **Método:** Placa 520 × 520 com chumbadores em (±180; ±180): M em x equivale a M_y em y (elástica)
- **Entradas:** N = 60 kN, M = 30 kN·m (ou M_y = 30 kN·m)

| Grandeza | Esperado | Obtido | Unidade | Desvio | Desvio % | Tolerância | Situação |
|---|---|---|---|---|---|---|---|
| maior tração | 21632,2 | 21632,2 | N | 3,637979e-12 | +0,0000 % | 2,16322 | atende |
| pressão central | -2,74328 | -2,74328 | MPa | -4,440892e-16 | -0,0000 % | 2,743284e-04 | atende |
| inclinação (a_x de M = a_y de M_y) | 0,0218924 | 0,0218924 | MPa/mm | 0 | +0,0000 % | 2,189235e-06 | atende |

## Caso 10 — Chumbadores próximos à borda do concreto

- **Método:** ACI 318-19 17.6.2: φ·(A_Nc/A_Nco)·ψ_ed,N·N_b, h_ef reduzido pela 17.6.2.1.2 (três ou mais bordas a menos de 1,5·h_ef)
- **Entradas:** N = −200 kN, bloco 700 × 500 × 900 mm, h_ef = 465 mm

| Grandeza | Esperado | Obtido | Unidade | Desvio | Desvio % | Tolerância | Situação |
|---|---|---|---|---|---|---|---|
| φ·N_cbg | 90119,4 | 90119,4 | N | 0 | +0,0000 % | 0,901194 | atende |

## Caso 11 — Redução por efeito de grupo

- **Método:** ACI 318-19 17.6.2.1 e 17.6.2.2.3: A_Nc do grupo 2 × 2 sem bordas; N_b = 3,9·√f′c·h_ef^(5/3) (SI) = 16·√f′c·h_ef^(5/3) (in-lb)
- **Entradas:** N = −200 kN, bloco 2200 × 2000 × 1000 mm, h_ef = 465 mm

| Grandeza | Esperado | Obtido | Unidade | Desvio | Desvio % | Tolerância | Situação |
|---|---|---|---|---|---|---|---|
| φ·N_cbg | 5,854652e+05 | 5,854652e+05 | N | 0 | +0,0000 % | 5,85465 | atende |
| N_b em SI contra o in-lb | 5,449822e+05 | 5,442388e+05 | N | -743,344 | -0,1364 % | 5449,82 | atende |

## Caso 12 — Graute fino e espesso

- **Método:** ACI 318-19 17.7.1.2.1 (0,80 na camada de graute); acima do padrão da Tabela 18, a flexão do chumbador (EN 1992-4:2018 6.2.2.3, seção pela NBR 8800 5.4.2.2)
- **Entradas:** V = 40 kN em 4 chumbadores com arruelas soldadas; e_n = 60 (padrão) e 100 mm

| Grandeza | Esperado | Obtido | Unidade | Desvio | Desvio % | Tolerância | Situação |
|---|---|---|---|---|---|---|---|
| graute padrão: sem a flexão | 1 | 1 |  | 0 | +0,0000 % | 0 | atende |
| φ·V_sa com o 0,80 | 48772,1 | 48772,1 | N | 0 | +0,0000 % | 0,487721 | atende |
| graute de 100 mm: σ na rosca | 432,848 | 432,848 | MPa | 0 | +0,0000 % | 0,00432848 | atende |
| área A_se do motor contra a ASME | 390,802 | 390,802 | mm² | 0 | +0,0000 % | 3,90802 | atende |

## Caso 13 — Chumbadores com furo de folga

- **Método:** Deslizamento antes do contato = (d_f − d_b)/2; só metade dos chumbadores engata (AISC Design Guide 1)
- **Entradas:** d_f = 27 mm, d_b = 25 mm; limite de 2,0 e 0,5 mm

| Grandeza | Esperado | Obtido | Unidade | Desvio | Desvio % | Tolerância | Situação |
|---|---|---|---|---|---|---|---|
| folga de 1.0 mm ≤ 2,0 mm passa | 1 | 1 |  | 0 | +0,0000 % | 0 | atende |
| folga de 1.0 mm > 0,5 mm reprova | 1 | 1 |  | 0 | +0,0000 % | 0 | atende |
| cortante por chumbador (2 de 4) | 10000 | 10000 | N | 0 | +0,0000 % | 0,1 | atende |

## Caso 14 — Placa de cisalhamento (shear lug)

- **Método:** ACI 318-19 17.11.2 (0,65·1,7·f′c·A_ef,sl·ψ_brg,sl, faixa de 2·t_sl), 17.11.1.1.9 (binário e_n + h_ef,sl/2) e 17.11.3 (φ = 0,65)
- **Entradas:** N = 300 kN, V = 60 kN sem direção; placa 150 × 19 mm, b_v = 150 mm; bloco 900 × 900 × 800 mm

| Grandeza | Esperado | Obtido | Unidade | Desvio | Desvio % | Tolerância | Situação |
|---|---|---|---|---|---|---|---|
| φ·V_brg,sl | 1,889550e+05 | 1,889550e+05 | N | 0 | +0,0000 % | 1,88955 | atende |
| ΔM do binário | 4,74 | 4,74 | kN·m | 0 | +0,0000 % | 4,740000e-05 | atende |
| σ_c,Sd com M + ΔM | 1,31949 | 1,31949 | MPa | 0 | +0,0000 % | 1,319493e-04 | atende |
| φ·V_cb,sl à frente | 69049,3 | 69049,3 | N | 0 | +0,0000 % | 0,690493 | atende |

## Caso 15 — Chumbador químico (aderência)

- **Método:** ACI 318-19 17.6.5: N_ba = λ_a·τ_cr·π·d_a·h_ef; c_Na = 10·d_a·√(τ_uncr/7,6) (SI) = 10·d_a·√(τ_uncr/1100) (in-lb)
- **Entradas:** τ_cr = 8 MPa, τ_uncr = 12 MPa, h_ef = 200 mm, Ø 1"

| Grandeza | Esperado | Obtido | Unidade | Desvio | Desvio % | Tolerância | Situação |
|---|---|---|---|---|---|---|---|
| N_ba | 1,256637e+05 | 1,256637e+05 | N | 0 | +0,0000 % | 1,25664 | atende |
| c_Na em SI contra o in-lb | 314,467 | 314,14 | mm | -0,326366 | -0,1038 % | 3,14467 | atende |

## Caso 16 — Perfil U com geometria assimétrica

- **Método:** x̄ = Σ(A·x)/ΣA das duas mesas e da alma, do dorso da alma
- **Entradas:** U 6" × 12,20: d = 152,4, b_f = 48,8, t_w = 5,08, t_f = 8,71 mm

| Grandeza | Esperado | Obtido | Unidade | Desvio | Desvio % | Tolerância | Situação |
|---|---|---|---|---|---|---|---|
| x̄ | 14,64 | 14,64 | mm | 3,552714e-15 | +0,0000 % | 1,463999e-04 | atende |

## Caso 17 — Estrutura com esforços muito pequenos

- **Método:** Tolerâncias absolutas: os resíduos ficam perto de zero e todo número é finito
- **Entradas:** N = 0,01 kN, M = 0,001 kN·m, V = 0,001 kN

| Grandeza | Esperado | Obtido | Unidade | Desvio | Desvio % | Tolerância | Situação |
|---|---|---|---|---|---|---|---|
| todos os números finitos | 1 | 1 |  | 0 | +0,0000 % | 0 | atende |
| sobra de N | 0 | 0 | kN | 0 | — | 1,000000e-09 | atende |
| sobra de M | 0 | 0 | kN·m | 0 | — | 1,000000e-09 | atende |
| aproveitamento finito e pequeno | 1 | 1 |  | 0 | +0,0000 % | 0 | atende |

## Caso 18 — Estrutura sem solução de equilíbrio

- **Método:** A pressão σ_c,Rd e os chumbadores não equilibram N e M: nenhuma conta que dependa deles vale
- **Entradas:** N = 300 kN, M = 2000 kN·m, placa padrão

| Grandeza | Esperado | Obtido | Unidade | Desvio | Desvio % | Tolerância | Situação |
|---|---|---|---|---|---|---|---|
| equilíbrio inválido | 1 | 1 |  | 0 | +0,0000 % | 0 | atende |
| status NÃO OK | 1 | 1 |  | 0 | +0,0000 % | 0 | atende |
| as linhas dependentes saem sem número | 1 | 1 |  | 0 | +0,0000 % | 0 | atende |

## Caso A1 — Unidades: ACI 318-19 (in-lb) e o programa (N, mm, MPa)

- **Método:** A mesma conta nas duas unidades; o coeficiente SI da ACI 318M é o in-lb arredondado para baixo (até 2,1 %)
- **Entradas:** f′c = 25 MPa, c_a1 = 200 mm, h_ef = 400 mm, A_brg = 900 mm²

| Grandeza | Esperado | Obtido | Unidade | Desvio | Desvio % | Tolerância | Situação |
|---|---|---|---|---|---|---|---|
| N_b concretado: 10 (SI) × 24 (in-lb) | 4,017423e+05 | 4,000000e+05 | N | -1742,32 | -0,4337 % | 10043,6 | atende |
| N_b pós-instalado: 7 × 17 | 2,845675e+05 | 2,800000e+05 | N | -4567,48 | -1,6051 % | 7114,19 | atende |
| V_b: 3,7 × 9 | 53264 | 52325,9 | N | -938,108 | -1,7612 % | 1331,6 | atende |
| N_sb: 13 × 160 | 3,985664e+05 | 3,900000e+05 | N | -8566,44 | -2,1493 % | 9964,16 | atende |
| SI nunca acima da conversão exata | 1 | 1 |  | 0 | +0,0000 % | 0 | atende |
| N_p: 8·A_brg·f′c (homogênea) | 1,800000e+05 | 1,800000e+05 | N | -9,429641e-09 | -0,0000 % | 1,8 | atende |
| f_uta ≤ 862 MPa = 125 ksi | 861,845 | 862 | MPa | 0,155338 | +0,0180 % | 0,861845 | atende |
| f′c ≤ 69 MPa = 10 000 psi (concretado) | 68,9476 | 69 | MPa | 0,0524271 | +0,0760 % | 0,689476 | atende |
| d_a ≤ 101,6 mm = 4 in | 101,6 | 101,6 | mm | 0 | +0,0000 % | 0,001016 | atende |

## Caso A2 — Efeito alavanca na placa (placa rígida)

- **Método:** NBR 8800:2025 6.3.5: t_rígida = √[4·(b − 0,5·d_b)·F_t·γ_a1/(p·f_u)]
- **Entradas:** N = −60 kN, M = 40 kN·m

| Grandeza | Esperado | Obtido | Unidade | Desvio | Desvio % | Tolerância | Situação |
|---|---|---|---|---|---|---|---|
| t_rígida | 17,0846 | 17,0846 | mm | 0 | +0,0000 % | 1,708455e-04 | atende |
| t_p ≥ t_rígida quando a espessura passa | 1 | 1 |  | 0 | +0,0000 % | 0 | atende |

## Caso A3 — Interação tração × cortante

- **Método:** ACI 318-19 17.8.1 a 17.8.3
- **Entradas:** (0,15; 0,90), (0,65; 0,45) e (0,70; 0,60)

| Grandeza | Esperado | Obtido | Unidade | Desvio | Desvio % | Tolerância | Situação |
|---|---|---|---|---|---|---|---|
| 0,15 ≤ 0,2: dispensada | 1 | 1 |  | 0 | +0,0000 % | 0 | atende |
| 0,65 + 0,45 | 1,1 | 1,1 |  | 0 | +0,0000 % | 1,100000e-05 | atende |
| 1,10 ≤ 1,2 atende | 1 | 1 |  | 0 | +0,0000 % | 0 | atende |
| 1,30 > 1,2 reprova | 1 | 1 |  | 0 | +0,0000 % | 0 | atende |

## Caso A4 — Ductilidade do aço do chumbador

- **Método:** ACI 318-19, 2.3: alongamento ≥ 14 % e redução de área ≥ 30 %; φ 0,75/0,65 dúctil e 0,65/0,60 frágil (Tabela 17.5.3a)
- **Entradas:** A36, F1554 Gr 105, ISO 8.8 e SAE 1020

| Grandeza | Esperado | Obtido | Unidade | Desvio | Desvio % | Tolerância | Situação |
|---|---|---|---|---|---|---|---|
| A36 dúctil | 1 | 1 |  | 0 | +0,0000 % | 0 | atende |
| F1554 Gr 105 dúctil | 1 | 1 |  | 0 | +0,0000 % | 0 | atende |
| ISO 8.8 frágil (12 %) | 1 | 1 |  | 0 | +0,0000 % | 0 | atende |
| SAE 1020 não comprovado (frágil) | 1 | 1 |  | 0 | +0,0000 % | 0 | atende |
| químico com A36 usa o φ dúctil | 1 | 1 |  | 0 | +0,0000 % | 0 | atende |

## Caso A5 — Memorial e interface

- **Método:** Os valores do registro técnico (que o memorial usa) são os da tela, na precisão gravada
- **Entradas:** N = −60 kN, M = 40 kN·m, V = 20 kN, arruelas soldadas

| Grandeza | Esperado | Obtido | Unidade | Desvio | Desvio % | Tolerância | Situação |
|---|---|---|---|---|---|---|---|
| Placa de base: espessura t_p ≥ t_p,min: solicitante | 24,5819 | 24,582 | mm | 1,034182e-04 | +0,0004 % | 0,0245819 | atende |
| Placa de base: sem efeito alavanca nos chumbadores (placa rígida): solicitante | 17,0846 | 17,085 | mm | 4,481473e-04 | +0,0026 % | 0,0170846 | atende |
| Chumbador: diâmetro d_b ≥ d_b,min: solicitante | 17,5697 | 17,57 | mm | 2,554417e-04 | +0,0015 % | 0,0175697 | atende |
| Cortante: arruelas especiais soldadas: solicitante | 20 | 20 | kN | 0 | +0,0000 % | 0,02 | atende |
| Chumbador: aço à cortante (ACI 318-19): solicitante | 5 | 5 | kN | 0 | +0,0000 % | 0,005 | atende |
| Solda do pilar na placa: filete no ponto mais solicitado: solicitante | 0,568956 | 0,569 | kN/mm | 4,396177e-05 | +0,0077 % | 0,001 | atende |
| Solda do pilar na placa: metal-base do pilar: solicitante | 0,520793 | 0,521 | — | 2,074668e-04 | +0,0398 % | 0,001 | atende |
| Solda do pilar na placa: metal-base da placa: solicitante | 0,100251 | 0,1 | — | -2,510469e-04 | -0,2504 % | 0,001 | atende |
| Solda do pilar na placa: perna mínima: solicitante | 5 | 5 | mm | 0 | +0,0000 % | 0,005 | atende |
| Solda do pilar na placa: perna máxima na ponta da mesa: solicitante | 5 | 5 | mm | 0 | +0,0000 % | 0,005 | atende |
| Solda das arruelas na placa: filete no contorno: solicitante | 0,218166 | 0,218 | kN/mm | -1,661565e-04 | -0,0762 % | 0,001 | atende |
| Solda das arruelas na placa: perna mínima: solicitante | 5 | 5 | mm | 0 | +0,0000 % | 0,005 | atende |
