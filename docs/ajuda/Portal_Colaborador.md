# 🔗 Portal do Colaborador

> **📌 Em resumo:** é o **autoatendimento do funcionário pelo celular**. O RH gera um **link pessoal** (ou o **QR code** dele) e entrega ao colaborador. Pelo link, sem senha, ele vê **só os próprios dados**: holerite, espelho de ponto, escala/folgas, benefícios, saldos (horas, banco de horas, férias), comunicados da empresa, e faz pedidos de **férias, abono de falta, documentos e correção de cadastro**.
>
> **Quem usa:** o RH gera os links e publica comunicados; o funcionário usa o portal. **Onde fica:** menu **🔗 Portal do Colaborador**.

<!-- print -->

---

## Entregar o link a um funcionário (passo a passo)

1. Abra **🔗 Portal do Colaborador** e escolha o **Funcionário**.
2. O **Link pessoal** aparece completo, pronto para copiar. Ao lado aparece o **QR code** do link.
3. Envie o link por WhatsApp, **ou** clique em **⬇️ Baixar QR code (PNG)** para imprimir/mandar a imagem — o funcionário aponta a câmera do celular e o portal abre.

> 🔒 O link é pessoal e funciona **sem senha**: quem tiver o link entra no portal daquele funcionário. Ele é assinado (HMAC) — não dá para trocar o nome no link e ver outra pessoa. Entregue só ao próprio funcionário.

> 📱 Se aparecer o aviso *"Este endereço só abre neste computador"*, você abriu o sistema por `localhost`. Abra pelo endereço da rede (ex.: `http://192.168.x.x:8501`) ou configure `APP_BASE_URL` nos *secrets* — no sistema em nuvem isso não acontece.

---

## O que o funcionário vê (8 abas)

| Aba | O que tem |
|---|---|
| 📄 **Holerite** | Escolhe a competência, clica em **Gerar holerite** e **⬇️ Baixar holerite (PDF)** (fica disponível quando há ponto no mês) |
| 🕓 **Espelho** | Registros de ponto do mês (só leitura) |
| 📅 **Apontamento** | Calendário do mês com folgas, trabalho, férias, atestado, falta e dispensa; total de folgas; **📅 Adicionar à minha agenda (.ics)** para o Google Agenda/celular |
| 💰 **Benefícios** | Benefícios ativos e **total descontado no mês** |
| 📊 **Saldos** | 🕐 Horas no mês · ⏱️ Horas extras · 🏦 Banco de horas · férias |
| 📢 **Comunicados** | Avisos publicados pelo RH |
| 📝 **Solicitar** | Pedidos de **Férias**, **Abono de falta** (com datas e motivo) ou **Documento** (declaração de vínculo, comprovante de rendimentos, declaração de horário, nada consta/outros) e o histórico dos pedidos |
| 👤 **Meus Dados** | Cadastro (CPF mascarado) e **✏️ Solicitar correção de dados** |

Os pedidos e correções caem em **✅ Aprovações**, para o RH/gestor aprovar ou recusar.

---

## Comunicados (RH)

No fim da tela do RH:
1. Escreva **Título** e **Mensagem**.
2. Marque **Fixar em destaque** para aparecer no topo do portal de todos.
3. Clique em **Publicar comunicado**. Para tirar do ar, **Remover**.

---

## O que o sistema faz sozinho

- 🔐 Mostra a cada funcionário **somente os dados dele**.
- 🧾 Gera holerite e espelho a partir do ponto e da folha.
- 📨 Leva pedidos para o fluxo de **Aprovações**.

---

## Perguntas comuns

**O funcionário pode bater ponto pelo portal?** Não. Para bater ponto use o **📱 QR Ponto** ou o **app de ponto**; o portal é para consulta e pedidos.

**Perdi o controle de quem tem o link.** O link de cada pessoa não muda. Se precisar invalidar todos, o suporte troca a chave de assinatura do sistema.

**O holerite não aparece.** Ele só fica disponível depois que houver registros de ponto naquele mês.
