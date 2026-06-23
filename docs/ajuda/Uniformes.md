## Controle de Uniformes

Gestão do ciclo completo de uniformes: catálogo, entrega, devolução e histórico por colaborador.

---

### Catálogo de Uniformes

```
🧥 Uniformes → aba "📋 Catálogo"

Cadastrar item:
  Nome:      ex: Camisa manga longa azul
  Tipo:      Camisa, Calça, Bota, Cinto, Boné...
  Tamanho:   PP / P / M / G / GG / XGG ou numeração
  Cor:       descrição da cor padrão da empresa
  Custo:     valor unitário (R$) para controle de despesas
  Ativo:     marque para manter no catálogo ativo
```

> Itens inativos ficam ocultos na lista de entrega mas preservam o histórico.

---

### Registrar Entrega

```
🧥 Uniformes → aba "📦 Entregas"

  Funcionário:      selecione na lista de ativos
  Uniforme:         selecione do catálogo
  Quantidade:       número de peças entregues
  Data de entrega:  data da entrega ao colaborador
  Condição:         Novo / Usado / Devolvido recondicionado
  Observações:      campo livre (ex: "substituição por desgaste")

  Clique em "💾 Registrar Entrega"
```

---

### Registrar Devolução

```
🧥 Uniformes → aba "📦 Entregas" → seção "↩️ Devoluções"

  Selecione o registro de entrega em aberto
  Informe a data de devolução e condição (Bom / Desgastado / Danificado)
  → Status atualizado automaticamente para "Devolvido"
```

---

### Histórico por Funcionário

```
🧥 Uniformes → aba "👤 Por Funcionário"

  Selecione o colaborador
  Visualize todas as entregas e devoluções com datas, quantidade e condição
  → Exportar Excel para relatório individual
```

---

### Relatório de Estoque

A tela de Catálogo exibe automaticamente:

| Coluna | Significado |
|--------|-------------|
| **Total entregues** | Soma de todas as entregas ativas |
| **Custo total** | Custo unitário × total entregues |
| **Devoluções** | Itens já devolvidos |

---

### Boas Práticas

- Registre devoluções na rescisão — alimenta o campo "Condição" do PPP
- Use o campo Custo para controle de orçamento anual de uniformes
- O histórico é preservado mesmo após demissão do colaborador
