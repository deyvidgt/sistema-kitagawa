# 💬 Alertas de Férias via WhatsApp

> **📌 Em resumo:** acha sozinho quem está **sem férias há muito tempo** (11, 18 e 23+ meses) e quem tem férias **começando ou terminando** em breve, e monta as **mensagens prontas de WhatsApp** — um resumo para o gestor e um aviso para cada funcionário. Envia com um clique pelo WhatsApp Web ou automaticamente pela API Meta (1× por dia).
>
> **Quem usa:** RH. **Onde fica:** **🏖️ Férias**, no fim da tela, seção **💬 Alertas de Férias via WhatsApp**.

---

### Como Acessar

```
🏖️ Férias → seção inferior "💬 Alertas de Férias via WhatsApp"
```

---

### O que é Detectado Automaticamente

| Tipo de Alerta | Condição | Urgência |
|----------------|----------|----------|
| 🔴 Férias vencidas | Mais de 23 meses sem tirar férias | CRÍTICA |
| 🟠 Vencimento próximo | 18 a 22 meses sem férias | ALTA |
| 🟡 Período aquisitivo | 11 a 17 meses sem férias | AVISO |
| 🟡 Início próximo | Férias agendadas começando em X dias | AVISO |
| 🟡 Retorno próximo | Férias agendadas terminando em Y dias | AVISO |

> ⚠️ Férias vencidas (acima de 24 meses) configuram obrigação de pagamento em dobro — **CLT art. 137**.

---

### Configuração

```
🏖️ Férias → 💬 Alertas de Férias via WhatsApp → ⚙️ Configurações de Alerta
```

| Campo | O que configura |
|-------|----------------|
| **Alertas automáticos ativos** | Liga/desliga o envio diário |
| **Telefone do gestor** | Número que recebe o resumo consolidado |
| **N dias antes do início** | Com quantos dias de antecedência alertar sobre férias agendadas começando |
| **N dias antes do fim** | Com quantos dias de antecedência alertar sobre retorno de férias |

---

### Formas de Envio

#### Modo Manual — WhatsApp Web (sem configuração)
Sempre disponível. Cada alerta tem dois botões de link direto:

- **📋 Avisar gestor** — abre o WhatsApp com mensagem formatada para o telefone do gestor
- **💬 Avisar [nome]** — abre o WhatsApp com mensagem para o próprio colaborador (requer telefone cadastrado no perfil do funcionário)

#### Modo Automático — Meta Business API (opcional)
Se as credenciais da API Meta estiverem configuradas em **💬 WhatsApp → Configurações**:
- Aparece o botão **🤖 Enviar via API Meta** para envio imediato
- Com alertas ativos, um resumo consolidado é enviado automaticamente **uma vez por dia** no primeiro acesso ao sistema

---

### Mensagens Geradas

As mensagens são personalizadas para cada situação. Exemplos:

**Para o gestor (férias vencidas):**
```
🚨 VENCIDAS (risco de dobra)

Colaborador: JOÃO SILVA
Tempo sem férias: 26 meses
Última referência: 01/03/2024

🔴 Férias VENCIDAS — dobra obrigatória pode ser exigida! (CLT art. 137)
```

**Para o colaborador (início próximo):**
```
Olá, João! 🏖️
Suas férias começam em 5 dias, em 20/05/2026.
Boas férias! Descanse bem. 🌴
```

---

### Pré-requisitos

- Funcionários com **data de admissão** preenchida (para calcular período aquisitivo)
- Funcionários com **telefone** preenchido para envio individual
- Telefone do gestor configurado no painel para receber resumos

---

### Relação com Outras Abas

- **🏖️ Férias → Alertas de Período Aquisitivo** — mesma detecção, mas sem WhatsApp
- **🚨 Alertas** — alerta de férias vencidas aparece automaticamente no Dashboard
- **💬 WhatsApp → Configurações** — onde configurar as credenciais da API Meta
