# 🏭 Custo por Equipe

> **📌 Em resumo:** compara as **equipes entre si**: folha (salário + extras), **custo por colaborador**, horas normais/extras/noturnas e **absenteísmo** (atestados e faltas). Mostra quem está acima ou abaixo da média da empresa em tabela, barras, radar, gráfico custo × absenteísmo e evolução mês a mês, com exportação **Excel** e **PDF executivo**.
>
> **Quem usa:** RH, financeiro e gestores. **Onde fica:** menu **🏭 Custo por Equipe** ou *📊 Comparativo de Folha › 🏭 Por Equipe*.

<!-- print -->

---

### Como Acessar

Duas formas de abrir o relatório:

```
Opção A — Menu lateral:
  🏭 Custo por Equipe

Opção B — Dentro de Pagamentos e Trabalhistas:
  💰 Pagamentos e Trabalhistas → aba 📊 Comparativo de Folha → sub-aba 🏭 Por Equipe
```

---

### O que o Relatório Mostra

| Dimensão | O que é calculado |
|----------|------------------|
| **Folha** | Salário base total, custo de extras, custo total da equipe |
| **Custo/colaborador** | Custo total ÷ headcount — permite comparar equipes de tamanhos diferentes |
| **Horas** | Normais, extras 50%, extras 100% e adicional noturno por equipe |
| **Absenteísmo** | Dias de atestado + dias de falta + taxa % |

---

### Filtros

| Filtro | Opções |
|--------|--------|
| **Período** | Último mês, últimos 3, 6 ou 12 meses |

---

### As 5 Visões

#### 📋 Tabela Comparativa
Linha por equipe com todas as dimensões. A coluna **Δ vs Média** mostra em verde quando a equipe está abaixo da média da empresa e em vermelho quando está acima. Inclui ranking de custo total com barra de proporção.

#### 📊 Barras por Equipe

<!-- print: Custo_por_Equipe_Barras_por_Equipe | 📊 Barras por Equipe -->
Quatro gráficos lado a lado:
- Folha empilhada (salário base + extras) com linha de média
- Custo por colaborador comparativo
- Horas agrupadas por tipo (normal / extra 50% / extra 100% / noturno)
- Ausências empilhadas com taxa de absenteísmo no eixo secundário

#### 🕸️ Radar de Perfil

<!-- print: Custo_por_Equipe_Radar_de_Perfil | 🕸️ Radar de Perfil -->
Cada equipe como uma área em um gráfico radar com 5 eixos normalizados. Permite ver de forma visual qual equipe tem o maior "peso" em cada dimensão. Equipes com área maior consomem mais recursos proporcionalmente.

**Dimensões do radar:**
- Custo total
- Custo por colaborador
- Extras % da folha
- Horas extras totais
- Taxa de absenteísmo

#### 🔵 Custo vs Absenteísmo (Scatter)

<!-- print: Custo_por_Equipe_Custo_vs_Absenteismo | 🔵 Custo vs Absenteísmo -->
Cada equipe é um ponto — tamanho proporcional ao headcount. Dois eixos dividem o gráfico em 4 quadrantes:

| Quadrante | Interpretação |
|-----------|--------------|
| 🟢 Inferior esquerdo | Baixo custo + baixo absenteísmo — **ideal** |
| 🔴 Superior direito  | Alto custo + alto absenteísmo — **atenção prioritária** |
| 🟡 Inferior direito  | Alto custo, mas baixo absenteísmo — equipe cara mas presente |
| 🟡 Superior esquerdo | Baixo custo, mas alto absenteísmo — investigar causas |

#### 📈 Evolução Mensal

<!-- print: Custo_por_Equipe_Evolucao_Mensal | 📈 Evolução Mensal -->
Série temporal por equipe (filtro por equipe e período). Dois gráficos:
- Custo de extras mês a mês — identifica se uma equipe está melhorando ou piorando
- Ausências mês a mês — detecta sazonalidade ou surtos de afastamento

---

### KPIs de Destaque

No topo do relatório, 5 cards mostram imediatamente:

- **Equipes analisadas** — total com dados no período
- **Menor custo/colaborador** — equipe mais eficiente em custo
- **Maior custo/colaborador** — equipe com maior custo unitário
- **Menor absenteísmo** — equipe mais presente
- **Maior absenteísmo** — equipe com mais ausências

---

### Exportação

- **📊 Gerar Excel** — planilha com o resumo por equipe e a evolução mensal.
- **📄 Gerar PDF executivo** — relatório pronto para apresentar à direção.

Escolha o **Período de análise** no topo: *Último mês* ou *Últimos 3, 6 ou 12 meses*.

---

### Pré-requisitos

Para que o relatório tenha dados:

1. Funcionários devem ter o campo **Equipe** preenchido no cadastro
2. Deve haver **registros de ponto** no período selecionado
3. Atestados e faltas são opcionais — a aba calcula com o que existir

> 💡 Se uma equipe não aparecer, verifique se os funcionários têm o campo Equipe preenchido em **👥 Funcionários → Editar**.

---

### Relação com Outras Abas

- **📊 Comparativo de Folha** — visão temporal da mesma folha (mês a mês)
- **📉 Absenteísmo** — relatório detalhado de faltas e atestados por período
- **📊 Dashboard → KPIs de RH** — resumo de absenteísmo e turnover geral
- **🤖 IA Avançada → Risco de Turnover** — score preditivo por colaborador
