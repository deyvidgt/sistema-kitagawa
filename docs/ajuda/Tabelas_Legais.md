# 📋 Tabelas Legais

> **📌 Em resumo:** é onde ficam as **tabelas oficiais** que o sistema usa em todos os cálculos — **INSS**, **IRRF**, **salário mínimo**, FGTS, aviso prévio e férias. Quando o governo muda uma tabela, você atualiza aqui (sem programador) e o holerite, o 13º, as férias e a rescisão passam a usar o valor novo.
>
> **Quem usa:** RH / contabilidade (no começo do ano ou quando sair tabela nova). **Onde fica:** menu **📋 Tabelas Legais**.

<!-- print -->

---

## Como atualizar (passo a passo)

1. Abra **📋 Tabelas Legais** e escolha a aba: **📊 INSS**, **📊 IRRF** ou **📋 Outros**.
2. Edite os valores na tabela (teto da faixa, alíquota, dedução…).
3. Clique em **💾 Salvar Alterações**. Aparece *"✅ Tabelas atualizadas com sucesso!"*. Os cálculos passam a usar os valores novos na hora, e eles ficam gravados no banco (não se perdem quando o servidor reinicia).
4. Para conferir o arquivo completo, **👀 Visualizar JSON atual**.

> ⚠️ Confira os números na publicação oficial antes de salvar — um valor errado aqui muda **todos** os cálculos.

---

## Valores em uso (2026)

### INSS do empregado — progressivo (Portaria Interministerial MPS/MF nº 13/2026)
| Faixa de salário | Alíquota | Desconto máximo na faixa |
|---|---|---|
| Até R$ 1.621,00 | 7,5% | R$ 121,57 |
| R$ 1.621,01 a R$ 2.902,84 | 9% | R$ 115,37 |
| R$ 2.902,85 a R$ 4.354,27 | 12% | R$ 174,17 |
| R$ 4.354,28 a R$ 8.475,55 | 14% | R$ 576,98 |
| **Teto** R$ 8.475,55 | — | **contribuição máxima R$ 988,09** |

Cada parte do salário paga a alíquota da sua faixa (cálculo progressivo).

### IRRF mensal — tabela base (Lei 15.191/2025)

<!-- print: Tabelas_Legais_IRRF | 📊 IRRF -->
| Base de cálculo | Alíquota | Parcela a deduzir |
|---|---|---|
| Até R$ 2.428,80 | isento | — |
| R$ 2.428,81 a R$ 2.826,65 | 7,5% | R$ 182,16 |
| R$ 2.826,66 a R$ 3.751,05 | 15% | R$ 394,16 |
| R$ 3.751,06 a R$ 4.664,68 | 22,5% | R$ 675,49 |
| Acima de R$ 4.664,68 | 27,5% | R$ 908,73 |

Antes de aplicar a tabela, desconta-se o **INSS** e **R$ 189,59 por dependente**.

### Redutor do IRRF (Lei 15.270/2025, desde 01/01/2026)
| Renda bruta mensal | Efeito |
|---|---|
| Até R$ 5.000,00 | **Isento** (redutor zera o imposto; máx. R$ 312,89) |
| R$ 5.000,01 a R$ 7.350,00 | Redutor parcial: R$ 978,62 − 0,133145 × renda |
| Acima de R$ 7.350,00 | Sem redutor |

### Outros

<!-- print: Tabelas_Legais_Outros | 📋 Outros -->
| Item | Valor |
|---|---|
| Salário mínimo (Decreto 12.302/2025) | **R$ 1.621,00** |
| FGTS | 8% (encargo da empresa) |
| Aviso prévio | 30 dias + 3 por ano trabalhado, até 90 dias (Lei 12.506/2011) |
| Férias | 2,5 dias por mês trabalhado; adicional de 1/3 |

---

## Regras fixas da CLT (referência)

| Item | Regra |
|---|---|
| Hora extra em dia normal | +50% |
| Hora extra em domingo/feriado | +100% |
| Adicional noturno | Rural (padrão): 21h–5h na lavoura ou 20h–4h na pecuária, +25%; urbano: 22h–5h, +20% — escolha em *⚙️ Configurações → ⚖️ Legais* |
| Periculosidade | 30% do **salário base** |
| Insalubridade | 10% / 20% / 40% do **salário mínimo** |
| Desconto de VT | até 6% do salário (Lei 7.418/85) |
| 13º proporcional | 1/12 por mês com 15 dias ou mais trabalhados |

Para fórmulas com exemplos, veja *🧮 Regras de Cálculo* e *📋 Tabelas INSS e IRRF*.
