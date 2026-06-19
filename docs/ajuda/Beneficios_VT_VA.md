# 🎁 Benefícios VT/VA/VR

## O que é
Cadastro e cálculo de benefícios de Vale-Transporte, Vale-Alimentação e Vale-Refeição com desconto legal aplicado automaticamente.

## Regras legais
| Benefício | Desconto do funcionário | Base legal |
|-----------|------------------------|------------|
| VT | `min(salário × 6%, valor total VT)` | Lei 7.418/85 |
| VA/VR | Configurável por empresa | - |

## Como cadastrar um benefício
1. Acesse **Benefícios VT/VA**
2. Aba **Tipos de Benefícios** → **Novo Tipo**
3. Preencha: nome, tipo (VT/VA/VR), valor por dia, operadora
4. Salve

## Como vincular ao funcionário
1. Aba **Vincular Funcionário**
2. Selecione o funcionário e o tipo de benefício
3. Defina o % de desconto (VA/VR)
4. Salve

## Folha de benefícios
Aba **Folha do Mês** → selecione mês/ano → gera tabela com:
- Valor total pago pela empresa
- Desconto do funcionário
- Custo líquido empresa

## Fórmula VT
```
valor_total = valor_dia × dias_úteis_do_mês
desconto_func = min(salário × 0.06, valor_total)
custo_empresa = valor_total - desconto_func
```
