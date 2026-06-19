## Previsão ML — Previsão de Faltas com Machine Learning

Módulo de inteligência artificial local que utiliza um modelo **RandomForest** treinado com o histórico de registros do próprio banco de dados para prever a probabilidade de faltas nos próximos dias — sem dependência de API externa.

---

### Como Acessar

```
🤖 IA Avançada → sub-aba "🤖 Previsão ML"
```

---

### Como Funciona

O modelo é treinado automaticamente com os dados históricos do banco ao acessar a aba. Ele aprende padrões como:

| Feature (variável) | O que representa |
|--------------------|-----------------|
| Dia da semana | Segunda a domingo (0–6) |
| Mês | Sazonalidade mensal |
| Semana do mês | 1ª, 2ª, 3ª ou 4ª semana |
| Tipo de escala | 5x2, 6x1, 12x36, 24x48 etc. |
| Média de faltas (últimos 30 dias) | Tendência recente do colaborador |
| Média histórica no mesmo dia da semana | Padrão comportamental por dia |
| Saldo de banco de horas | Acúmulo que pode indicar folga futura |
| Total de atestados (últimos 90 dias) | Histórico de saúde recente |
| Total de ocorrências | Perfil disciplinar |

---

### Interpretando os Resultados

| Probabilidade | Interpretação | Ação sugerida |
|---------------|--------------|---------------|
| 0% – 20% | Baixo risco | Nenhuma ação necessária |
| 21% – 50% | Risco moderado | Monitorar — verificar contexto |
| 51% – 75% | Alto risco | Planejar cobertura preventiva |
| 76% – 100% | Risco muito alto | Acionar substituto ou reserva |

> O modelo indica **probabilidade**, não certeza. Use como ferramenta de apoio ao planejamento, não como decisão final.

---

### Período de Previsão

- Por padrão, o sistema prevê os **próximos 7 dias**.
- É possível ajustar para até **30 dias** no seletor de período.
- Quanto mais curto o período, mais precisa a previsão.

---

### Requisitos para Treinamento

O modelo precisa de um histórico mínimo para funcionar:
- **≥ 30 dias** de registros de ponto no banco
- Pelo menos **1 falta registrada** no período histórico

Se o banco tiver poucos dados, o sistema exibe um aviso e usa uma estimativa baseada em médias simples.

---

### Gráficos Disponíveis

| Gráfico | Descrição |
|---------|-----------|
| **Heatmap de risco** | Mapa de calor: colaboradores × dias previstos |
| **Barras por colaborador** | Probabilidade média de falta por pessoa |
| **Linha temporal** | Evolução do risco ao longo do período previsto |
| **Importância das features** | Quais variáveis mais influenciam o modelo |

---

### Exportação

```
🤖 Previsão ML → "📥 Exportar Previsão CSV"
→ Tabela com colaborador, data, probabilidade prevista
```

---

### Relação com Outras Abas

- **📉 Absenteísmo** — histórico real de faltas que alimenta o modelo
- **🤖 IA Avançada → Faltas & Atrasos** — análise descritiva do passado
- **📋 Escala** — use as previsões para planejar substituições na escala
- **🤖 IA Avançada → Turnover** — previsão de desligamentos (módulo separado)

---

### Perguntas Frequentes

**O modelo usa dados de outros clientes para aprender?**  
Não. O treinamento usa exclusivamente os dados do banco local da sua empresa. Nenhuma informação é enviada para servidores externos.

**Com que frequência o modelo é retreinado?**  
A cada vez que a aba é acessada, o modelo é retreinado com os dados mais recentes. Isso garante que novas contratações e mudanças de padrão sejam incorporadas rapidamente.

**Por que a previsão mudou muito de um dia para o outro?**  
O modelo é sensível a eventos recentes. Uma semana com muitas faltas pode elevar temporariamente as probabilidades previstas. Isso é esperado e reflete a realidade dos dados.

**O modelo funciona offline?**  
Sim. Todo o processamento é feito localmente com **scikit-learn**. Não há dependência de internet ou serviços externos.
