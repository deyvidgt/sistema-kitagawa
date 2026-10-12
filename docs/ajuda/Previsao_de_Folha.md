# 📈 Previsão de Folha

> **📌 Em resumo:** projeta o **custo da folha dos próximos 1 a 6 meses** com um modelo de aprendizado de máquina (regressão Ridge) que considera tendência, sazonalidade do ano e tamanho da equipe. Mostra o valor previsto mês a mês, um **cenário otimista e um pessimista** (±7%) e o total do período. Serve para **planejar orçamento**, não como valor exato.
>
> **Quem usa:** financeiro e direção. **Onde fica:** menu **📈 Previsão de Folha**.

<!-- print -->

---

## Passo a passo

1. Abra **📈 Previsão de Folha**.
2. Ajuste o **Horizonte de previsão (meses)** — de 1 a 6 (padrão: 3).
3. Leia os quadros: **📅 Próximo mês**, **📈 Tendência** (% de variação prevista) e **💰 Total previsto** no período.
4. Veja o gráfico: o histórico, a linha da previsão e a faixa entre o cenário otimista e o pessimista.
5. Na tabela: **Competência**, **Previsão (R$)**, **Cenário Otimista**, **Cenário Pessimista** e a fonte do dado.

---

## De onde vêm os dados

O modelo aprende com o histórico mês a mês de **folha bruta** e **número de funcionários**.

> ℹ️ Hoje o histórico é **estimado** a partir do cadastro: para cada mês, funcionários admitidos até ali × salário médio × **1,30** (30% de encargos). A tela avisa isso com *"Sem histórico de folha fechada…"*. Por isso a previsão acompanha bem **admissões e salários**, mas não horas extras ou faltas.

O que o modelo considera:
- a **tendência** ao longo do tempo;
- a **sazonalidade** (época do ano — safra, entressafra);
- o **headcount** e a variação dele;
- a folha dos **dois meses anteriores**.

---

## Como usar bem

- Use o **cenário pessimista** para reservar caixa e o **otimista** como meta.
- Quanto mais meses de histórico, mais estável a previsão.
- Para o custo real já realizado, veja *📊 Comparativo de Folha* e *💰 Folha Mensal*.

---

## Perguntas comuns

**A previsão deu zero.** Não há funcionários com salário e data de admissão no cadastro.

**Por que não bate com a folha paga?** É uma estimativa estatística com encargos fixos de 30%; a folha real tem extras, faltas e adicionais.
