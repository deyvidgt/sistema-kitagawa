# ⭐ Avaliação 360°

## O que é
Sistema de avaliação de desempenho em ciclos configuráveis com avaliação do gestor, auto-avaliação e pares.

## Ciclo de avaliação
1. **Configurar ciclo** — nome, período, perguntas (escala 1–5 ou texto)
2. **Abrir avaliações** — convidar avaliadores por funcionário
3. **Responder** — cada avaliador preenche o formulário
4. **Encerrar** — gera relatório com radar chart Plotly

## Tipos de avaliador
| Tipo | Quem avalia |
|------|------------|
| `gestor` | Gestor direto avalia subordinado |
| `auto` | Funcionário se autoavalia |
| `par` | Colega do mesmo nível |

## Como usar
1. **Avaliação 360°** → aba **Ciclos** → **Novo Ciclo**
2. Configure perguntas e período
3. Aba **Avaliações Pendentes** para responder
4. Aba **Resultados** → radar chart comparativo por avaliador

## Banco de dados
- `avaliacao_ciclos` — ciclos com perguntas JSON
- `avaliacao_respostas` — UNIQUE (ciclo_id, avaliado, avaliador)

## Integração
Resultados exportáveis para usar em **PDI** e **9-Box Matrix**.
