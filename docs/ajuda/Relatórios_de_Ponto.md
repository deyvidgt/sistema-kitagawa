## Relatórios de Ponto

Central de consulta, análise e exportação dos registros de ponto de cada colaborador.

---

### Espelho de Ponto Individual

```
📄 Relatórios de Ponto
  1. Selecione o colaborador na lista
  2. Selecione o mês e ano de referência
  3. Clique em "🔍 Carregar"
```

A tabela exibe por dia:

| Coluna | Descrição |
|--------|-----------|
| Data | Dia e dia da semana |
| Entrada / Saída | Horários registrados |
| Almoço | Intervalo (saída e retorno) |
| H. Normal | Horas dentro da jornada contratual |
| Extra 50% | Excedentes em dias úteis e sábados |
| Extra 100% | Domingos e feriados trabalhados |
| Noturno | Horas entre 22h e 5h (adicional 20%) |
| Total | Total de horas do dia |
| Status | Trabalho / Folga / Férias / Atestado / Feriado |

---

### Resumo Financeiro do Mês

Exibido abaixo da tabela de ponto:

| Item | Cálculo |
|------|---------|
| Salário Base | Valor fixo do cadastro |
| Extras 50% | Horas extras × valor/hora × 1,5 |
| Extras 100% | Horas em dom./feriado × valor/hora × 2,0 |
| Adicional Noturno | Horas noturnas × valor/hora × 1,2 |
| DSR | Descanso Semanal Remunerado (Súmula 172 TST) |
| INSS | Desconto progressivo (Lei 2026) |
| IRRF | Desconto com redutor Lei 15.270/2025 |
| **Total Bruto** | Soma de todos os proventos |
| **Líquido** | Bruto − INSS − IRRF − outros descontos |

---

### Exportar o Espelho

```
📄 Relatórios de Ponto → após carregar os registros:
  → "📊 Baixar Excel"  — planilha completa com todas as colunas
  → "📕 Baixar PDF"    — documento formatado para impressão e assinatura
```

---

### Relatório Consolidado (Todos os Colaboradores)

```
📄 Relatórios de Ponto → "📋 Relatório Consolidado"
  → Selecione o mês
  → Gera uma planilha com resumo de todos os colaboradores:
     Nome | Horas normais | Extras | Noturno | Total | Custo estimado
```

---

### Importar Ponto via Excel

```
📄 Relatórios → "📥 Importar Horários"
  1. Baixe o modelo de planilha
  2. Preencha: data, entrada, saída, intervalo
  3. Faça upload → o sistema valida e importa
```

Colunas reconhecidas: `data`, `entrada`, `saída`, `saida`, `almoço_saída`, `retorno`.

---

### Produtividade por Equipe

```
📈 Produtividade (menu lateral)
  → Comparativo de horas por colaborador e equipe
  → Filtros de período, equipe, turno e Top N
  → Ranking automático com exportação CSV
```
