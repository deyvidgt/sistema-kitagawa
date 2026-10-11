# 💬 Chatbot RH

> **📌 Em resumo:** um **assistente que responde perguntas em português** sobre os dados do sistema — banco de horas, férias, escala, ponto, holerite, benefícios, vencimentos de CNH/NR/EPI, ocorrências… Escolha de qual funcionário quer falar e pergunte como perguntaria a uma pessoa. Também traz a **análise de atestados por CID** (sem identificar ninguém).
>
> **Quem usa:** RH e gestores. **Onde fica:** menu **💬 Chatbot RH**.

<!-- print -->

---

## Passo a passo

1. Em **Consultar funcionário**, escolha a pessoa (aparece *"Consultando dados de: …"*).
2. Digite a pergunta na caixa de conversa (ex.: *"Qual o saldo de banco de horas?"*) e tecle Enter.
3. Continue a conversa — o assistente lembra das perguntas anteriores.
4. **🗑️ Limpar conversa** começa do zero.

Veja ideias em **💡 Exemplos de perguntas**:
- "Qual meu saldo de banco de horas?" · "Tenho férias agendadas?"
- "Como está minha escala esta semana?" · "Quantas horas registrei esse mês?"
- "Quais CIDs são mais frequentes nos atestados?" · "Qual equipe tem mais dias de afastamento?"

---

## O que ele consegue consultar

| Assunto | Exemplos |
|---|---|
| Cadastro | função, admissão, salário (só para gestor) |
| Ponto | horas do mês, extras |
| Banco de horas | saldo e lançamentos |
| Férias | agendadas e período aquisitivo |
| Holerite | folha do mês ou estimativa de INSS/IRRF |
| Benefícios | VT, VA, VR |
| Alertas | CNH, NR, EPI, férias vencidos |
| Ocorrências e EPI | registros do funcionário |

## 📊 Análise de CID por setor e período

Abra a caixa, escolha **Equipe** e **Período** e clique em **🔍 Analisar**: abas **🏆 Ranking de CIDs**, **📍 Por equipe** e **📈 Tendência mensal**. Os dados são **agregados**, sem nome de funcionário. **💬 Perguntar ao assistente sobre esses dados** leva a análise para a conversa.

---

## Como ele responde

1. **Groq** (gratuito, rápido) — aparece *"Respondido via Groq"*;
2. se não houver Groq: **Claude** (Anthropic), com consulta direta às tabelas;
3. sem nenhuma chave de IA: **respostas por regras**, mais simples.

As chaves (`GROQ_API_KEY` e/ou `ANTHROPIC_API_KEY`) ficam nos *Secrets* do sistema (feito pelo suporte); o status aparece em **⚙️ Configurações › aba 🤖 IA**.

> 🔒 **Salário** só aparece para usuários **gestor/administrador**. As respostas usam apenas os dados deste sistema; confira números importantes na tela de origem antes de decidir.
