## Dashboard e Alertas

Painel central com indicadores em tempo real, gráficos analíticos e central de alertas inteligentes.

---

### KPIs Operacionais

| Indicador | O que mostra |
|-----------|-------------|
| 👥 Funcionários ativos | Total de colaboradores no período selecionado |
| ✅ Registros do mês | Dias de ponto lançados no período |
| ⏰ Horas extras | Total acumulado de horas extras no mês |
| 🏥 Atestados | Dias de afastamento médico no mês |
| 💰 Custo estimado | Custo total da folha com encargos |

---

### Gráficos Disponíveis

| Gráfico | O que mostra |
|---------|-------------|
| **Gauge de extras** | Percentual de horas extras sobre o total (meta: < 10%) |
| **Heatmap de presença** | Colaborador × dia da semana — ausências em destaque |
| **Linha de tendência** | Evolução mensal de horas normais, extras e custo |
| **Sunburst** | Distribuição de horas por tipo (normal/extra/noturno) |
| **Treemap** | Custo proporcional por equipe |
| **Waterfall** | Composição da folha: salário + extras + descontos = líquido |
| **Scatter** | Produtividade: horas totais vs. horas extras por colaborador |
| **Ranking** | Top colaboradores em horas extras do mês |

---

### Central de Alertas

```
🚨 Alertas (menu lateral)
```

| Alerta | Condição | Severidade |
|--------|----------|-----------|
| 🔴 Ponto pendente | Dia útil sem nenhum registro | CRÍTICA |
| 🔴 Férias vencidas | ≥ 12 meses sem férias tiradas | CRÍTICA |
| 🟠 Férias próximas do vencimento | 11 meses sem férias | ALTA |
| 🟠 Banco de horas crítico | Saldo acumulado > 40h | ALTA |
| 🟡 Alta taxa de atestados | Acima da média do período | MÉDIA |
| 🟡 7+ dias consecutivos | Possível violação da CLT | MÉDIA |
| 🟡 Contrato de experiência vencendo | Faltam ≤ 7 dias | MÉDIA |
| 🔵 Sem extras no período | Informativo — possível folga não registrada | BAIXA |

Clique em qualquer alerta para ver detalhes e ir direto à aba correspondente.

---

### KPIs de RH Avançados

Acesse via **📊 Análise → Dashboard de KPIs de RH**:

| KPI | Cálculo | Meta |
|-----|---------|------|
| **Taxa de Absenteísmo** | Dias ausentes ÷ dias úteis × 100 | ≤ 3% |
| **Turnover** | Demissões ÷ média de colaboradores × 100 | ≤ 5%/mês |
| **Custo de extras** | Valor extras ÷ folha total × 100 | ≤ 10% |
| **Índice de pontualidade** | Dias com registro no horário ÷ total de dias | ≥ 95% |

---

### Badge do Período Operacional

O badge no topo do Dashboard indica a fase atual da empresa:

| Badge | Período | Quando ativar |
|-------|---------|--------------|
| 🟢 **Safra** | Colheita / produção intensa | Alta demanda, extras esperadas |
| 🟡 **Entressafra** | Intervalo produtivo | Demanda normal |
| 🔴 **Manutenção** | Parada técnica | Equipe reduzida |

```
Configure em: 🌾 Período Operacional (menu lateral)
```

---

### Filtros do Dashboard

| Filtro | Opções |
|--------|--------|
| Período | Mês atual, mês anterior, últimos 30/60/90 dias, personalizado |
| Equipe | Todas ou equipe específica |
| Funcionário | Todos ou individual |

---

### Exportar Dados do Dashboard

```
📊 Dashboard → "📥 Exportar"
  → CSV com todos os registros do período filtrado
  → Excel com KPIs e gráficos (onde disponível)
```
