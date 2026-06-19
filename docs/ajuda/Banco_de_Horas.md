## Banco de Horas

Controle do saldo de horas extras a compensar com folgas, com alertas automáticos de vencimento.

---

### O que é o Banco de Horas

Quando horas extras são **compensadas com folgas** em vez de pagamento direto, elas entram no banco de horas. O saldo positivo representa horas a compensar; saldo negativo representa débito do colaborador.

> **Base legal:** CLT art. 59, §2º. Prazo máximo de compensação: **6 meses** (ou até 1 ano por convenção coletiva). Saldo vencido deve ser pago com adicional.

---

### Visualizar o Saldo

```
⏱️ Banco de Horas
  1. Selecione o colaborador (ou "Todos" para visão geral)
  2. O sistema exibe:
     ✅ Saldo atual (positivo = horas a favor do colaborador)
     ❌ Saldo negativo = horas devidas ao empregador
     📋 Histórico completo de créditos e débitos
```

---

### Lançar Movimentação Manual

```
⏱️ Banco de Horas → "➕ Lançar Movimentação"
  1. Selecione o colaborador
  2. Selecione a data
  3. Tipo:
     → Crédito: horas extras que entram no banco
     → Débito:  folga compensada que sai do banco
  4. Quantidade de horas (ex.: 2.5 = 2h30min)
  5. Observação (obrigatório — fica no log de auditoria)
  6. Clique em "💾 Salvar"
```

---

### Alertas Automáticos

O sistema emite alertas no **📊 Dashboard → 🚨 Alertas** quando:

| Situação | Alerta | Severidade |
|----------|--------|-----------|
| Saldo > 40h | ⚠️ Banco crítico — programar folgas | ALTA |
| Saldo muito negativo | ⚠️ Débito elevado | ALTA |
| Crédito próximo do vencimento | 🕐 Vencimento em X dias | MÉDIA |

---

### Relatório de Banco de Horas

```
⏱️ Banco de Horas → "📊 Exportar Relatório"
  → Excel com:
     - Saldo atual de cada colaborador
     - Histórico completo de movimentações
     - Créditos próximos do vencimento
```

---

### Importar Horas do Fechamento

O banco de horas pode ser alimentado automaticamente durante o **📅 Fechamento de Mês**:

```
📅 Fechamento de Mês → opção "Enviar extras para banco de horas"
  → As horas extras do mês são creditadas automaticamente
  → Em vez de pagar em dinheiro, compensar com folga futura
```

---

### Boas Práticas

- Confira o saldo de todos os colaboradores **mensalmente**
- Programe folgas compensatórias **antes do vencimento** (6 meses)
- Use **💬 WhatsApp** para avisar colaboradores com saldo alto
- Registre sempre com observação clara — o histórico é auditado
- Negocie cronograma de compensação para evitar acúmulo excessivo
