# 💬 WhatsApp

> **📌 Em resumo:** manda mensagens de WhatsApp para os funcionários — **uma pessoa** ou **em massa** (filtrando por turno e equipe), com **modelos prontos** (templates) e o nome de cada um inserido automaticamente com `{nome}`. Funciona **de graça pelo WhatsApp Web** (você confirma cada envio) ou **automático pela API oficial** (Meta Business). Tudo fica no histórico.
>
> **Quem usa:** RH e gestores. **Onde fica:** menu **💬 WhatsApp**.

<!-- print -->

---

## As 6 abas

| Aba | Para que serve |
|---|---|
| 📤 **Individual** | Mensagem para um funcionário ou número avulso |
| 📣 **Disparo em Massa** | Mesma mensagem para muitos (filtro por turno/equipe) |
| 📋 **Templates** | Criar, editar e excluir modelos de mensagem |
| 📜 **Histórico** | Todas as mensagens registradas |
| ⚙️ **Configurações API** | Dados da API do WhatsApp Business |
| 🚨 **Convocação de Urgência** | Chamar uma equipe às pressas (veja a seção própria) |

No topo aparece quantos colaboradores estão **sem telefone** no cadastro.

---

## Mensagem individual (passo a passo)

1. **Destinatário**: *Funcionário cadastrado* (escolha na lista; o telefone aparece embaixo) ou *Número avulso*.
2. **Método de envio**: *🌐 WhatsApp Web* (gratuito) ou *🚀 API (Business)* (automático).
3. Escolha um **📋 Template** ou escreva em **✏️ Mensagem** (até 1024 caracteres).
4. **📨 Enviar Agora**. No WhatsApp Web aparece um link — clique para abrir a conversa com a mensagem pronta e envie.

## Disparo em massa

1. Filtre por **Turno** e/ou **Equipe** e confira em **👁️ Ver destinatários**.
2. Escolha o **Template** ou escreva a mensagem — use `{nome}` para personalizar.
3. **Método**: WhatsApp Web (gera um link por pessoa; você clica em cada um) ou API.
4. **🚀 Iniciar Disparo** — mostra quantos foram enviados e quantos falharam.

## Templates

Na aba **📋 Templates**: **Nome do template** + **Corpo da mensagem** → **✅ Criar Template**. Cada template existente pode ser editado ou excluído.

## Histórico

Mensagens com destinatário, conteúdo, status e data/hora (**💬 Ver mensagem**). **🗑️ Limpar Histórico Completo** apaga tudo.

---

## Configurar a API (envio automático)

1. Crie o app no **Meta for Developers** (WhatsApp Business Platform) e pegue o **Phone Number ID** e o **Access Token**.
2. Na aba **⚙️ Configurações API**, cole os dois e clique em **💾 Salvar Configurações** (ficam guardados com segurança no banco).
3. Teste: informe um **Número de teste** e clique em **🔌 Testar Agora**.

> Sem API, tudo funciona pelo WhatsApp Web — só é preciso clicar em cada envio.

---

## Perguntas comuns

**O funcionário não aparece na lista.** Falta o telefone no cadastro (*👥 Funcionários › Editar*).

**Como colocar o nome de cada um na mensagem?** Escreva `{nome}` onde o nome deve aparecer.
