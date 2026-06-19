# 🎯 Risco de Turnover

## O que é
Pontuação de risco de saída (0–100) para cada funcionário ativo, calculada a partir de 6 indicadores sem depender de API externa.

## Score e níveis
| Score | Nível | Ação recomendada |
|-------|-------|-----------------|
| 0–30 | Baixo | Monitoramento normal |
| 31–50 | Médio | Conversa de feedback |
| 51–75 | Alto | Ação de retenção |
| 76–100 | Crítico | Intervenção imediata |

## Features usadas no modelo
1. Tempo desde última promoção (histórico salarial)
2. Taxa de faltas/atestados nos últimos 90 dias
3. Saldo negativo de banco de horas
4. Ausência de treinamentos NR no último ano
5. Tempo de empresa < 1 ano (perfil de risco maior)
6. Cargo sem faixa salarial definida no plano de cargos

## Como usar
1. Acesse **Risco de Turnover**
2. Visualize o ranking de funcionários por score
3. Funcionários com score ≥ 50 aparecem automaticamente em **Retenção Proativa**

## Limitações
Modelo baseado em regras ponderadas — não usa ML externo. Scores são indicativos; complemente com avaliação humana.
