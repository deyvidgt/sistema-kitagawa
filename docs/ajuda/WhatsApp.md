## WhatsApp — Notificações

Envio de mensagens para colaboradores via WhatsApp Web ou API Business.

---

### Dois Modos de Envio

| Modo | Como funciona | Custo |
|------|--------------|-------|
| **WhatsApp Web** | Gera link `wa.me/` — você confirma no próprio WhatsApp | Gratuito |
| **API Business** | Envia automaticamente via servidor | Requer conta Meta Business |

---

### Enviar Mensagem Individual

```
💬 WhatsApp
  1. Selecione o destinatário (colaborador cadastrado ou número avulso)
  2. Escolha o modo: Web ou API
  3. Escreva a mensagem ou selecione um template
     (use {nome} para personalizar automaticamente)
  4. Clique em "📤 Enviar"
```

---

### Disparo em Massa

```
💬 WhatsApp → "📣 Disparo em Massa"
  1. Filtre por turno e/ou equipe
  2. Escreva a mensagem (use {nome} para personalizar)
  3. Clique em "🚀 Iniciar Disparo"
```

---

### Templates Prontos

| Template | Quando usar |
|----------|-------------|
| 📅 Lembrete de ponto | Colaborador não registrou o ponto |
| 🏖️ Aviso de férias | Informar sobre período agendado |
| 💰 Holerite disponível | Contracheque gerado |
| ⚠️ Aviso geral | Comunicados da empresa |
| 🎉 Boas-vindas | Novo colaborador integrado |
| 🏥 Atestado aceito | Confirmação de recebimento |

---

### Histórico de Mensagens

Todas as mensagens enviadas ficam registradas com:
- Destinatário e número
- Conteúdo da mensagem
- Status: enviado / erro / pendente
- Data e hora

---

### Configurar a API (Modo Automático)

```
.streamlit/secrets.toml:
  WHATSAPP_API_TOKEN = "seu-token-meta"
  WHATSAPP_PHONE_ID  = "seu-phone-id"
```

Contate o suporte para configuração inicial da API Meta Business.
