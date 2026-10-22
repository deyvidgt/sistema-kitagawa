# 🤖 IA Avançada — Analytics & Inteligência Artificial

> **📌 Em resumo:** análises que **olham para a frente** a partir do histórico de ponto, atestados, ocorrências e banco de horas: **padrões de faltas e atrasos** (e previsão de quem vai faltar), **risco de turnover** (quem pode pedir demissão), **sazonalidade** (safra × entressafra), **absenteísmo por CID** e a **🤖 Previsão ML**. Gráficos e tabelas funcionam sempre; os textos de análise escritos pela IA precisam de uma chave de IA configurada.
>
> **Quem usa:** RH e direção. **Onde fica:** menu **🤖 IA Avançada**.

<!-- print -->

| Aba | Para que serve |
|---|---|
| 📊 **Faltas & Atrasos** | Padrões de atraso e falta; previsão de faltas com IA |
| 📉 **Risco de Turnover** | Probabilidade de desligamento por funcionário |
| 📅 **Sazonalidade** | Como horas e ausências variam ao longo do ano |
| 🩺 **Absenteísmo por CID** | Doenças que mais afastam; análise de saúde ocupacional |
| 🤖 **Previsão ML** | Probabilidade de falta nos próximos dias (veja a seção própria) |

> **Para os textos da IA:** é preciso a chave `GROQ_API_KEY` (gratuita) ou `ANTHROPIC_API_KEY` (Claude) nos *Secrets* do sistema — veja o status em **⚙️ Configurações › aba 🤖 IA**. Sem chave, só o texto analítico fica indisponível.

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

<!-- print: IA_Avançada_Risco_de_Turnover | 📉 Risco de Turnover -->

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

<!-- print: IA_Avançada_Sazonalidade | 📅 Sazonalidade -->

Analisa o histórico de horas por mês/ano e correlaciona com os **períodos operacionais** (safra, entressafra, manutenção) cadastrados em **🌾 Período Operacional**.

**O que é gerado:**
- Heatmap de intensidade de trabalho por mês e ano
- Projeção para o próximo mês: horas extras esperadas, necessidade de pessoal adicional
- Recomendação do melhor período para férias e manutenção preventiva
- Análise textual da IA com contexto do negócio agrícola

---

### 🩺 Aba 4 — Absenteísmo por CID

<!-- print: IA_Avançada_Absenteismo_por_CID | 🩺 Absenteísmo por CID -->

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

Funcionários com **probabilidade de falta acima de 70%** na *🤖 Previsão ML* entram na **🚨 Central de Alertas**. As demais análises ficam só nesta tela.

---

### Configurar a Chave de API

As chaves ficam nos **Secrets** do sistema (no Streamlit Cloud: *Settings › Secrets*; no computador: `.streamlit/secrets.toml`) — normalmente feito pelo suporte:
```toml
GROQ_API_KEY = "gsk_..."          # gratuita: console.groq.com
ANTHROPIC_API_KEY = "sk-ant-..."  # opcional
```
Em **⚙️ Configurações › aba 🤖 IA** você vê se cada chave está configurada (🟢/⚪) e pode **▶️ Testar Groq agora**.

A mesma chave é usada pelo **💬 Chatbot RH** (autoatendimento dos funcionários).

---

### Perguntas Frequentes

**Que dados vão para a IA?**  
Só o resumo necessário para o texto da análise é enviado ao serviço de IA escolhido (Groq ou Anthropic), no momento em que você clica para gerar. Gráficos e tabelas são calculados no próprio sistema.

**Funciona sem internet?**  
Gráficos, tabelas e a Previsão ML, sim. O texto analítico da IA precisa de conexão.

**Com quantos meses de histórico a previsão é confiável?**  
Recomendamos mínimo de 3 meses. Com 6+ meses o modelo de turnover e sazonalidade tem precisão muito maior.

---

### As outras abas da tela

**🤖 Previsão ML**

<!-- print: IA_Avançada_Previsao_ML | 🤖 Previsão ML -->
