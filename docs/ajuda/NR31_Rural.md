## NR-31 Rural — Checklist de Segurança

Registro de inspeções de segurança conforme **NR-31 (Portaria MTE 86/2005)** — aplicada a atividades agrícolas, incluindo corte de cana-de-açúcar.

---

### Por que a NR-31

A NR-31 estabelece as condições mínimas de segurança para trabalhadores rurais. Em colheita de cana-de-açúcar, os requisitos mais autuados pelo MTE são:

- Fornecimento de **água potável** no campo (≥ 1 L/hora/trabalhador em trabalho pesado)
- Sanitários portáteis limpos próximos às frentes de trabalho
- **EPIs rurais** fornecidos: luva de raspa longa, perneira de couro, botina de couro, chapéu e protetor solar
- **Transporte** adequado para trabalhadores e ferramentas
- **Pausas para descanso** conforme WBGT (ver Monitoramento de Calor)

---

### Registrar Inspeção (Checklist)

```
🌾 NR-31 → aba "➕ Nova Inspeção"

  Data:         data da inspeção (hoje)
  Turno:        Manhã / Tarde / Noite
  Frente:       identificação da frente de corte (ex: Talhão 12-A)
  Responsável:  encarregado ou técnico de segurança

  Itens do checklist (27 itens em 6 categorias):
    💧 Água e Higiene
    🚻 Sanitários
    🚌 Transporte
    🦺 EPIs Rurais
    🩺 Saúde
    ⛑️ Segurança

  Para cada item: ✅ Conforme / ❌ Não Conforme / ➖ Não aplicável
  Observação por item (quando não conforme)

  Clique em "💾 Salvar Inspeção"
```

> Inspeções do mesmo dia/turno/frente substituem a anterior — o sistema usa INSERT OR REPLACE.

---

### Percentual de Conformidade

Cada inspeção calcula automaticamente:

```
% conformidade = itens conformes / (total − não aplicáveis) × 100
```

| Faixa | Status |
|-------|--------|
| ≥ 90% | ✅ Conforme |
| 70–89% | ⚠️ Atenção |
| < 70% | 🔴 Crítico |

---

### Histórico de Inspeções

```
🌾 NR-31 → aba "📋 Histórico"

  Filtros: frente, turno, responsável, período
  Visualizar % conformidade por frente ao longo do tempo
  → Exportar Excel / PDF para auditoria do MTE
```

---

### Integração com DDS

Realize o **DDS** (Diálogo Diário de Segurança) antes do início da jornada e registre em **DDS** no menu SST. O DDS complementa o checklist NR-31 como prova documental de orientação de segurança.

---

### Itens Críticos (penalidade imediata MTE)

| Item | Penalidade |
|------|-----------|
| Ausência de água potável na frente | Autuação imediata + embargo |
| Transporte inadequado (carroceria aberta) | Autuação |
| Trabalho sem EPI rural em calor extremo | Autuação + paralisação |

Documente a conformidade diariamente para amparo em fiscalizações.
