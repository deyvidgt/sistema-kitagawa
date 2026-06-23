## Ferramentas Rastreáveis — Controle de Facões e Ferramentas de Corte

Rastreamento individual de ferramentas cortantes conforme exigência da **NR-31 art. 87** e boas práticas de SST no corte de cana-de-açúcar.

---

### Por que Rastrear Ferramentas

O controle individual de facões e outras ferramentas cortantes:
- Identifica responsável por cada ferramenta em caso de acidente
- Controla condição (novo, em uso, danificado, perdido)
- Atende requisito de inventário da NR-31 para auditoria do MTE
- Permite calcular vida útil média e custo de reposição

---

### Cadastrar Ferramenta

```
🔪 Ferramentas → aba "➕ Cadastrar"

  Número individual:  ex: FAC-2026-0042 (gerado automaticamente ou manual)
  Tipo:               Facão / Podão / Enxada / Serra / Outro
  Marca / Modelo:     descrição do fabricante
  Data de aquisição:  data da compra
  Condição inicial:   Novo

  Clique em "💾 Cadastrar Ferramenta"
```

> Cada ferramenta tem número único imutável após cadastro — use etiqueta física ou gravação no cabo.

---

### Registrar Entrega ao Colaborador

```
🔪 Ferramentas → aba "📦 Entregas"

  Ferramenta:   selecione pelo número individual
  Funcionário:  quem vai usar
  Data:         data de entrega
  Condição:     Novo / Bom / Regular (no ato da entrega)
  Turno/Frente: identificação da frente de trabalho

  Clique em "💾 Registrar Entrega"
```

Após a entrega, o status da ferramenta muda para **Em uso** e fica vinculada ao colaborador.

---

### Registrar Devolução

```
🔪 Ferramentas → aba "📦 Entregas" → seção "↩️ Devolução"

  Selecione o registro de entrega em aberto
  Condição ao devolver: Bom / Desgastado / Danificado / Perdido
  Observações: anotações de manutenção ou descarte necessário

  → Status volta para "Disponível" (exceto Perdido → "Extraviada")
```

---

### Inventário

```
🔪 Ferramentas → aba "📋 Inventário"

  Resumo por status:
    🟢 Disponíveis:  prontas para entrega
    🔵 Em uso:       vinculadas a colaboradores
    🟡 Manutenção:   aguardando reparo
    🔴 Extraviadas:  não devolvidas / perdidas
    ⚫ Descartadas:  inutilizáveis

  → Exportar Excel para auditoria
```

---

### Histórico por Ferramenta

```
🔪 Ferramentas → selecione a ferramenta → "🔍 Histórico"

  Linha do tempo de entregas e devoluções com:
    • Colaborador responsável em cada período
    • Condição antes e depois de cada uso
    • Duração média de uso por colaborador
```

---

### Histórico por Colaborador

```
🔪 Ferramentas → aba "👤 Por Colaborador"

  Selecione o funcionário
  → Lista todas as ferramentas já entregues/devolvidas
  → Identifica padrão de danos (colaboradores com alto índice de dano)
```

---

### Relatório de Perdas

O sistema calcula automaticamente o custo estimado de ferramentas extraviadas e a taxa de perda por equipe/frente.
