## Regras de Cálculo — Sistema Kitagawa

Como o sistema classifica os dias, calcula horas e apura valores trabalhistas.

---

### Tipos de Dia

| Tipo | Quando ocorre | Regra de cálculo |
|------|---------------|-----------------|
| **H1** | Dias úteis (seg.–sex.) | Até 8h = horas normais · Acima de 8h = extras 50% |
| **H2** | Sábado | Primeiras 2h = extras 50% · Acima = extras 100% |
| **H3** | Domingo ou Feriado | Todas as horas = extras 100% (×2,0) |

---

### Multiplicadores

| Tipo de hora | Multiplicador | Exemplo (salário R$ 3.000 ÷ 220h = R$ 13,64/h) |
|-------------|--------------|-----------------------------------------------|
| Normal | ×1,0 | R$ 13,64/h |
| Extra 50% | ×1,5 | R$ 20,45/h |
| Extra 100% | ×2,0 | R$ 27,27/h |
| Noturno (22h–5h) | +20% sobre a hora | R$ 16,36/h |

> **Valor da hora** = Salário base ÷ 220h (jornada mensal padrão CLT)

---

### Adicional Noturno

Horas trabalhadas entre **22h00 e 05h00** recebem adicional de **20%** sobre o valor da hora normal.  
Pode ser acumulado com horas extras.

**Exemplo:** Trabalhou das 22h às 24h em dia útil (10h totais no dia):
- 8h normais = ×1,0
- 2h extras 50% = ×1,5
- Adicional noturno sobre as 2h (22h–24h) = +20%

---

### DSR — Descanso Semanal Remunerado

**Base legal:** CLT art. 7º + Súmula 172 TST

Quando há horas extras na semana, o valor do dia de descanso (domingo) é majorado proporcionalmente. O sistema calcula o DSR automaticamente semana a semana.

**Fórmula (Súmula 172 TST):**
```
DSR da semana = (valor das extras da semana) ÷ (dias úteis trabalhados na semana)
DSR mensal   = soma dos DSRs de cada semana
```

---

### Intervalo de Almoço

| Situação | Comportamento |
|----------|--------------|
| Batida de almoço informada | Desconto exato conforme horários registrados |
| Sem batida, jornada ≥ 4h | Desconto automático de **1 hora** |
| Sem batida, jornada < 4h | Sem desconto |

---

### Escalas de Ciclo

O sistema determina se um dia é Trabalho ou Folga com base na escala e na **data de início do ciclo**:

| Escala | Ciclo | Dias de trabalho | Dias de folga |
|--------|-------|-----------------|--------------|
| 5×2 | 7 dias | 5 | 2 |
| 6×1 | 7 dias | 6 | 1 |
| 12×36 | 48h | 12h de trabalho | 36h de folga |
| 4×3 | 7 dias | 4 | 3 |

---

### Cálculo de INSS (Progressivo 2026)

Alíquotas progressivas — cada trecho do salário paga a alíquota da sua faixa:

```
Faixa 1: até R$ 1.621,00       →  7,5%
Faixa 2: até R$ 2.902,84       →  9,0%
Faixa 3: até R$ 4.354,27       → 12,0%
Faixa 4: até R$ 8.475,55       → 14,0%
Teto de contribuição: R$ 988,09
```

---

### Cálculo de IRRF (2026 com Lei 15.270/2025)

**Passo 1 — Base tributável:**
```
Base = Salário bruto − INSS − (dependentes × R$ 189,59) − outras deduções
```

**Passo 2 — Tabela progressiva (Lei 15.191/2025, mantida em 2026):**
```
Até R$ 2.428,80        → isento
R$ 2.428,81–R$ 2.826,65 →  7,5% − R$ 182,16
R$ 2.826,66–R$ 3.751,05 → 15,0% − R$ 394,16
R$ 3.751,06–R$ 4.664,68 → 22,5% − R$ 675,49
Acima de R$ 4.664,68    → 27,5% − R$ 908,73
```

**Passo 3 — Redutor Lei 15.270/2025 (aplicado sobre o salário bruto):**
```
Bruto ≤ R$ 5.000,00              → IRRF = R$ 0,00 (isenção total)
R$ 5.000,01 a R$ 7.350,00       → Redutor = R$ 978,62 − (0,133145 × bruto)
Bruto > R$ 7.350,00              → sem redutor — tabela tradicional integral
```

**IRRF final** = max(0, IRRF_tabela − Redutor)

---

### Cálculo Completo — Exemplo Prático

**Dados:** Colaborador com salário R$ 2.200, jornada 8h/dia, escala 5×2, sem dependentes.

**Registros do mês:**
- 22 dias úteis · 3h extras 50% · 1 domingo trabalhado (8h) · 4h noturnas

```
Valor/hora = R$ 2.200 ÷ 220h = R$ 10,00/h

Salário base:              R$ 2.200,00
Extras 50%  (3h × R$15):  R$    45,00
Extras 100% (8h × R$20):  R$   160,00
Noturno     (4h × R$ 2):  R$     8,00
DSR sobre extras:          R$    17,58
──────────────────────────────────────
Total Bruto:               R$ 2.430,58

INSS:  R$ 194,44
IRRF:  R$   0,00  ← bruto ≤ R$ 5.000 → isenção Lei 15.270/2025
──────────────────────────────────────
Líquido:                   R$ 2.236,14
```

---

### Rescisão — Multa FGTS

| Tipo de desligamento | Multa sobre saldo FGTS |
|----------------------|----------------------|
| Sem justa causa (empresa demite) | 40% |
| Acordo mútuo — Lei 13.467/2017 | 20% |
| Culpa recíproca — CLT art. 484 | 20% |
| Pedido de demissão | Sem multa |
| Justa causa | Sem multa |

> ⚠️ O campo **"FGTS Acumulado"** na aba de Rescisão vem pré-preenchido com uma estimativa (8% × salário × meses). Confirme com o extrato real da conta FGTS do colaborador.
