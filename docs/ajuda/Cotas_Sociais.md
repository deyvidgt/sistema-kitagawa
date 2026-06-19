# ♿ Cotas Sociais

## O que é
Dashboard de conformidade com **cotas de PCD** (Lei 8.213/91) e **aprendiz** (Lei 10.097/00).

## Obrigatoriedade legal
### Cota PCD — Lei 8.213/91 (art. 93)
| Nº de empregados | Cota mínima PCD |
|-----------------|----------------|
| 100–200 | 2% |
| 201–500 | 3% |
| 501–1000 | 4% |
| Acima de 1000 | 5% |

### Cota Aprendiz — Lei 10.097/00
- Empresas com 7+ empregados: 5% a 15% das funções que exijam formação profissional

## Como usar
1. Acesse **Cotas Sociais**
2. Visualize o painel com headcount atual vs. exigido
3. Status: 🟢 Conforme / 🔴 Abaixo da cota

## Como registrar PCD no funcionário
**Funcionários → Editar → campo `PCD`** marque como Sim. Campo `Tipo de Cota` define se é `pcd` ou `aprendiz`.

## Penalidades por descumprimento
Infração trabalhista com multa por funcionário faltante (Art. 133 da Lei 8.213/91 + NR-01).

## Banco de dados
Colunas `pcd` e `tipo_cota` em `funcionarios` (migração 4.0).
