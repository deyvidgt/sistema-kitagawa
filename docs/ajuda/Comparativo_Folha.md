## Comparativo de Folha — Evolução Mensal do Custo de Pessoal

Painel que consolida e compara a folha de pagamento mês a mês, destacando variações significativas e identificando automaticamente as causas (horas extras, admissões, demissões, reajustes).

---

### Como Acessar

```
💰 Pagamentos e Trabalhistas → sub-aba "📊 Comparativo de Folha"
```

---

### Indicadores por Mês

Para cada mês exibido, o sistema calcula:

| Coluna | Descrição |
|--------|-----------|
| **Headcount** | Número de colaboradores ativos no mês |
| **Total Salários** | Soma dos salários base do período |
| **Total Extras** | Horas extras (50% e 100%) acumuladas |
| **Total Bruto** | Salários + extras + outros adicionais |
| **Total INSS** | Contribuição previdenciária descontada |
| **Total Líquido** | Custo líquido estimado da folha |
| **Admissões** | Colaboradores admitidos no mês |
| **Demissões** | Colaboradores desligados no mês |

---

### Período de Análise

- Por padrão exibe os **últimos 12 meses**.
- Ajustável para períodos de **3, 6, 12 ou 24 meses** no seletor.

---

### Alertas de Variação

O sistema sinaliza automaticamente variações acima do limite configurável (padrão: **±10%** mês a mês):

| Sinal | Significado |
|-------|-------------|
| 🔴 Alta | Aumento superior ao limite |
| 🟢 Baixa | Redução superior ao limite |
| ⚪ Estável | Variação dentro do esperado |

Ao clicar em uma variação sinalizada, o sistema exibe as **causas prováveis**: admissões, demissões, horas extras acumuladas ou reajustes salariais no período.

---

### Gráficos Disponíveis

| Gráfico | O que mostra |
|---------|-------------|
| **Linha — Evolução da Folha** | Custo bruto total ao longo dos meses |
| **Barras empilhadas** | Composição: salários + extras + outros |
| **Linha — Headcount** | Evolução do número de colaboradores |
| **Barras — Admissões vs Demissões** | Movimentação de pessoal por mês |
| **Variação % mês a mês** | Destaca picos e quedas percentuais |

---

### Exportação

```
📊 Comparativo de Folha → "📥 Exportar Excel"
→ Planilha com a tabela completa de evolução mensal

📊 Comparativo de Folha → "📥 Exportar CSV"
→ Arquivo CSV para análise em outras ferramentas
```

---

### Relação com Outras Abas

- **💰 Pagamentos e Trabalhistas** — fechamento individual de holerites
- **🏭 Custo por Equipe** — comparativo segmentado por equipe/setor
- **⏱️ Banco de Horas** — saldo de horas que impacta o custo de extras
- **📅 Fechamento de Mês** — origem dos dados de salários e extras

---

### Perguntas Frequentes

**Por que o custo de um mês parece mais alto do que o esperado?**  
Verifique a coluna "Extras" — horas extras acumuladas são a principal causa de variações inesperadas. Também confira se houve admissões ou rescisões no período.

**Os valores incluem encargos (FGTS, INSS patronal)?**  
O comparativo exibe o INSS descontado do colaborador (parte empregado). Para análise completa de encargos patronais, utilize o módulo **🏭 Custo por Equipe**.

**O comparativo considera colaboradores afastados?**  
Colaboradores em afastamento (INSS, férias) aparecem no headcount mas com os valores ajustados conforme o período trabalhado.

**Por que alguns meses aparecem com headcount zero?**  
Isso indica que não há registros de ponto lançados para aquele mês. Verifique o **📅 Fechamento de Mês** para garantir que o período foi processado corretamente.
