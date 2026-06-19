## Pagamentos e Cálculos Trabalhistas

Cálculo de holerite, 13º salário, férias proporcionais, rescisão e provisões mensais.

---

### Holerite (Contracheque)

```
💰 Pagamentos e Trabalhistas → aba "🧾 Gerar Holerite PDF"
  1. Selecione o colaborador
  2. Selecione o mês de referência
  3. Revise os descontos:
     - INSS (calculado automaticamente por faixas progressivas)
     - IRRF (com redutor Lei 15.270/2025 — isenção até R$ 5.000)
     - Vale Transporte, Adiantamento, outros descontos
  4. Clique em "📄 Gerar Holerite PDF"
```

O PDF inclui: dados do colaborador, período, proventos, descontos, líquido a receber e espaço para assinatura.

---

### 13º Salário

```
💰 Pagamentos → aba "💰 13º Salário"
  1. Selecione o colaborador
  2. Informe o mês de referência
  3. O sistema calcula:
     - Fração de meses trabalhados no ano (meses com ≥ 15 dias = mês cheio)
     - Valor bruto proporcional
     - 1ª parcela: 50% do bruto (adiantamento — até 30/novembro)
     - 2ª parcela: bruto − 1ª parcela, com desconto de INSS e IRRF
     - Líquido total
  4. "📄 Gerar PDF" — extrato completo
```

> **Atenção:** o cálculo usa o último dia do mês de referência para determinar a fração — correto mesmo quando a referência é "01/12".

---

### Férias Proporcionais

```
💰 Pagamentos → aba "🏖️ Férias Proporcionais"
  1. Selecione o colaborador e a data de referência
  2. O sistema calcula:
     - Período aquisitivo completado
     - Meses proporcionais (se aplicável)
     - Valor das férias + 1/3 constitucional
     - INSS e IRRF sobre férias
  3. "📄 Gerar PDF" do recibo de férias
```

---

### Rescisão Contratual

```
💰 Pagamentos → aba "📋 Rescisão"
  1. Selecione o colaborador e o tipo de desligamento:
     • Sem justa causa (empresa demite) → multa FGTS 40%
     • Justa causa                       → sem extras
     • Pedido de demissão               → sem multa FGTS
     • Acordo mútuo (Lei 13.467/2017)   → multa FGTS 20%
     • Culpa recíproca (CLT art. 484)   → multa FGTS 20%
  2. Informe a data de admissão e demissão
  3. Informe o saldo FGTS acumulado (extrato da CAIXA)
     ⚠️ Campo pré-preenchido com estimativa — confirme o valor real
  4. Clique em "🧮 Calcular" e depois "📄 Gerar Termo de Rescisão PDF"
```

**Verbas calculadas automaticamente:**
- Saldo de salário (dias trabalhados no mês)
- 13º proporcional (exceto justa causa)
- Férias proporcionais + 1/3 (exceto justa causa)
- Férias vencidas + 1/3 (se houver)
- Aviso prévio indenizado (Lei 12.506/2011)
- Multa FGTS (conforme tipo de desligamento)
- INSS e IRRF sobre verbas tributáveis

---

### Provisões Mensais

```
💰 Pagamentos → aba "📊 Provisões"
  → Exibe o custo completo de cada colaborador:
    - Salário base
    - Provisão 13º mensal (1/12 do salário)
    - Provisão férias + 1/3 (1/12 × 4/3)
    - Provisão FGTS (8%)
    - Provisão multa FGTS (40% do FGTS provisório)
    - INSS patronal (20%)
    - RAT + terceiros (~3%)
    - Custo total mensal e % de encargos
  → "📊 Exportar Excel DRE" — planilha contábil por equipe
```

---

### INSS e IRRF 2026

| Tabela | Vigência | Base legal |
|--------|---------|-----------|
| INSS progressivo (7,5% a 14%) | 01/01/2026 | Portaria MPS/MF nº 13/2026 |
| IRRF tabela tradicional | Desde mai/2025 | Lei 9.250/95 |
| Isenção IRRF até R$ 5.000 bruto | 01/01/2026 | Lei 15.270/2025 |
| Redutor parcial até R$ 7.350 bruto | 01/01/2026 | Lei 15.270/2025 |

> Consulte detalhes em **📋 Tabelas INSS e IRRF** na Central de Ajuda.

---

### Exportação em Lote

```
📅 Fechamento de Mês
  → Gera todos os holerites do mês de uma vez
  → Envia recibos via WhatsApp automaticamente
  → Exporta DRE de provisões em Excel
```

---

### Comparativo de Folha

```
💰 Pagamentos e Trabalhistas → aba "📊 Comparativo de Folha"
```

Duas sub-abas:

| Sub-aba | O que mostra |
|---------|-------------|
| **📅 Mês a Mês** | Evolução da folha total com causas de variação (admissões, demissões, extras) |
| **🏭 Por Equipe** | Comparativo de custo, extras e absenteísmo entre equipes |

> Para detalhes completos, consulte **🏭 Custo por Equipe** na Central de Ajuda.
