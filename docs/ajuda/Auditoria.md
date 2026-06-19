## Auditoria — Rastreamento Completo

O sistema registra **todas as ações críticas** realizadas por qualquer usuário, com data, hora, usuário e valores antes/depois da alteração.

---

### O que é Auditado

| Ação | O que fica registrado |
|------|----------------------|
| Cadastro de funcionário | Dados completos e usuário responsável |
| Edição de funcionário | Campos alterados (antes e depois) |
| Exclusão de funcionário | Snapshot completo do registro excluído |
| Inserção de ponto | Horários, colaborador e usuário |
| Edição de ponto | Horários anteriores e novos |
| Exclusão de ponto | Registro completo antes da exclusão |
| Login com sucesso | Usuário, hora e IP |
| Tentativa de login falha | Usuário, hora e número da tentativa |
| Logout | Usuário e hora |
| Restauração de backup | Arquivo usado e responsável |
| Importação em lote | Quantidade de registros e origem |
| Alteração de salário | Valor anterior e novo |
| Alteração de tabelas legais | Valores antes e depois |
| Mudança de período operacional | Período anterior e novo |

---

### Como Consultar

```
🔍 Auditoria
  Filtros disponíveis:
  → Período (data inicial e final)
  → Usuário que realizou a ação
  → Tipo de ação (LOGIN, INSERT, UPDATE, DELETE...)
  → Tabela afetada (registros, funcionarios, banco_horas...)
  → Busca por texto livre

  Clique em qualquer linha para expandir e ver:
  → Valores antes da alteração
  → Valores depois da alteração
  → IP / computador de origem (quando disponível)
```

---

### Exportar o Log

```
🔍 Auditoria → "📥 Exportar CSV"
  → Baixa o histórico completo com os filtros aplicados
```

---

### Casos de Uso Práticos

| Situação | Filtro recomendado |
|----------|-------------------|
| "Quem excluiu o ponto de João?" | Tabela: registros + Tipo: DELETE |
| "Quando o salário foi alterado?" | Funcionário: X + Tipo: UPDATE |
| "Quem fez login hoje?" | Tipo: LOGIN + Data: hoje |
| "Quem gerou holerite ontem?" | Tipo: HOLERITE + Data: ontem |
| "Alguém mudou a tabela de INSS?" | Tabela: tabelas_legais |
| "QR Ponto — quem bateu às 07h?" | Origem: QR Ponto + Hora |

---

### Tempo de Retenção

Os logs de auditoria são mantidos **indefinidamente** no banco de dados. Para arquivamento ou limpeza, exporte o CSV e mantenha localmente.

---

### Segurança

- O log de auditoria **não pode ser editado** por nenhum usuário — nem pelo admin
- Tentativas de login falhas ficam registradas mesmo sem acesso ao sistema
- Todas as sessões têm timestamp e associação ao usuário autenticado
