# 📦 9-Box Matrix

## O que é
Matriz de talentos que posiciona cada funcionário em 9 quadrantes cruzando **potencial** (eixo Y) com **desempenho** (eixo X).

## Os 9 quadrantes
| Potencial ↕ \ Desempenho → | Baixo | Médio | Alto |
|---------------------------|-------|-------|------|
| **Alto** | Enigma | Diamante Bruto | Estrela |
| **Médio** | Dilema | Funcionário Chave | Alto Performer |
| **Baixo** | Abaixo Esperado | Em Desenvolvimento | Sólido |

## Como registrar notas
1. Acesse **9-Box Matrix**
2. Selecione o funcionário
3. Informe nota de **potencial** (1–5) e **desempenho** (1–5)
4. Salve — gráfico atualiza automaticamente

## Visualização
Scatter plot Plotly com 9 regiões coloridas. Passe o mouse sobre um ponto para ver o nome e notas.

## Banco de dados
Tabela `nine_box_potencial` (migração 4.0): UNIQUE por funcionário, notas 1–5.

## Integração
Cruce com **Avaliação 360°** para embasar as notas de desempenho. Use resultado para priorizar **PDI** e **Planejamento de Sucessão**.
