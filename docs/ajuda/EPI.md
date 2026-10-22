# 🦺 EPI — Equipamentos de Proteção Individual

> **📌 Em resumo:** controle completo dos EPIs conforme a **NR-6**: catálogo com **CA** e estoque, **entrega** ao funcionário (baixa o estoque), **devolução**, **ficha de EPI em PDF** para assinatura, **alertas** de CA vencendo, estoque baixo e EPI entregue vencendo, e **importação em lote**. Os vencimentos também aparecem nos alertas do Início.
>
> **Quem usa:** técnico de segurança, almoxarifado e RH. **Onde fica:** menu **🦺 EPI**.

<!-- print -->

| Aba | Para que serve |
|---|---|
| 🛡️ **Catálogo de EPIs** | Cadastrar EPIs com CA, validade do CA e estoque |
| 📋 **Registrar Entrega** | Entregar e receber de volta |
| 👤 **Ficha por Funcionário** | Histórico e ficha PDF para assinatura |
| ⚠️ **Alertas** | CA vencendo, estoque baixo, EPI entregue vencendo |
| 📦 **Importar em Lote** | Muitas entregas de uma vez |

---

### Por que Controlar os EPIs

A NR-6 exige que a empresa:
- Forneça EPI adequado ao risco, em perfeito estado e funcionamento
- Registre cada entrega com assinatura do colaborador
- Guarde os registros de entrega (eles também são prova em fiscalização e processos e alimentam o PPP)
- Substitua o EPI quando danificado, extraviado ou quando o CA vencer

---

### Catálogo de EPIs

```
🦺 EPI → aba "🛡️ Catálogo de EPIs"

Cadastrar novo EPI:
  Nome / Descrição:  ex: Capacete aba frontal branco
  Tipo:              Capacete, Luva, Óculos, Bota...
  Número do CA:      certificado do MTE (ex: CA 12345)
  Validade do CA:    data de vencimento da certificação
  Estoque:           quantidade disponível em almoxarifado
  Estoque mínimo:    alerta quando cair abaixo deste valor
```

> O sistema avisa automaticamente quando um CA está vencido ou prestes a vencer (≤ 30 dias).

---

### Registrar Entrega de EPI

<!-- print: EPI_Registrar_Entrega | 📋 Registrar Entrega -->

```
🦺 EPI → aba "📋 Registrar Entrega"

  Funcionário:           selecione na lista de ativos — o botão
                         "📁 Ver ficha de (nome)" ao lado acompanha a escolha
  EPI:                   selecione do catálogo (mostra estoque atual)
  Tamanho:               PP, P, M, G, GG, XGG ou numeração
  Quantidade:            unidades entregues
  Data de entrega:       data em que o colaborador recebeu
  Validade do item:      data de validade do EPI entregue (ex: máscara)
  Responsável:           quem entregou (encarregado / RH)

→ O estoque é decrementado automaticamente
```

---

### Requisição pelo funcionário

O funcionário pede o EPI pelo **Portal do Colaborador → 📝 Solicitar → EPI** (qual, tamanho, quantidade e motivo: primeira entrega, troca por desgaste ou dano, perda). O RH também pode registrar o pedido em **✅ Aprovações**. Ao **aprovar**, a entrega entra na ficha de EPI do funcionário e a quantidade sai do estoque. Sem estoque suficiente, a aprovação é recusada e o pedido continua pendente. O funcionário vê a resposta no Portal.

### Registrar Devolução

```
🦺 EPI → aba "📋 Registrar Entrega" → seção "↩️ Registrar Devolução"

  Selecione o registro na lista de entregas em aberto
  Informe o motivo (desgaste, troca, rescisão...)
  → Estoque é reposto automaticamente
```

---

### Ficha de EPI por Funcionário

