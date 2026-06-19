# 🏆 Cargos e Salários

## O que é
Plano de cargos com faixas salariais (mín/méd/máx) e cálculo de **compa-ratio** para posicionar cada funcionário na faixa.

## Compa-ratio
```
compa-ratio = (salário_atual / salário_médio_da_faixa) × 100
```
- **< 80%** → abaixo da faixa (risco de perda)
- **80–120%** → dentro da faixa
- **> 120%** → acima da faixa (reavaliação necessária)

## Como cadastrar um cargo
1. Acesse **Cargos e Salários**
2. Clique em **Novo Cargo**
3. Preencha: nome do cargo, CBO, faixa mín/méd/máx
4. Salve

## Visualizar posicionamento
Na tabela de funcionários, coluna **Compa-ratio** mostra onde cada um está na faixa. Cores: 🔴 abaixo · 🟢 dentro · 🟡 acima.

## Banco de dados
Tabela `plano_cargos` (migração 4.0): `cargo UNIQUE`, `faixa_min`, `faixa_med`, `faixa_max`, `cbo`.

## Integração
- **Simulador de Reajuste** usa faixas para validar impacto
- **9-Box Matrix** pode cruzar compa-ratio com desempenho
