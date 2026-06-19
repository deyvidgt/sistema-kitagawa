## Gestão de EPI — Equipamentos de Proteção Individual

Controle completo de EPIs conforme **NR-6** (Portaria MTE 3.214/78).

---

### Por que Controlar os EPIs

A NR-6 exige que a empresa:
- Forneça EPI adequado ao risco, em perfeito estado e funcionamento
- Registre cada entrega com assinatura do colaborador
- Conserve os registros por toda a vigência do vínculo e **mínimo 20 anos** após a rescisão (eSocial / PPP)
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

```
🦺 EPI → aba "📋 Registrar Entrega"

  Funcionário:           selecione na lista de ativos
  EPI:                   selecione do catálogo (mostra estoque atual)
  Tamanho:               PP, P, M, G, GG, XGG ou numeração
  Quantidade:            unidades entregues
  Data de entrega:       data em que o colaborador recebeu
  Validade do item:      data de validade do EPI entregue (ex: máscara)
  Responsável:           quem entregou (encarregado / RH)

→ O estoque é decrementado automaticamente
```

---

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
  → "📄 Baixar Ficha EPI" — PDF com:
    • Dados do colaborador (nome, função, matrícula)
    • Tabela: EPI, CA, tamanho, quantidade, data entrega, validade, assinatura
    • Linhas em branco para futuras entregas
    • Declaração legal de recebimento
    • Espaço para assinatura do colaborador e do responsável
```

**Salvamento automático:** a ficha PDF gerada é salva automaticamente em:

```
exports/funcionarios/{Nome}/EPI/ficha_epi_{nome}_{data}.pdf
```

Não é necessário nenhum passo extra — o arquivo fica disponível para acesso direto pelo Windows Explorer.

---

### Painel de Alertas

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
| EPI vence em até 7 dias | 🔴 Crítica |
| EPI vence em até 30 dias | 🟠 Alta |

Esses alertas aparecem automaticamente na **🏠 Página Inicial** e no **📊 Dashboard → Alertas** sem precisar abrir a aba de EPI.

---

### Integração com Pasta Digital

Cada entrega de EPI fica registrada em dois lugares:

| Local | Para que serve |
|-------|---------------|
| **Banco de dados** (SQLite) | Consulta online, histórico, alertas |
| **`exports/funcionarios/{Nome}/EPI/`** | Acesso offline via Explorer, auditoria |

Para ver todos os EPIs de um colaborador junto com os demais documentos, acesse **📁 Arquivo Digital → selecione o funcionário → aba 🦺 EPI**.

---

### Tipos de EPI cadastráveis

Capacete · Luva · Óculos · Protetor Auricular · Máscara / PFF · Bota · Colete Refletivo · Cinto / Talabarte · Uniforme · Avental · Mangote · Protetor Facial · Joelheira · e outros.

---

### Exportar

Em todas as abas há botão **📥 Exportar Excel** para registros completos de catálogo e fichas individuais.
