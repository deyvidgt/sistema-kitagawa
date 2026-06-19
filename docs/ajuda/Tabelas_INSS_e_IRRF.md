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
*(Lei 9.250/95 — faixas inalteradas em 2026)*

**Base de cálculo** = Salário bruto − INSS − (nº dependentes × R$ 189,59) − outras deduções legais

| Base tributável (após deduções) | Alíquota | Dedução |
|---------------------------------|----------|---------|
| Até R$ 2.259,20 | Isento | — |
| R$ 2.259,21 a R$ 2.826,65 | 7,5% | R$ 169,44 |
| R$ 2.826,66 a R$ 3.751,05 | 15,0% | R$ 381,44 |
| R$ 3.751,06 a R$ 4.664,68 | 22,5% | R$ 662,77 |
| Acima de R$ 4.664,68 | 27,5% | R$ 896,00 |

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
Redutor = R$ 978,61 − (0,133145 × rendimento_bruto)
```
O redutor é limitado ao IRRF apurado (não gera crédito/restituição).

**Exemplos práticos:**

| Salário bruto | INSS | Base trib. | IRRF tradicional | Redutor | **IRRF final** |
|---------------|------|-----------|-----------------|---------|---------------|
| R$ 3.000 | R$ 245,68 | R$ 2.754,32 | R$ 37,88 | R$ 37,88 | **R$ 0,00** |
| R$ 5.000 | R$ 501,54 | R$ 4.498,46 | R$ 349,38 | R$ 349,38 | **R$ 0,00** |
| R$ 6.000 | R$ 669,27 | R$ 5.330,73 | R$ 569,95 | R$ 179,74 | **R$ 390,21** |
| R$ 7.000 | R$ 841,28 | R$ 6.158,72 | R$ 797,65 | R$ 46,59 | **R$ 751,06** |
| R$ 8.000 | R$ 975,27 | R$ 7.024,73 | R$ 1.035,80 | R$ 0,00 | **R$ 1.035,80** |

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
