## Compliance SST — Dashboard de Segurança e Saúde no Trabalho

Painel consolidado de conformidade com as Normas Regulamentadoras (NRs) aplicáveis à empresa.

---

### O que é o Dashboard SST

O Compliance SST reúne em uma única tela os principais indicadores de conformidade legal em Saúde e Segurança do Trabalho, permitindo identificar rapidamente pendências que geram risco de autuação.

---

### Indicadores Monitorados

| Indicador | Base Legal | Alerta (dias) |
|-----------|-----------|--------------|
| **ASOs vencidos** | NR-7 / PCMSO | 30d aviso / 0d crítico |
| **EPIs com CA vencido** | NR-6 | 30d aviso / 0d crítico |
| **Treinamentos NR vencidos** | NR-1 / NRs específicas | 30d aviso / 0d crítico |
| **CNH vencida** | CTB art. 148 | 30d aviso / 0d crítico |
| **PCMSO sem revisão anual** | NR-7 | 90d aviso |
| **PPRA/PGR sem revisão anual** | NR-9 / NR-1 | 90d aviso |
| **Cotas PCD não atingidas** | Lei 8.213/91 | Alerta permanente |

---

### Navegar no Dashboard

```
🛡️ Compliance SST → aba "📊 Visão Geral"

  Cartões de status:
    ✅ Verde  — Conformidade acima de 90%
    🟡 Amarelo — Conformidade entre 70% e 89%
    🔴 Vermelho — Conformidade abaixo de 70% ou item crítico

  → Clique em cada cartão para ver a lista detalhada de pendências
```

---

### Relatório de Conformidade

```
🛡️ Compliance SST → aba "📋 Relatório"

  Selecione o período de referência
  → Exportar PDF executivo (para diretoria ou auditorias)
  → Exportar Excel com todos os itens pendentes e responsáveis
```

---

### Histórico de Conformidade

O sistema mantém snapshots mensais do % de conformidade por indicador, permitindo visualizar a evolução ao longo do tempo.

```
🛡️ Compliance SST → aba "📈 Evolução"

  Gráfico de linha: % conformidade por mês
  Filtro: por indicador (ASO / EPI / NR / CNH...)
```

---

### Plano de Ação

Quando um indicador está em alerta:

1. Acesse o módulo correspondente (ex: **📅 Agenda de Exames** para ASOs vencidos)
2. Agende ou registre a ação corretiva
3. O dashboard atualiza automaticamente no próximo acesso (TTL de cache: 5 min)

---

### Integração com Alertas

Os alertas críticos de SST aparecem também no **📊 Dashboard → 🚨 Alertas** e na **🏠 Página Inicial** sem necessidade de abrir o Compliance SST.

---

### Normas Cobertas

NR-1 · NR-6 · NR-7 · NR-9 · NR-12 · NR-15 · NR-17 · NR-31 (rural) · CTB (CNH) · Lei 8.213/91 (cotas)
