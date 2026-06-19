# 📈 Previsão de Folha

## O que é
Previsão do custo de folha para os próximos meses usando **Machine Learning** (Ridge Regression com 7 features).

## Como funciona
O modelo treina com os fechamentos mensais históricos e projeta os próximos meses com intervalo de confiança de ±7%.

### Features usadas
- Índice temporal (`idx`)
- Sazonalidade (`mes_seno`, `mes_cos`)
- Headcount e variação de headcount
- Folha do mês anterior (`folha_lag1`, `folha_lag2`)

## Interpretar resultados
- **Linha central** — previsão pontual
- **Faixa sombreada** — IC ±7% (mín/máx esperado)
- Quanto mais histórico disponível, mais precisa a previsão

## Requisitos
- Mínimo de **3 meses** de folha fechada para treinar o modelo
- Sem histórico: sistema usa estimativa `salários × 1,30` (encargos fixos)

## Fontes de dados
1. Tabela `folha_mensal` (fechamentos reais)
2. Fallback: `SUM(salario_base) × 1.30` dos funcionários ativos

## Como usar
1. Acesse **Previsão de Folha**
2. Selecione quantos meses projetar (1–12)
3. Analise o gráfico e a tabela de valores

> **Atenção:** IA/ML são estimativas. Use para planejamento orçamentário, não como valor definitivo.
