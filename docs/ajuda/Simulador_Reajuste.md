# 📊 Simulador de Reajuste

## O que é
Simula reajuste salarial em lote para todos os funcionários ou por setor, com preview do impacto na folha antes de confirmar.

## Como usar
1. Acesse **Simulador de Reajuste**
2. Escolha o escopo: **todos** ou **por setor**
3. Defina o percentual de reajuste (ex: 5,5%)
4. Visualize o preview com gráfico Plotly mostrando:
   - Custo atual vs. custo após reajuste
   - Impacto mensal e anual
   - Lista de funcionários com salário atual/novo
5. Confirme para aplicar

## Confirmação
O sistema pede confirmação antes de gravar. Os novos salários são salvos em `funcionarios.salario_base` e o evento é registrado em `historico_salarial`.

## Dica
Use junto com **Cargos e Salários** para verificar se os salários reajustados ficam dentro das faixas do plano de cargos.
