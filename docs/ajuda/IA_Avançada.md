## IA Avançada — Analytics & Inteligência Artificial

Módulo unificado de análise preditiva com **quatro painéis integrados**, combinando modelos estatísticos e linguagem natural via Claude (Anthropic).

> **Requisito para análise textual:** chave `ANTHROPIC_API_KEY` em `⚙️ Configurações → IA`.  
> Sem a chave, gráficos e tabelas funcionam normalmente — apenas o texto analítico da IA fica indisponível.

---

### 📊 Aba 1 — Faltas & Atrasos

Detecta padrões comportamentais no histórico de ponto e prevê faltas.

```
🤖 IA Avançada → aba "📊 Faltas & Atrasos"

Configurações:
  Meses de histórico:  2 a 12 meses
  Limiar de atraso:    horas normais abaixo do qual o dia é "atraso"

Painéis:
  • KPIs: total de colaboradores, dias, faltas e atrasos
  • Atrasos por dia da semana (gráfico de barras)
  • Atrasos por turno (gráfico de pizza)
  • Colaboradores com padrão confirmado (≥3x no mesmo dia)
  • Ranking de taxa de falta histórica — Top 10
  • Botão "🤖 Gerar Previsão com IA" — análise e recomendações preventivas
```

---

### 📉 Aba 2 — Risco de Turnover

Calcula um **score de 0 a 100** para cada colaborador com base em múltiplos indicadores:

| Indicador | Peso |
|-----------|------|
| Taxa de faltas | Alto |
| Tendência crescente de atrasos | Médio |
| Número de atestados médicos | Médio |
| Saldo negativo no banco de horas | Médio |
| Ocorrências disciplinares | Médio |
| Meses sem férias (> 12 = alerta legal) | Baixo |

| Score | Nível | Ação recomendada |
|-------|-------|-----------------|
| 0–29  | 🟢 Baixo | Monitoramento normal |
| 30–59 | 🟡 Médio | Conversa de alinhamento |
| 60–100 | 🔴 Alto | Intervenção imediata |

**Relatório gerado pela IA:**
- Diagnóstico geral do grupo
- Top 3 casos urgentes com hipótese de causa raiz
- Plano de ação 30 / 60 / 90 dias com ações específicas por colaborador

---

### 📅 Aba 3 — Sazonalidade

Analisa o histórico de horas por mês/ano e correlaciona com os **períodos operacionais** (safra, entressafra, manutenção) cadastrados em **🌾 Período Operacional**.

**O que é gerado:**
- Heatmap de intensidade de trabalho por mês e ano
- Projeção para o próximo mês: horas extras esperadas, necessidade de pessoal adicional
- Recomendação do melhor período para férias e manutenção preventiva
- Análise textual da IA com contexto do negócio agrícola

---

### 🩺 Aba 4 — Absenteísmo por CID

Cruza atestados médicos com códigos **CID-10** para gestão de saúde ocupacional:

**O que o módulo detecta:**
- Doenças mais frequentes por grupo (respiratório, musculoesquelético, mental...)
- Dias perdidos por CID e por colaborador (Top 10 em dias de afastamento)
- Padrão por dia da semana — alerta quando há concentração em sextas/segundas (suspeita de presenteísmo ou oportunismo)
- Colaboradores com reincidência no mesmo CID ≥ 3 vezes

**Cruzamento com PCMSO:**
O módulo identifica automaticamente quando um CID recorrente é relacionado a riscos ocupacionais do PGRTR (ex: doenças osteomusculares em operadores de colheitadeira).

**Relatório da IA:**
- Hipóteses de causa (ocupacional vs pessoal)
- Recomendações para o médico do trabalho
- Sugestão de exames complementares

---

### Integração com Alertas

Os modelos de IA são consultados automaticamente na abertura do sistema. Quando detectam risco elevado, disparam alertas na **🏠 Página Inicial**:

| Evento | Tipo de alerta |
|--------|---------------|
| Colaborador com score de turnover > 70 | 🔴 Crítico |
| Padrão de falta confirmado (≥3x dia da semana) | 🟠 Alto |
| CID recorrente possivelmente ocupacional | 🟡 Médio |

---

### Configurar a Chave de API

```
⚙️ Configurações → seção "🤖 IA / Anthropic"
  Cole a chave ANTHROPIC_API_KEY → Salvar
```

Ou edite `.streamlit/secrets.toml`:
```toml
ANTHROPIC_API_KEY = "sk-ant-..."
```

A mesma chave é usada pelo **💬 Chatbot RH** (autoatendimento dos funcionários).

---

### Perguntas Frequentes

**A IA tem acesso a dados de outros clientes?**  
Não. Cada análise usa apenas os dados do banco local da Fazenda. Nada é armazenado pela Anthropic além da janela da conversa.

**Funciona sem internet?**  
Gráficos e tabelas funcionam completamente offline. O texto analítico da IA requer conexão com a API da Anthropic.

**Com quantos meses de histórico a previsão é confiável?**  
Recomendamos mínimo de 3 meses. Com 6+ meses o modelo de turnover e sazonalidade tem precisão muito maior.
