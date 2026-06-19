## Convocação de Urgência — Mensagem em Massa via WhatsApp

Envia uma mensagem de convocação para todos os funcionários de uma equipe (ou selecionados individualmente) com um clique, utilizando o WhatsApp Web — sem custo de API.

---

### Como Acessar

```
💬 WhatsApp → sub-aba "🚨 Convocação de Urgência"
```

---

### Como Funciona

O sistema gera **links `wa.me`** individuais para cada destinatário selecionado, com a mensagem já preenchida. Ao clicar, o WhatsApp Web abre diretamente na conversa com o funcionário, pronto para enviar — sem necessidade de API paga ou integração externa.

> **Requisito:** o número de telefone do colaborador deve estar cadastrado em **👥 Funcionários**.

---

### Passo a Passo

1. Acesse **💬 WhatsApp → 🚨 Convocação de Urgência**.
2. **Selecione a equipe** (ou escolha "Todos" para todas as equipes).
3. Revise a **lista de destinatários** — desmarque quem não deve receber.
4. Escolha um **template de mensagem** ou escreva uma mensagem personalizada.
5. Clique em **"🚀 Gerar Convocações"**.
6. Para cada funcionário, clique no link gerado para abrir o WhatsApp Web e enviar.

---

### Templates de Mensagem Disponíveis

O sistema oferece templates pré-definidos para situações comuns:

| Template | Uso típico |
|----------|-----------|
| **Convocação geral** | Chamado padrão para trabalho extra |
| **Urgência — falta de colega** | Cobertura imediata de ausência |
| **Reunião emergencial** | Convocação para reunião fora do horário |
| **Mensagem personalizada** | Texto livre para situações específicas |

Os templates incluem automaticamente: nome do funcionário, data, horário e equipe.

---

### Histórico de Convocações

Todas as convocações realizadas são registradas automaticamente com:
- Data e hora
- Equipe convocada
- Mensagem enviada
- Total de destinatários
- Usuário que realizou a convocação

Acesse o histórico na parte inferior da tela ou exporte em CSV.

---

### Limitações

| Limitação | Motivo |
|-----------|--------|
| Sem envio automático | WhatsApp não permite automação sem API oficial |
| Funciona com WhatsApp Web | Requer sessão ativa no navegador |
| Um envio por vez | Cada link abre uma conversa individual |

> Para envios em massa automatizados, considere o módulo **💬 Alertas de Férias (WhatsApp)** que usa a API oficial (requer configuração).

---

### Relação com Outras Abas

- **💬 WhatsApp** — configurações gerais de integração WhatsApp
- **💬 Alertas de Férias (WhatsApp)** — alertas automáticos via API oficial
- **👥 Funcionários** — cadastro de telefones dos colaboradores

---

### Perguntas Frequentes

**Por que preciso clicar em cada link separadamente?**  
O WhatsApp impede automação de envios em massa sem a API Business oficial. Os links `wa.me` são a forma mais prática de agilizar o processo sem custo adicional.

**O funcionário sem telefone cadastrado aparece na lista?**  
Não. Apenas funcionários com número de telefone válido cadastrado são incluídos como destinatários.

**O histórico de convocações fica salvo?**  
Sim, permanentemente no banco de dados. O registro inclui quem convocou, quando e para quem.
