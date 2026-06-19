## Fechamento de Mês

Processo de apuração mensal: conferência de registros, geração de holerites e envio via WhatsApp.

---

### Quando Fazer

Ao final de cada mês, **antes do dia de pagamento**, realize o fechamento para:
- Confirmar que todos os pontos estão registrados
- Calcular INSS, IRRF e extras do período
- Gerar os holerites
- Enviar os recibos aos colaboradores

---

### Passo a Passo

```
📅 Fechamento de Mês
  1. Selecione o mês e ano de referência
  2. Clique em "🔍 Verificar Pendências"
     → Lista colaboradores com dias sem registro em dia útil
     → Corrija ou justifique cada pendência antes de continuar
  3. Clique em "🧮 Calcular Folha"
     → Processa horas, extras, INSS, IRRF e DSR de todos os colaboradores
  4. Revise o resumo da folha (custo total, extras, descontos)
  5. Clique em "📄 Gerar Holerites"
     → Um PDF por colaborador, salvo em exports/
  6. (Opcional) "📤 Enviar via WhatsApp"
     → Dispara os recibos para os colaboradores cadastrados
```

---

### Pendências Comuns

| Situação | Como resolver |
|----------|--------------|
| Colaborador sem registro | Registre o ponto em ✏️ Registrar Ponto ou justifique como folga/atestado |
| Ponto com hora errada | Edite diretamente em ✏️ Registrar Ponto → selecione o dia |
| Feriado não cadastrado | Adicione em 📅 Feriados antes de fechar |
| Atestado não lançado | Registre em 🩺 Atestados para não contar como falta |

---

### O que o Sistema Calcula Automaticamente

| Verba | Base de cálculo |
|-------|----------------|
| Horas normais | Registros dentro da jornada |
| Extras 50% | Excedente em dias úteis e sábados (2 primeiras horas) |
| Extras 100% | Domingos e feriados trabalhados |
| Adicional noturno | Horas entre 22h e 5h (+ 20%) |
| DSR | Descanso proporcional às extras (Súmula 172 TST) |
| INSS | Progressivo por faixas (Portaria MPS/MF 13/2026) |
| IRRF | Tabela progressiva + redutor Lei 15.270/2025 |

---

### Exportações Disponíveis

| Exportação | Formato | Conteúdo |
|-----------|---------|---------|
| Holerites | PDF | Um arquivo por colaborador |
| DRE de Provisões | Excel | Custo total e encargos por equipe |
| Espelho de ponto | PDF/Excel | Por colaborador |
| Resumo da folha | Excel | Consolidado com todos os valores |

---

### Reabrir um Fechamento

O fechamento **não bloqueia** os registros — é possível corrigir pontos e recalcular quantas vezes necessário antes do pagamento efetivo.

```
📅 Fechamento de Mês → selecione o mês → "🔄 Recalcular"
```

---

### WhatsApp no Fechamento

Ao clicar em "📤 Enviar via WhatsApp", o sistema:
1. Gera o holerite de cada colaborador
2. Envia para o número cadastrado no perfil do colaborador
3. Registra o envio no histórico de mensagens

> Configure o WhatsApp em `⚙️ Configurações → WhatsApp` antes do primeiro envio.
