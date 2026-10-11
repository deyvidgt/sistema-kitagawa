# 🛡️ Provisões Automáticas

> **📌 Em resumo:** calcula, para cada funcionário ativo e no total, **quanto a empresa já deve** em 13º proporcional, férias proporcionais (com 1/3), FGTS acumulado, multa de 40% do FGTS e aviso prévio — ou seja, o **"passivo trabalhista" a provisionar** numa data de referência. Filtra por setor e exporta.
>
> **Quem usa:** financeiro, contabilidade e direção. **Onde fica:** menu **🛡️ Provisões Automáticas**.

<!-- print -->

---

## Passo a passo

1. Escolha a **Data de referência** (normalmente o último dia do mês) e, se quiser, **Filtrar setor**.
2. Leia os quadros: **👥 Funcionários**, **🎄 13º Provisionado**, **🌴 Férias Provisionadas**, **🏦 FGTS Acumulado** e **⚠️ Total Provisão**.
3. Veja a tabela por funcionário e os gráficos; exporte pelos botões de exportação.

---

## Como cada valor é calculado

| Verba | Cálculo usado |
|---|---|
| 13º proporcional | Salário × meses do ano ÷ 12 |
| Férias proporcionais | Salário × meses do período aquisitivo ÷ 12 × (1 + 1/3) |
| FGTS acumulado | 8% × salário × meses trabalhados |
| Multa do FGTS | 40% do FGTS acumulado |
| Aviso prévio | 1 salário |

> É uma **estimativa** pelo salário base atual. O FGTS real (com extras e reajustes) está no extrato da Caixa; o aviso prévio real cresce 3 dias por ano de casa (até 90 dias).

---

## Diferença para "Provisões da Equipe"

*💰 Pagamentos e Trabalhistas › 📊 Provisões da Equipe* mostra a **reserva mensal** (o que separar todo mês, com encargos patronais e Excel contábil). Aqui é o **saldo acumulado** até a data escolhida.
