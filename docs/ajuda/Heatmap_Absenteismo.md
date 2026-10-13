# 🗺️ Heatmap de Absenteísmo

> **📌 Em resumo:** um **mapa de calor** que mostra **em que dias as faltas se concentram**: cada quadradinho é um dia da semana (segunda a domingo) numa semana do mês (1ª a 5ª); quanto mais escuro, mais faltas. Revela padrões como "segunda e sexta" ou "fim do mês", por setor.
>
> **Quem usa:** RH e gestores. **Onde fica:** menu **📉 Absenteísmo** → aba **🔥 Mapa de calor** (antes era uma tela separada).

<!-- print -->

---

## Passo a passo

1. Ajuste **Meses de histórico** (1 a 24; padrão 6).
2. Em **Filtrar setores**, escolha um ou mais setores (vazio = todos).
3. Leia o mapa: linhas = **dia da semana**, colunas = **semana do mês**; passe o mouse para ver o valor de cada célula.
4. Exporte os dados pelos botões de exportação, se quiser.

---

## Padrões comuns

| O que aparece | Possível causa |
|---|---|
| Segundas e sextas mais escuras | Emenda de fim de semana |
| Última semana do mês concentrada | Compromissos de fim de mês, pagamento |
| Tudo parecido | Causa geral (insatisfação, transporte, saúde) |
| Um setor muito diferente | Problema local (liderança, condições de trabalho) |

---

## De onde vêm os dados

Registros de ponto e escala: dia de trabalho previsto sem registro conta como falta. Folgas, férias e feriados não contam.

> Use junto com *📉 Absenteísmo* (taxa por pessoa) e *🤖 IA Avançada › Faltas & Atrasos* (padrões individuais).
