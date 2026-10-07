## Tabelas INSS e IRRF — 2026

Tabelas progressivas vigentes para cálculo automático nos holerites e rescisões.

---

### INSS Progressivo 2026
*(Portaria Interministerial MPS/MF nº 13, de 09/01/2026)*

| Faixa salarial | Alíquota |
|----------------|----------|
| Até R$ 1.621,00 | 7,5% |
| R$ 1.621,01 a R$ 2.902,84 | 9,0% |
| R$ 2.902,85 a R$ 4.354,27 | 12,0% |
| R$ 4.354,28 a R$ 8.475,55 | 14,0% |
| Acima de R$ 8.475,55 | Teto — R$ 988,09 |

> O INSS é progressivo: cada alíquota incide **apenas sobre o trecho** da faixa correspondente.

**Exemplo — salário R$ 3.000,00:**
```
Faixa 1: R$ 1.621,00 × 7,5%  = R$  121,57
Faixa 2: R$ 1.379,00 × 9,0%  = R$  124,11
─────────────────────────────────────────
INSS total:                    R$  245,68
```

---

### IRRF 2026 — Tabela Progressiva Base
*(Lei 15.191/2025 — vigente desde 05/2025 e mantida em 2026)*

**Base de cálculo** = Salário bruto − INSS − (nº dependentes × R$ 189,59) − outras deduções legais

| Base tributável (após deduções) | Alíquota | Dedução |
|---------------------------------|----------|---------|
| Até R$ 2.428,80 | Isento | — |
| R$ 2.428,81 a R$ 2.826,65 | 7,5% | R$ 182,16 |
| R$ 2.826,66 a R$ 3.751,05 | 15,0% | R$ 394,16 |
| R$ 3.751,06 a R$ 4.664,68 | 22,5% | R$ 675,49 |
| Acima de R$ 4.664,68 | 27,5% | R$ 908,73 |

**Fórmula:** `IRRF = (Base tributável × Alíquota) − Dedução`

**Dedução por dependente:** R$ 189,59/mês

---

### Isenção Ampliada — Lei 15.270/2025
*(Vigência: 01/01/2026)*

A Lei 15.270/2025 criou um **redutor adicional** aplicado *depois* da tabela progressiva, usando o **rendimento bruto mensal** (antes das deduções) como critério:

| Rendimento bruto mensal | Efeito |
|-------------------------|--------|
| Até R$ 5.000,00 | **Isenção total** — IRRF = R$ 0,00 |
| R$ 5.000,01 a R$ 7.350,00 | **Redução parcial** — fórmula linear |
| Acima de R$ 7.350,00 | Sem redutor — tabela tradicional integral |

**Fórmula do redutor parcial:**
```
Redutor = R$ 978,62 − (0,133145 × rendimento_bruto)
```
O redutor é limitado ao IRRF apurado (não gera crédito/restituição).

**Exemplos práticos:**

| Salário bruto | INSS | Base trib. | IRRF tradicional | Redutor | **IRRF final** |
|---------------|------|-----------|-----------------|---------|---------------|
| R$ 3.000 | R$ 248,60 | R$ 2.751,40 | R$ 24,19 | R$ 24,19 | **R$ 0,00** |
| R$ 5.000 | R$ 501,51 | R$ 4.498,49 | R$ 336,67 | R$ 336,67 | **R$ 0,00** |
| R$ 6.000 | R$ 641,51 | R$ 5.358,49 | R$ 564,85 | R$ 179,75 | **R$ 385,10** |
| R$ 7.000 | R$ 781,51 | R$ 6.218,49 | R$ 801,35 | R$ 46,60 | **R$ 754,75** |
| R$ 8.000 | R$ 921,51 | R$ 7.078,49 | R$ 1.037,85 | R$ 0,00 | **R$ 1.037,85** |

> Cálculo aplicado automaticamente em todos os holerites, rescisões e 13º.

---

### Salário Mínimo e Referências 2026

| Item | Valor | Base legal |
|------|-------|-----------|
| Salário mínimo nacional | R$ 1.621,00 | Decreto nº 12.302/2025 |
| Piso horário | R$ 7,37 | — |
| Teto INSS (salário de contribuição) | R$ 8.475,55 | Portaria MPS/MF 13/2026 |
| Teto de contribuição do segurado | R$ 988,09 | — |
| Dedução por dependente (IRRF) | R$ 189,59/mês | Lei 9.250/95 |
| Salário-família (até R$ 1.980,38) | R$ 67,54 | Portaria MPS/MF 13/2026 |

---

### FGTS

| Tipo | Percentual |
|------|-----------|
| FGTS mensal (empregado CLT) | 8% sobre remuneração bruta |
| Multa rescisória — sem justa causa | 40% sobre saldo FGTS |
| Multa rescisória — acordo mútuo (art. 484-A CLT) | 20% sobre saldo FGTS |
| Multa rescisória — culpa recíproca | 20% sobre saldo FGTS |

---

### Atualizar as Tabelas Manualmente

```
⚙️ Configurações → "📋 Tabelas Legais"
  → Edite os valores conforme novas portarias
  → Clique em "💾 Salvar" — vigência imediata nos próximos cálculos
```

> As tabelas ficam em `tabelas_legais.json` na pasta do sistema e são versionadas com backup automático.
