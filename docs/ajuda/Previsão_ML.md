# 🤖 Previsão ML — quem tem mais chance de faltar

> **📌 Em resumo:** um modelo de **aprendizado de máquina (RandomForest)**, treinado só com o histórico do próprio sistema, calcula para os **próximos 3 a 14 dias** a **probabilidade de cada funcionário faltar**, dia a dia. Mostra os de maior risco primeiro e quais fatores mais pesam. Funciona sem internet. Quem passa de **70%** também aparece na Central de Alertas.
>
> **Quem usa:** gestores e RH, para planejar cobertura. **Onde fica:** **🤖 IA Avançada › aba 🤖 Previsão ML**.

<!-- print -->

---

## Passo a passo

1. Ajuste **Meses de histórico para treinar** (3 a 24; padrão 6).
2. Ajuste **Dias a prever** (3 a 14; padrão 7).
3. Clique em **🧠 Treinar e Prever** (leva alguns segundos).
4. Cada funcionário aparece numa caixa com o **risco máximo** do período (🔴 acima de 50%, 🟠 abaixo) — abra para ver a probabilidade de cada dia.
5. No fim, a tabela de **importância dos fatores** mostra o que mais influenciou o modelo.

---

## O que o modelo considera

| Fator | O que representa |
|---|---|
| Dia da semana, mês e semana do mês | Padrões de calendário (ex.: segundas, fim de mês) |
| Tipo de escala | 5x2, 6x1, 12x36… |
| Média de faltas nos últimos 30 dias | Tendência recente da pessoa |
| Média de faltas naquele dia da semana | Hábito por dia |
| Saldo do banco de horas | Acúmulo de horas |
| Atestados nos últimos 90 dias | Saúde recente |
| Total de ocorrências | Histórico disciplinar |

---

## Como interpretar

| Probabilidade | Sugestão |
|---|---|
| até 20% | Sem ação |
| 21% a 50% | Acompanhar |
| 51% a 75% | Planejar quem cobre |
| acima de 75% | Ter substituto definido |

> É **probabilidade**, não certeza. Use para planejar a escala, nunca para punir ninguém.

---

## Perguntas comuns

**"Dados insuficientes para treinar o modelo".** Precisa de pelo menos alguns meses de ponto lançado. Se aparecer *"verifique se há faltas registradas"*, o histórico não tem nenhuma falta para o modelo aprender.

**Precisa de internet ou chave de IA?** Não. Tudo roda no próprio sistema (scikit-learn).

**A previsão muda a cada vez?** Sim — o modelo é treinado de novo a cada clique, com os dados mais recentes.
