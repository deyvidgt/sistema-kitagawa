# 💬 Chatbot RH

## O que é
Assistente de RH com IA que responde perguntas sobre dados do sistema usando linguagem natural. Suporta até 7 ferramentas de consulta simultâneas.

## Ferramentas disponíveis
| Ferramenta | O que consulta |
|------------|----------------|
| `query_funcionarios` | Cadastro e salário |
| `query_ponto` | Registros de ponto por mês |
| `query_banco_horas` | Saldo de banco de horas |
| `query_ferias` | Férias agendadas e período aquisitivo |
| `query_alertas` | CNH/NR/EPI/férias vencidos |
| `query_holerite` | Folha mensal ou estimativa INSS/IRRF |
| `query_beneficios` | VT/VA/VR cadastrados |

## Como usar
1. Acesse **Chatbot RH** no menu
2. Digite sua pergunta em linguagem natural
3. O sistema consulta os dados e responde

## Exemplos de perguntas
- "Quem tem CNH vencendo nos próximos 30 dias?"
- "Qual o saldo de banco de horas do João?"
- "Mostre os funcionários com férias atrasadas"
- "Qual a folha estimada deste mês?"

## Tiers de IA
O chatbot tenta na ordem: **Claude API** → **Groq** → **resposta simples offline**. Configure `ANTHROPIC_API_KEY` em `.streamlit/secrets.toml` para respostas mais precisas.

## Acesso por perfil
`query_funcionarios` com salário requer nível de acesso **Administrador** ou **RH**.
