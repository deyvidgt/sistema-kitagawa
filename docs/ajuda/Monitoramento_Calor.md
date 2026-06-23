## Monitoramento de Calor — WBGT e NR-15

Avaliação da exposição ao calor com cálculo automático do **Índice WBGT** (Wet Bulb Globe Temperature) conforme **NR-15 Anexo 3** e **ISO 7243**.

---

### O que é o WBGT

O WBGT é o índice padrão internacional para avaliar estresse térmico no trabalho. Considera:

- **TBU** — Temperatura de Bulbo Úmido (umidade do ar)
- **TG** — Temperatura de Globo Negro (calor radiante)
- **TBS** — Temperatura de Bulbo Seco (temperatura ambiente)

**Fórmulas:**
- Com sol: `WBGT = 0,7 × TBU + 0,2 × TG + 0,1 × TBS`
- Sem sol: `WBGT = 0,7 × TBU + 0,3 × TG`

---

### Registrar Medição

```
🌡️ Monitoramento de Calor → aba "➕ Nova Medição"

  Data / Hora:   quando foi medido
  Local / Frente: identificação do local
  Responsável:   técnico ou encarregado que mediu

  — Medições —
  TBU (°C):    temperatura de bulbo úmido
  TG (°C):     temperatura de globo negro
  TBS (°C):    temperatura de bulbo seco (opcional)
  Com sol?:    Sim / Não (altera a fórmula)

  → Preview automático: WBGT calculado + avaliação NR-15

  Clique em "💾 Salvar Medição"
```

---

### Limites NR-15 Quadro 3

| WBGT | Trabalho Leve | Trabalho Moderado | Trabalho Pesado |
|------|-------------|-------------------|-----------------|
| ≤ 26,7 | ✅ Trabalho contínuo | ✅ Trabalho contínuo | ✅ Trabalho contínuo |
| 26,8–28,0 | ✅ Contínuo | ✅ Contínuo | ⚠️ 45min/15min descanso |
| 28,1–29,4 | ✅ Contínuo | ⚠️ 45min/15min | ⚠️ 30min/30min |
| 29,5–31,1 | ✅ Contínuo | ⚠️ 30min/30min | 🔴 15min/45min |
| 31,2–32,2 | ⚠️ 45min/15min | 🔴 15min/45min | ❌ Não recomendado |
| > 32,2 | 🔴 Pausa | ❌ Não recomendado | ❌ Não recomendado |

> **Corte de cana-de-açúcar = Trabalho Pesado** (metabolismo ~400-600 kcal/h).

---

### Classificação do Sistema

Ao salvar, o sistema exibe:

| Status | Significado | Ação |
|--------|------------|------|
| ✅ Dentro do limite | Trabalho normal | Nenhuma |
| ⚠️ Atenção | Perto do limite | Monitorar, aumentar pausas |
| 🔴 Acima do limite | Exposição excessiva | Pausas obrigatórias |
| ❌ Proibido | Risco grave | Paralisar a atividade |

---

### Histórico de Medições

```
🌡️ Monitoramento de Calor → aba "📋 Histórico"

  Filtros: local/frente, período, status
  Gráfico de linha: WBGT ao longo do tempo
  → Exportar Excel / PDF para PPRA e fiscalização NR-15
```

---

### Obrigações Legais

- **NR-15 Anexo 3**: limite de tolerância para exposição ao calor (base legal das tabelas acima)
- **NR-31**: exige pausas para repouso em trabalho rural sob calor
- **NR-9 / PGR**: monitoramento quantitativo de calor deve constar no PPRA/PGR como agente físico

---

### Integração com NR-31

O resultado da medição WBGT determina automaticamente o **regime de trabalho recomendado** (minutos trabalhando / minutos descansando) que deve ser informado no **DDS** e no **Checklist NR-31** da frente de trabalho.