```
🦺 EPI → aba "👤 Ficha por Funcionário"

  Selecione o colaborador
  Visualize todos os EPIs entregues (ativos e devolvidos)
  → "📄 Baixar Ficha EPI" (ou "🖨️ Imprimir", direto) — PDF com:
    • Dados do colaborador (nome, função, matrícula)
    • Tabela: EPI, CA, tamanho, quantidade, data entrega, validade, assinatura
    • Linhas em branco para futuras entregas
    • Declaração legal de recebimento
    • Espaço para assinatura do colaborador e do responsável
```

**Salvamento automático:** a ficha PDF gerada vai sozinha para a pasta **EPI** do funcionário (Google Drive na nuvem, ou disco no computador), com o nome `ficha_epi_{nome}_{data}.pdf`. Veja em *📋 Ficha do Funcionário › 💾 Arquivos em Disco*.

---

### Painel de Alertas

<!-- print: EPI_Alertas | ⚠️ Alertas -->

```
🦺 EPI → aba "⚠️ Alertas"

Monitora automaticamente:
  ⛔ CAs vencidos         — EPI não pode mais ser fornecido
  ⚠️ CAs vencem em 30d   — providenciar renovação do CA junto ao MTE
  🔴 Estoque zerado       — reposição urgente necessária
  🟡 Estoque abaixo do mínimo
  ⏳ EPIs entregues com validade vencida ou próxima do vencimento
```

### Alertas na Página Inicial

Além do painel dedicado, o dashboard principal exibe alertas proativos de EPI com severidade:

| Situação | Severidade |
|----------|-----------|
| EPI vencido (validade do item) | 🔴 Crítica |
| EPI vence em até 30 dias | 🔴 Crítica |
| EPI vence em até 90 dias | 🟠 Alta |

Esses alertas aparecem automaticamente na **🏠 Página Inicial** e no **📊 Dashboard → Alertas** sem precisar abrir a aba de EPI.

---

### Integração com Pasta Digital

Cada entrega de EPI fica registrada em dois lugares:

| Local | Para que serve |
|-------|---------------|
| **Banco de dados** | Consulta, histórico, alertas |
| **Pasta EPI do funcionário** | Arquivo da ficha assinada, auditoria |

Para ver todos os EPIs de um colaborador junto com os demais documentos, abra **📋 Ficha do Funcionário → 🗂️ Ficha Detalhada → 🦺 EPI**.

---

### Importar em Lote

<!-- print: EPI_Importar_em_Lote | 📦 Importar em Lote -->

```
🦺 EPI → aba "📦 Importar em Lote"

📊 Via Planilha:
  1. "⬇️ Modelo Excel" → preencha uma linha por entrega
  2. "📎 Upload da planilha" → confira quantas linhas foram lidas
  3. "💾 Importar todos" → mostra quantas entraram e quantas deram erro

📎 Arquivo por Arquivo (fichas antigas escaneadas):
  1. Envie os PDFs/fotos das fichas
  2. Para cada uma: funcionário, nome do EPI, nº do CA, data de entrega,
     validade e quantidade → "💾 Salvar este EPI"
```

---

### Perguntas comuns

**O EPI não aparece para entrega.** Cadastre-o primeiro no **🛡️ Catálogo de EPIs**.

**O estoque ficou errado.** Ajuste em *Catálogo › Selecione o EPI › 💾 Salvar alterações*.

**Uniforme comum vai aqui?** Sim — cadastre no catálogo com o tipo **Uniforme / Macacão** e deixe o CA em branco. Assim a camisa, a calça e o boné entram na mesma ficha de entrega que os EPIs.

---

### Tipos de EPI cadastráveis

Capacete · Luva · Óculos · Protetor Auricular · Máscara / PFF · Bota · Colete Refletivo · Cinto / Talabarte · Uniforme · Avental · Mangote · Protetor Facial · Joelheira · e outros.

---

### Exportar

O catálogo pode ser baixado em Excel; a ficha de cada funcionário sai em PDF.

---

### As outras abas da tela

**👤 Ficha por Funcionário**

<!-- print: EPI_Ficha_por_Funcionario | 👤 Ficha por Funcionário -->
