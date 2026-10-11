# 📋 Tabelas INSS e IRRF — 2026

> **📌 Em resumo:** página de **consulta** com as tabelas de 2026 que o sistema usa para descontar **INSS** e **Imposto de Renda** no holerite, nas férias, no 13º e na rescisão — com exemplos já calculados pelo próprio sistema. Para **alterar** os valores, use a tela **📋 Tabelas Legais**.
>
> **Quem usa:** RH, financeiro e contabilidade, para conferir um desconto. **Onde fica:** só aqui na Ajuda (não é uma tela do menu).

---

## INSS do empregado (progressivo)
*Portaria Interministerial MPS/MF nº 13/2026*

| Faixa de salário | Alíquota |
|---|---|
| Até R$ 1.621,00 | 7,5% |
| R$ 1.621,01 a R$ 2.902,84 | 9% |
| R$ 2.902,85 a R$ 4.354,27 | 12% |
| R$ 4.354,28 a R$ 8.475,55 | 14% |
| Acima de R$ 8.475,55 | desconto fixo no teto: **R$ 988,09** |

Cada pedaço do salário paga a alíquota da **sua** faixa e os pedaços são somados.

**Exemplo — salário de R$ 3.000,00** (chega à 3ª faixa):

```
1ª faixa: R$ 1.621,00 × 7,5%                    = R$ 121,58
2ª faixa: (R$ 2.902,84 − R$ 1.621,00) × 9%       = R$ 115,37
3ª faixa: (R$ 3.000,00 − R$ 2.902,84) × 12%      = R$  11,66
─────────────────────────────────────────────────────────────
INSS                                               R$ 248,60
```

---

## IRRF mensal
*Tabela base: Lei 15.191/2025*

**Base de cálculo** = salário bruto − INSS − R$ 189,59 por dependente − outras deduções legais (ex.: pensão alimentícia).

| Base de cálculo | Alíquota | Parcela a deduzir |
|---|---|---|
| Até R$ 2.428,80 | isento | — |
| R$ 2.428,81 a R$ 2.826,65 | 7,5% | R$ 182,16 |
| R$ 2.826,66 a R$ 3.751,05 | 15% | R$ 394,16 |
| R$ 3.751,06 a R$ 4.664,68 | 22,5% | R$ 675,49 |
| Acima de R$ 4.664,68 | 27,5% | R$ 908,73 |

**IRRF pela tabela** = base × alíquota − parcela a deduzir.

### Redutor da Lei 15.270/2025 (desde 01/01/2026)

Depois da tabela, o sistema aplica um **redutor** calculado sobre o **salário bruto** (antes dos descontos):

| Salário bruto do mês | Efeito |
|---|---|
| Até R$ 5.000,00 | **não paga IR** (o redutor zera o imposto) |
| R$ 5.000,01 a R$ 7.350,00 | redutor = R$ 978,62 − 0,133145 × salário bruto |
| Acima de R$ 7.350,00 | sem redutor |

O redutor nunca passa do imposto calculado (não gera devolução).

### Exemplos (sem dependentes, calculados pelo sistema)

| Salário bruto | INSS | Base de cálculo | IR pela tabela | Redutor | **IR descontado** |
|---|---|---|---|---|---|
| R$ 3.000 | R$ 248,60 | R$ 2.751,40 | R$ 24,19 | R$ 24,19 | **R$ 0,00** |
| R$ 5.000 | R$ 501,51 | R$ 4.498,49 | R$ 336,67 | R$ 336,67 | **R$ 0,00** |
| R$ 6.000 | R$ 641,51 | R$ 5.358,49 | R$ 564,85 | R$ 179,75 | **R$ 385,10** |
| R$ 7.000 | R$ 781,51 | R$ 6.218,49 | R$ 801,35 | R$ 46,60 | **R$ 754,75** |
| R$ 8.000 | R$ 921,51 | R$ 7.078,49 | R$ 1.037,85 | — | **R$ 1.037,85** |

---

## Outras referências de 2026

| Item | Valor |
|---|---|
| Salário mínimo (Decreto 12.302/2025) | R$ 1.621,00 (hora: R$ 7,37 em 220 h) |
| Teto do salário de contribuição do INSS | R$ 8.475,55 |
| Dedução por dependente no IRRF | R$ 189,59 |
| FGTS mensal (pago pela empresa, não descontado) | 8% da remuneração |
| Multa do FGTS — dispensa sem justa causa | 40% do saldo |
| Multa do FGTS — acordo (art. 484-A da CLT) ou culpa recíproca | 20% do saldo |

> ℹ️ O salário-família não é calculado pelo sistema — o cadastro guarda apenas a quantidade de dependentes para ele.

---

## ❓ Perguntas frequentes

**O desconto do holerite deu diferente desta tabela.**
Confira se o salário bruto do mês inclui horas extras, adicional noturno ou faltas — o INSS e o IR são calculados sobre o **total** do mês, não só sobre o salário-base. Confira também o número de dependentes no cadastro.

**Saiu tabela nova. Onde atualizo?**
Em **📋 Tabelas Legais** (INSS, IRRF e outros) ou em **⚙️ Configurações → ⚖️ Legais** (INSS e salário mínimo, com busca automática pelo INPC).
