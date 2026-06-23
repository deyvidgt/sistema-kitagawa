## Folha Mensal

Processamento e consulta da folha de pagamento mensal com cálculo automático de INSS, IRRF e descontos.

---

### O que a Folha Mensal Calcula

| Componente | Cálculo |
|-----------|---------|
| **Salário bruto** | `salario_base` + horas extras + adicionais |
| **Horas extras 50%** | HE × (salário/hora × 1,5) |
| **Horas extras 100%** | HE × (salário/hora × 2,0) |
| **Periculosidade** | 30% do salário mínimo nacional (NR-16) |
| **Insalubridade** | 10% / 20% / 40% do salário mínimo (NR-15) |
| **INSS** | Tabela progressiva 2025 (7,5% a 14%) |
| **IRRF** | Tabela progressiva 2025 após dedução INSS |
| **VT (desconto)** | Até 6% do salário bruto (Lei 7.418/85) |
| **Desconto falta** | `salario_base / 30 × dias_falta` |
| **FGTS (encargo)** | 8% do salário bruto (não desconta do colaborador) |
| **Líquido** | Bruto − INSS − IRRF − VT − outras deduções |

---

### Processar Folha do Mês

```
💰 Folha Mensal → aba "⚙️ Processar"

  Competência:   mês/ano (ex: 06/2026)
  → "🔄 Calcular Folha" — processa todos os ativos

  Revisão individual:
  → Selecione o funcionário → ajuste HE, adicionais, descontos extras
  → "💾 Salvar" por funcionário

  Fechar folha:
  → "✅ Fechar Competência" — status muda de Aberto para Pago
  → Folha fechada não permite mais edições
```

---

### Consultar / Filtrar

```
💰 Folha Mensal → aba "📋 Histórico"

  Filtros: Ano (campo numérico) + Status (Aberto / Pago / Cancelado)
  Selecione o período → lista colaboradores com valores calculados
  → "📄 Gerar Holerite PDF" por colaborador
  → "📥 Exportar Excel" com todos os campos
```

---

### Holerite PDF

O holerite gerado inclui:
- Dados da empresa (nome, CNPJ, endereço)
- Dados do colaborador (nome, função, matrícula, PIS, CBO)
- Período de referência
- Tabela de proventos e descontos com código e valor
- Líquido a receber em destaque
- Campo de assinatura

---

### Cancelar Folha

```
💰 Folha Mensal → selecione competência → "❌ Cancelar"
```

Requer perfil **admin** ou **gestor**. A ação é logada em auditoria com justificativa obrigatória.

---

### Tabelas Utilizadas

O sistema usa as tabelas legais vigentes em 2025. Para consultar:

- **📋 Tabelas Legais** — INSS, IRRF, FGTS, salário mínimo
- **🧮 Regras de Cálculo** — detalhamento das fórmulas

---

### Integração com Fechamento de Mês

A Folha Mensal é um dos componentes do **📅 Fechamento de Mês**. O fechamento consolida:
- Folha Mensal
- FGTS a recolher (GRF)
- INSS patronal (GPS)
- CNAB 240 (arquivo bancário para crédito de salários)
