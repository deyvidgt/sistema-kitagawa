# ✅ Aprovações

> **📌 Em resumo:** é a **fila de pedidos** que precisam de um "sim" ou "não" do gestor: férias, hora extra, abono de falta, troca de escala, documentos e correção de cadastro. Os pedidos chegam do **Portal do Colaborador** ou são abertos aqui pelo RH; o gestor **aprova ou rejeita** com uma observação e tudo fica no histórico.
>
> **Quem usa:** RH abre pedidos; **gestor** aprova/rejeita. **Onde fica:** menu **✅ Aprovações**.

<!-- print -->

---

## A tela

No topo, três quadros: **⏳ Pendentes**, **✅ Aprovadas** e **❌ Rejeitadas**. Abaixo, quatro abas:

| Aba | Para que serve |
|---|---|
| 📝 **Nova Solicitação** | Abrir um pedido em nome de um funcionário |
| ⏳ **Pendentes** | Pedidos aguardando decisão |
| 📄 **Folhas de papel** | Quem mandou a foto da folha de ponto pelo Portal e ainda não entregou o papel — botão **📄 Folha recebida** |
| 📜 **Histórico** | Pedidos já resolvidos, com filtros por status e tipo |

---

## Tipos de pedido

| Tipo | Dados pedidos |
|---|---|
| 🌴 Férias | Início e fim |
| ⏰ Hora Extra | Data e quantidade de horas |
| 📋 Abono de Falta | Data da falta e motivo |
| 🔄 Troca de Escala | Data original, nova data e substituto (opcional) |
| 📄 Documento | Vem do Portal (declarações, comprovantes) |
| ✏️ Correção Cadastral | Vem do Portal (o que corrigir e o valor certo) |
| 📷 Folha de Ponto | Vem do Portal: foto(s) e/ou PDF da folha de ponto do mês |
| 🩺 Atestado | Vem do Portal: foto do atestado, primeiro dia, quantos dias e CID (opcional) |
| 🪪 Documento Pessoal | Vem do Portal: foto de RG, CPF, CNH, CTPS, comprovante de endereço, certificado... |
| 💵 Adiantamento / Vale | Vem do Portal: valor, tipo (vale ou adiantamento salarial) e motivo |

---

## Abrir um pedido (passo a passo)

1. Aba **📝 Nova Solicitação** → escolha o **Funcionário** e o **Tipo de solicitação**.
2. Preencha os campos do tipo (datas, horas, motivo…) e, se quiser, uma **Observação**.
3. Clique em **📤 Enviar Solicitação**. Aparece o número do pedido (*Solicitação #N enviada*).

## Aprovar ou rejeitar (gestor)

1. Aba **⏳ Pendentes** → abra o pedido (mostra tipo, funcionário, data e os dados).
2. Escreva uma **Observação** se quiser (ex.: *aprovado, combinar a cobertura com o encarregado*).
3. Clique em **✅ Aprovar** ou **❌ Rejeitar**.

Só usuários com nível **gestor** veem os botões; os demais veem *"Aguardando decisão do gestor"*.

---

## O que o sistema faz sozinho

- 🔍 Registra na **Auditoria** quem decidiu, quando e com qual observação.
- 📨 Pedidos feitos no **Portal do Colaborador** aparecem aqui automaticamente, e o funcionário vê o resultado no histórico dele.

### O que acontece ao aprovar

Antes do botão, a tela mostra (ℹ️) o efeito da aprovação:

| Pedido | Ao aprovar |
|---|---|
| 🌴 **Férias** | Entram em *🏖️ Férias* e os dias ficam como **Férias** na *📋 Escala*. Se conflitar com férias já lançadas, a aprovação é recusada e o pedido continua pendente. |
| 📋 **Abono de falta** | O dia (ou o período, se veio do Portal) fica como **Dispensa** na escala — não conta como falta sem justificativa. |
| 🔄 **Troca de escala** | A data original vira **Folga** e a nova vira **Trabalho**. O **substituto** (escolhido da lista de funcionários) fica como **Trabalho** na data original. |
| 🦺 **Requisição de EPI** | A entrega entra na ficha de EPI do funcionário e sai do estoque. Sem estoque suficiente, a aprovação é recusada e o pedido fica pendente. |
| ⏰ **Hora extra** | Vale como **autorização**. As horas entram no banco de horas sozinhas quando forem batidas no ponto (lançar na aprovação contaria em dobro). |
| 🕓 **Ajuste de ponto** / ✏️ **Correção cadastral** / 📄 **Documento** | Grava no ponto / no cadastro / entrega o documento no Portal (como antes). |
| 📷 **Folha de ponto** | Grava no ponto os dias marcados **Folha** (veja abaixo). A folha de papel continua aguardando até **📄 Folha recebida**. |
| 🩺 **Atestado** | Entra em *🩺 Atestados* com a foto anexada. Antes de aprovar, confira com a foto e corrija início, fim, CID, médico e CRM se precisar. |
| 💵 **Adiantamento / vale** | Entra em *💵 Vales* e é descontado na folha do mês (ou do mês seguinte, se a do mês já estiver fechada). |
| 🪪 **Documento pessoal** | Vai para a pasta digital do funcionário (*📁 Arquivo Digital*), no tipo certo (CNH e "Outro" ficam em *Outros* com a descrição). Validade opcional. |

### 💬 Avisar pelo WhatsApp

Depois de aprovar ou recusar, aparece **💬 Avisar Fulano no WhatsApp** com a mensagem pronta (resultado, observação e o link do portal) — abre o WhatsApp no número do cadastro. Ao publicar um comunicado do portal, aparece a mensagem para colar no grupo da equipe ou mandar para cada um.

### 📷 Conferir uma folha de ponto mandada pelo Portal

1. Abra o pedido em **⏳ Pendentes**: **⬇️ Baixar a folha (PDF)** ou **🖼️ Ver a folha aqui**.
2. **🔎 Ler horários da folha** — o sistema tenta ler os horários sozinho (pode levar um minuto). Se a leitura não estiver disponível ou errar, digite/corrija os horários na tabela olhando a folha.
3. A tabela tem **um dia por linha**, com a folha ao lado do que já está no ponto: ✅ **Igual**, ⚠️ **Diferente**, ➕ **Só na folha**, ❓ **Só no sistema**.
4. Em **Usar**, escolha o que vale: **Folha** grava os horários da folha no ponto; **Sistema** mantém o que já está. Nos dias ⚠️ **Diferente** a escolha é obrigatória.
5. **✅ Aprovar e lançar** grava os dias e recalcula as horas. Se faltar escolha ou houver horário inválido, nada é aprovado e a tela diz qual dia corrigir.
6. Quando o papel chegar, marque **📄 Folha recebida** na aba **📄 Folhas de papel**.

---

## Perguntas comuns

**Não aparecem os botões Aprovar/Rejeitar.** Seu usuário não é gestor — peça a um gestor ou ao administrador.

**Aprovei por engano.** A decisão fica registrada. Desfaça na tela de destino: exclua ou edite as férias em *🏖️ Férias* e ajuste a escala.

**"Não foi possível aprovar: Conflita com férias já registradas".** Já existem férias no período. Edite as existentes em *🏖️ Férias* ou rejeite o pedido.

---

### As outras abas da tela

**⏳ Pendentes**

<!-- print: Aprovacoes_Pendentes | ⏳ Pendentes -->

**📄 Folhas de papel**

<!-- print: Aprovacoes_Folhas_de_papel | 📄 Folhas de papel -->

**📜 Histórico**

<!-- print: Aprovacoes_Historico | 📜 Histórico -->
