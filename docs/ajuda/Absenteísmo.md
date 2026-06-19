## Absenteísmo — Relatório de Faltas e Afastamentos

Painel dedicado ao acompanhamento de faltas, atrasos e afastamentos da equipe, com cálculo da taxa de absenteísmo e exportação de dados.

---

### Como Acessar

```
📉 Absenteísmo (menu lateral)
```

---

### Filtros Disponíveis

| Filtro | Opções |
|--------|--------|
| **Período** | Mês/Ano selecionável |
| **Colaborador** | Todos ou individual |
| **Tipo de ausência** | Falta, Atestado, Folga, Atraso |

---

### Indicadores Principais

| KPI | Cálculo | Meta recomendada |
|-----|---------|-----------------|
| **Taxa de Absenteísmo** | Dias ausentes ÷ dias úteis × 100 | ≤ 3% |
| **Total de faltas** | Dias sem registro em dia útil | — |
| **Total de atestados** | Dias cobertos por CID | — |
| **Média por colaborador** | Total de ausências ÷ nº de colaboradores | — |

> Uma taxa acima de **5%** indica necessidade de investigação e plano de ação.

---

### Tabela de Detalhamento

Exibe cada ausência com:
- Nome do colaborador
- Data da ausência
- Tipo (falta injustificada, atestado, folga legal, atraso)
- Justificativa (quando informada)
- CID (quando é atestado médico)

---

### Gráficos

| Gráfico | O que mostra |
|---------|-------------|
| **Linha mensal** | Evolução da taxa ao longo dos meses |
| **Barras por colaborador** | Ranking de faltas individuais |
| **Pizza por tipo** | Proporção de faltas × atestados × atrasos |
| **Heatmap semanal** | Dias da semana com mais ausências |

---

### Exportação

```
📉 Absenteísmo → \"📥 Exportar CSV\"\n→ Arquivo salvo em exports/ (executável) ou download direto (navegador)
```

O CSV contém todas as linhas do período filtrado, incluindo nome, data, tipo e CID.

---

### Relação com Outras Abas

- **🤖 IA Avançada → Faltas & Atrasos** — analisa padrões comportamentais e prevê faltas futuras com IA
- **🤖 IA Avançada → Absenteísmo por CID** — cruza atestados com diagnósticos para identificar doenças recorrentes
- **🚨 Alertas** — colaboradores com alta taxa de faltas geram alertas automáticos
- **💰 Pagamentos e Trabalhistas** — faltas injustificadas são descontadas automaticamente no holerite

---

### Perguntas Frequentes

**Por que um dia de atestado aparece como ausência?**  
Atestados são registrados separadamente dos pontos normais. O relatório agrupa todos os tipos de ausência para facilitar a análise, mas distingue atestado de falta injustificada na coluna "Tipo".

**A taxa calculada está diferente do que esperava.**  
Verifique se feriados e folgas programadas estão cadastrados — esses dias não entram no denominador (dias úteis esperados).
