## Atestados Médicos

Registro e controle de afastamentos médicos por doença, acidente ou tratamento.

---

### Registrar um Atestado

```
🩺 Atestados → "➕ Novo Atestado"
  Campos:
  - Funcionário:    selecione na lista
  - Data início:    primeiro dia de afastamento
  - Data fim:       último dia de afastamento
  - CID:            código da doença (ex.: J00 - Resfriado)
  - Médico / CRM:   identificação (opcional, mas recomendado)
  - Observações:    informações adicionais
  - Anexo:          foto ou PDF do documento
  
  Clique em "💾 Salvar Atestado"
```

---

### O que Acontece Automaticamente

Ao registrar um atestado:
- ✅ Dias marcados como "Atestado" na escala
- ✅ Não contam como falta no relatório
- ✅ KPI de absenteísmo atualizado no Dashboard
- ✅ Dias de atestado não geram horas extras nem desconto de horas

---

### Regras Trabalhistas

| Duração | Quem paga |
|---------|-----------|
| Até 15 dias | Empresa paga integralmente |
| A partir do 16º dia | INSS assume (auxílio-doença) |
| Acidente de trabalho | INSS desde o 1º dia (CAT obrigatória) |

> 💡 Consulte sempre o médico do trabalho ou o sindicato da categoria para casos específicos.

---

### Consultar Histórico de Atestados

```
🩺 Atestados
  → Lista de todos os atestados com filtros por:
    - Colaborador
    - Período
    - CID
  → Exportar em Excel
```

---

### Taxa de Absenteísmo

O **📊 Dashboard** exibe automaticamente a taxa de absenteísmo da equipe com base nos atestados registrados. Meta de referência: ≤ 3% (padrão ABTD).
